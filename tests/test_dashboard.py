import contextlib
import errno
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "dashboard"))

import server


class DashboardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve() / "home"
        (self.home / "sessions").mkdir(parents=True)
        self.office = server.Office(self.home)

    def add_session(self, pid=None, **data):
        pid = pid or os.getpid()
        data = {"pid": pid, "sessionId": "s1", "cwd": str(self.home), "name": "Demo", "status": "busy", **data}
        (self.home / "sessions" / f"{pid}.json").write_text(json.dumps(data))

    def add_transcript(self, session_id, *records):
        folder = self.home / "projects" / "demo"
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / f"{session_id}.jsonl").open("a") as file:
            file.writelines(json.dumps(r) + "\n" for r in records)

    def add_repo(self, branch):
        repo = self.home.parent / "shop"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-C", str(repo)]
        subprocess.run(["git", "init", "-q", "-b", branch, str(repo)], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        tasks = repo / ".scratch" / "tasks"
        tasks.mkdir(parents=True)
        return repo, tasks, git

    def sessions(self):
        return self.office.state()["sessions"]


class OfficeTest(DashboardTest):
    def test_only_live_sessions(self):
        finished = subprocess.Popen(["true"])
        finished.wait()
        self.add_session(sessionId="alive")
        self.add_session(pid=finished.pid, sessionId="dead")
        (self.home / "sessions" / "broken.json").write_text("{")
        self.assertEqual([s["id"] for s in self.sessions()], ["alive"])

    def test_state_says_who_needs_the_user(self):
        for status, expected in [
            ("waiting", "needs-you"),
            ("idle", "your-turn"),
            ("shell", "your-turn"),
            ("busy", "working"),
            ("something-new", "unknown"),
            (None, "unknown"),
        ]:
            with self.subTest(status=status):
                self.add_session(status=status)
                self.assertEqual(self.sessions()[0].get("state"), expected)

    def test_badge_says_what_the_session_waits_for(self):
        for status, waiting_for, expected in [
            ("waiting", "permission prompt", "permission"),
            ("waiting", "input needed", "question"),
            ("waiting", "something-new", "needs-you"),
            ("waiting", None, "needs-you"),
            ("idle", None, "your-turn"),
            ("shell", None, "background"),
            ("busy", "input needed", "working"),
            ("something-new", None, "unknown"),
        ]:
            with self.subTest(status=status, waiting_for=waiting_for):
                self.add_session(status=status, waitingFor=waiting_for)
                self.assertEqual(self.sessions()[0].get("badge"), expected)

    def test_session_details(self):
        self.add_session(name="Fix login", statusUpdatedAt=1700000000000)
        session = self.sessions()[0]
        self.assertEqual(session.get("name"), "Fix login")
        self.assertEqual(session.get("since"), 1700000000000)
        self.assertEqual(session.get("project"), "home")

    def test_tasks_of_the_session_branch(self):
        repo, tasks, _ = self.add_repo("feature/cart")
        (tasks / "feature-cart.md").write_text("# Cart\n- [x] Add item\n- [ ] Remove item\n")
        self.add_session(cwd=str(repo))
        session = self.sessions()[0]
        self.assertEqual(session.get("branch"), "feature/cart")
        self.assertEqual(
            session.get("tasks"), [{"name": "Add item", "done": True}, {"name": "Remove item", "done": False}]
        )

    def test_worktree_uses_the_main_checkout(self):
        _, tasks, git = self.add_repo("main")
        (tasks / "feature-pay.md").write_text("- [ ] Charge card\n")
        worktree = self.home.parent / "pay-worktree"
        subprocess.run([*git, "worktree", "add", "-q", "-b", "feature/pay", str(worktree)], check=True)
        self.add_session(cwd=str(worktree))
        session = self.sessions()[0]
        self.assertEqual(session.get("tasks"), [{"name": "Charge card", "done": False}])
        self.assertEqual(session["project"], "shop")

    def test_last_prompt_and_action_follow_the_transcript(self):
        self.add_session()
        edit = {"type": "tool_use", "name": "Edit", "input": {"file_path": "/x/cart.py"}}
        self.add_transcript(
            "s1",
            {"type": "last-prompt", "lastPrompt": "fix the cart"},
            {"type": "last-prompt"},
            {"type": "assistant", "message": {"content": [edit]}},
        )
        session = self.sessions()[0]
        self.assertEqual(session.get("tasks"), [])
        self.assertEqual(session.get("lastPrompt"), "fix the cart")
        self.assertEqual(session.get("lastAction"), "Edit cart.py")

        bash = {"type": "tool_use", "name": "Bash", "input": {"command": "make", "description": "Run the tests"}}
        self.add_transcript("s1", {"type": "assistant", "message": {"content": [bash]}})
        self.assertEqual(self.sessions()[0]["lastAction"], "Run the tests")

        ask = {"type": "tool_use", "name": "AskUserQuestion", "input": {"questions": [{"question": "Ship it?"}]}}
        self.add_transcript("s1", {"type": "assistant", "message": {"content": [ask]}})
        self.assertEqual(self.sessions()[0]["lastAction"], "Ship it?")

    def test_last_prompt_does_not_wait_for_its_own_record(self):
        self.add_session()

        def typed(content, kind="human"):
            return {"type": "user", "origin": {"kind": kind}, "message": {"content": content}}

        pasted = 'why? <pasted_content id="a1">\nTypeError\n</pasted_content id="a1">'
        command = "<command-message>flow</command-message>\n<command-name>/other</command-name>"
        for record, expected in (
            ({"type": "last-prompt", "lastPrompt": "fix the cart"}, "fix the cart"),
            (typed("explain it"), "explain it"),
            (typed([{"type": "text", "text": "like this"}, {"type": "image"}]), "like this"),
            (typed("<task-notification>done</task-notification>", "task-notification"), "like this"),
            ({**typed("[Image: source: /x.png]"), "isMeta": True}, "like this"),
            (typed(command), "like this"),
            ({"type": "last-prompt", "lastPrompt": "/other"}, "/other"),
            (typed(pasted), "why? \nTypeError"),
        ):
            with self.subTest(record=record):
                self.add_transcript("s1", record)
                self.assertEqual(self.sessions()[0]["lastPrompt"], expected)

    def add_agent(self, name, folder="demo", minutes_ago=0, **meta):
        agents = self.home / "projects" / folder / "s1" / "subagents"
        agents.mkdir(parents=True, exist_ok=True)
        (agents / f"agent-{name}.meta.json").write_text(json.dumps(meta))
        transcript = agents / f"agent-{name}.jsonl"
        transcript.write_text("{}\n")
        moment = time.time() - minutes_ago * 60
        os.utime(transcript, (moment, moment))

    def test_agents_still_working_in_the_session(self):
        self.add_session(startedAt=(time.time() - 600) * 1000)
        self.assertEqual(self.sessions()[0].get("agents"), [])
        self.add_agent("a", description="Check permissions", agentType="Explore")
        self.add_agent("b", folder="worktree", agentType="Explore")
        self.add_agent("c", description="Already done", finished=True)
        self.add_agent("e", description="Stopped by the user", stoppedByUser=True)
        self.add_agent("d", description="Cut off in an earlier run", minutes_ago=60)
        self.assertEqual(
            self.sessions()[0]["agents"], [{"id": "a", "task": "Check permissions"}, {"id": "b", "task": "Explore"}]
        )

    def test_agent_stopped_by_claude_leaves_until_it_is_resumed(self):
        self.add_session()
        self.add_agent("a", description="Stopped", minutes_ago=10)
        self.add_agent("b", description="Still working", minutes_ago=10)
        notice = "<task-notification>\n<task-id>{}</task-id>\n<status>{}</status>\n</task-notification>"
        for minutes_ago, operation, name, status in [
            (10, "enqueue", "a", "killed"),
            (1, "enqueue", "b", "completed</status> it said <status>killed"),
            (1, "remove", "a", "killed"),
        ]:
            moment = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
            record = {"type": "queue-operation", "operation": operation, "timestamp": moment.isoformat()}
            self.add_transcript("s1", {**record, "content": notice.format(name, status)})
        self.assertEqual([agent["id"] for agent in self.sessions()[0]["agents"]], ["b"])
        self.add_agent("a", description="Stopped", minutes_ago=5)
        self.assertEqual([agent["id"] for agent in self.sessions()[0]["agents"]], ["a", "b"])

    def test_unreadable_agent_does_not_hide_the_session(self):
        self.add_session()
        self.add_agent("a", description="Check permissions")
        self.add_agent("b", description="No transcript yet")
        folder = self.home / "projects" / "demo" / "s1" / "subagents"
        (folder / "agent-b.jsonl").unlink()
        (folder / "agent-c.meta.json").write_text("{")
        (folder / "agent-c.jsonl").write_text("{}\n")
        self.assertEqual([agent["id"] for agent in self.sessions()[0].get("agents")], ["a"])

    def test_half_written_line_is_read_once_complete(self):
        self.add_session()
        self.add_transcript("s1", {"type": "last-prompt", "lastPrompt": "first"})
        file = self.home / "projects" / "demo" / "s1.jsonl"
        line = json.dumps({"type": "last-prompt", "lastPrompt": "second"}) + "\n"
        with file.open("a") as out:
            out.write(line[:20])
        self.assertEqual(self.sessions()[0].get("lastPrompt"), "first")
        with file.open("a") as out:
            out.write(line[20:])
        self.assertEqual(self.sessions()[0].get("lastPrompt"), "second")

    def add_kickoff(self, session_id, args, *records, command="kickoff", **data):
        text = f"<command-message>{command}</command-message>\n<command-name>/{command}</command-name>\n"
        first = {
            "type": "user",
            "timestamp": "2026-01-01T10:00:00.000Z",
            "cwd": "/work/shop",
            "gitBranch": "dev",
            "message": {"content": f"{text}<command-args>{args}</command-args>"},
            **data,
        }
        self.add_transcript(session_id, first, *records)

    def kickoffs(self):
        return self.office.state()["kickoffs"]

    def test_seven_latest_kickoffs_one_per_session(self):
        for day in range(1, 10):
            self.add_kickoff(f"k{day}", "feature: x", timestamp=f"2026-01-0{day}T10:00:00.000Z")
        self.add_kickoff("k3", "feature: again", timestamp="2026-01-10T10:00:00.000Z", command="flow")
        self.assertEqual([k["id"] for k in self.kickoffs()], ["k3", "k9", "k8", "k7", "k6", "k5", "k4"])

    def test_kickoff_type(self):
        cases = {
            "feature: export": "feature",
            "Bugfix: login": "bugfix",
            "bug: total": "bugfix",
            "hotfix cart": "hotfix",
            "featured products page": None,
            "take https://acme.atlassian.net/browse/SHOP-7": None,
        }
        for number, args in enumerate(cases):
            self.office = server.Office(self.home)
            self.add_kickoff(f"t{number}", args, timestamp=f"2026-01-01T10:00:0{number}.000Z")
            with self.subTest(args=args):
                self.assertEqual([k["type"] for k in self.kickoffs()][:1], [cases[args]])

    def test_kickoff_details(self):
        create = {"type": "tool_use", "id": "c1", "name": "mcp__atlassian__createJiraIssue", "input": {}}
        created = {
            "type": "tool_result",
            "tool_use_id": "c1",
            "content": [{"type": "text", "text": '{"data":{"key":"SHOP-12"}}'}],
        }
        self.add_kickoff(
            "k1",
            "feature: export the cart",
            {"type": "ai-title", "aiTitle": "Cart export"},
            {"type": "assistant", "gitBranch": "dev", "message": {"content": [create]}},
            {"type": "user", "gitBranch": "dev", "message": {"content": [created]}},
            {"type": "assistant", "gitBranch": "feature/shop-12-export", "message": {"content": []}},
            {"type": "pr-link", "prNumber": 9, "prUrl": "https://github.com/acme/shop/pull/9"},
            {"type": "assistant", "gitBranch": "dev", "message": {"content": []}},
        )
        [kickoff] = self.kickoffs()
        self.assertEqual(
            {k: kickoff.get(k) for k in ("title", "summary", "project", "at", "ticket", "branch", "pr")},
            {
                "title": "Cart export",
                "summary": "export the cart",
                "project": "shop",
                "at": "2026-01-01T10:00:00.000Z",
                "ticket": "SHOP-12",
                "branch": "feature/shop-12-export",
                "pr": {"number": 9, "url": "https://github.com/acme/shop/pull/9"},
            },
        )

    def test_resume_command_quotes_the_folder(self):
        self.add_kickoff("k1", "feature: x", cwd="/work/my shop")
        self.assertEqual([k.get("resume") for k in self.kickoffs()], ["cd '/work/my shop' && claude --resume k1"])

    def test_kickoff_takes_the_ticket_from_a_link(self):
        self.add_kickoff("k1", "take https://acme.atlassian.net/browse/SHOP-7 in UTF-8")
        self.assertEqual([k["ticket"] for k in self.kickoffs()], ["SHOP-7"])

    def test_ignores_quoted_kickoffs_and_temporary_folders(self):
        for number, folder in enumerate(("/private/tmp", "/tmp", "/var/folders/ab", "/private/var/folders/ab")):
            self.add_kickoff(f"tmp{number}", "feature: x", cwd=f"{folder}/demo")
        self.add_kickoff("skill", "feature: x", isMeta=True)
        quoted = "look: <command-name>/kickoff</command-name>"
        self.add_transcript("quoted", {"type": "user", "cwd": "/work/shop", "message": {"content": quoted}})
        self.add_kickoff("real", "feature: x")
        self.assertEqual([k["id"] for k in self.kickoffs()], ["real"])

    def test_projects_under_var_www_are_not_temporary(self):
        self.add_kickoff("k1", "feature: x", cwd="/var/www/shop")
        self.assertEqual([k["project"] for k in self.kickoffs()], ["shop"])

    def at(self, days_ago=0, hour=9):
        moment = datetime.now().replace(hour=hour, minute=0, second=0, microsecond=0) - timedelta(days=days_ago)
        return {"timestamp": moment.astimezone().isoformat(), "cwd": "/work/shop"}

    def turn(self, minutes, **when):
        return {"type": "system", "subtype": "turn_duration", "durationMs": minutes * 60000, **self.at(**when)}

    def cost(self, dollars, added=0, removed=0, run=1):
        lines = {"totalLinesAdded": added, "totalLinesRemoved": removed}
        return {"type": "cost-state", "startTime": run, "totalCostUSD": dollars, **lines}

    def stats(self, days):
        return self.office.state()["stats"][str(days)]

    def test_stats_add_up_each_range(self):
        self.add_transcript("today", self.turn(10), self.turn(5), self.cost(1.5, 20, 4))
        self.add_transcript("week", self.turn(30, days_ago=6), self.cost(2, 10, 1))
        self.add_transcript("month", self.turn(60, days_ago=29), self.cost(4))
        self.add_transcript("older", self.turn(90, days_ago=30), self.cost(8))
        totals = {
            days: [self.stats(days)[key] for key in ("sessions", "ms", "cost", "added", "removed")]
            for days in (1, 7, 30)
        }
        self.assertEqual(
            totals,
            {1: [1, 900000, 1.5, 20, 4], 7: [2, 2700000, 3.5, 30, 5], 30: [3, 6300000, 7.5, 30, 5]},
        )

    def test_stats_split_a_growing_cost_by_day_without_repeating_it(self):
        self.add_transcript("s", self.turn(1, days_ago=1), self.cost(2), self.cost(2), self.turn(1), self.cost(5))
        self.assertEqual(self.stats(1)["cost"], 3)
        self.assertEqual(self.stats(7)["cost"], 5)

    def test_stats_add_up_the_cost_of_each_run(self):
        runs = [self.cost(1, 300), self.cost(3, 50, run=2), self.cost(1.5, 310), self.cost(3, 50, run=2)]
        self.add_transcript("s", self.turn(1), *runs)
        self.assertEqual([self.stats(1)[key] for key in ("cost", "added")], [4.5, 360])

    def test_stats_use_the_local_day_and_hour(self):
        self.addCleanup(time.tzset)
        with unittest.mock.patch.dict(os.environ, {"TZ": "XXX6"}):
            time.tzset()
            evening = datetime.now().replace(hour=20, minute=30) - timedelta(days=1)
            stamp = evening.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            reply = {"type": "assistant", "timestamp": stamp, "message": {"id": "m1", "content": []}}
            self.add_transcript("s", reply, {**self.turn(5), "timestamp": stamp})
            stats = self.stats(7)
        self.assertEqual(stats["hours"][20], 1)
        self.assertEqual([day["ms"] // 60000 for day in stats["days"][-2:]], [5, 0])

    def test_stats_charts(self):
        reply = {"type": "assistant", "message": {"id": "m1", "content": []}, **self.at(hour=14)}
        self.add_transcript("s", reply, reply, self.turn(10), self.turn(20, days_ago=2))
        other = {**self.turn(40), "cwd": "/work/library"}
        self.add_transcript("t", other)
        self.add_transcript("tmp", {**self.turn(1), "cwd": "/private/tmp/x"})
        stats = self.stats(7)
        self.assertEqual([day["ms"] // 60000 for day in stats["days"]], [0, 0, 0, 0, 20, 0, 51])
        self.assertEqual(stats["days"][-1]["day"], datetime.now().strftime("%Y-%m-%d"))
        self.assertEqual({hour: n for hour, n in enumerate(stats["hours"]) if n}, {14: 1})
        self.assertEqual(
            [(project["name"], project["ms"] // 60000) for project in stats["projects"]],
            [("library", 40), ("shop", 30), ("temporary", 1)],
        )

    def test_session_work_time(self):
        self.add_session()
        self.add_transcript("s1", self.turn(10, days_ago=1), self.turn(5))
        self.assertEqual(self.sessions()[0].get("workMs"), 900000)

    def created_ticket(self, key):
        call = {"type": "tool_use", "id": key, "name": "mcp__atlassian__createJiraIssue", "input": {}}
        text = json.dumps({"data": {"key": key}})
        result = {"type": "tool_result", "tool_use_id": key, "content": [{"type": "text", "text": text}]}
        return [
            {"type": "assistant", "message": {"content": [call]}},
            {"type": "user", "message": {"content": [result]}},
        ]

    def on_branch(self, branch):
        return {"type": "assistant", "gitBranch": branch, "message": {"content": []}}

    def test_transcript_moved_to_a_worktree_folder_keeps_updating(self):
        self.add_session()
        self.add_transcript("s1", {"type": "last-prompt", "lastPrompt": "before"})
        self.assertEqual(self.sessions()[0]["lastPrompt"], "before")
        moved = self.home / "projects" / "demo-worktree" / "s1.jsonl"
        moved.parent.mkdir()
        (self.home / "projects" / "demo" / "s1.jsonl").rename(moved)
        with moved.open("a") as file:
            file.write(json.dumps({"type": "last-prompt", "lastPrompt": "after"}) + "\n")
        self.assertEqual(self.sessions()[0]["lastPrompt"], "after")

    def test_flow_follow_ups_keep_the_original_kickoff(self):
        later = {"command": "flow", "timestamp": "2026-01-03T10:00:00.000Z"}
        for args in ("", "merged", "SHOP-7", "ya hice push"):
            self.office = server.Office(self.home)
            session_id = f"k-{args}"
            self.add_kickoff(session_id, "feature: SHOP-7 export", timestamp="2026-01-02T10:00:00.000Z")
            self.add_kickoff(session_id, args, **later)
            with self.subTest(args=args):
                [kickoff] = [k for k in self.kickoffs() if k["id"] == session_id]
                self.assertEqual((kickoff["type"], kickoff["at"][:10]), ("feature", "2026-01-02"))

    def test_second_kickoff_starts_clean(self):
        pr = {"type": "pr-link", "prNumber": 1, "prUrl": "https://github.com/acme/shop/pull/1"}
        self.add_kickoff("k1", "feature: a", *self.created_ticket("SHOP-1"), pr, self.on_branch("feature/one"))
        self.add_kickoff("k1", "bugfix: b", self.on_branch("feature/one"), gitBranch="feature/one")
        [kickoff] = self.kickoffs()
        self.assertEqual((kickoff["ticket"], kickoff["branch"], kickoff["pr"]), (None, None, None))
        self.add_transcript("k1", *self.created_ticket("SHOP-2"), self.on_branch("bugfix/two"))
        [kickoff] = self.kickoffs()
        self.assertEqual((kickoff["ticket"], kickoff["branch"]), ("SHOP-2", "bugfix/two"))

    def pull(self, number):
        return {"type": "pr-link", "prNumber": number, "prUrl": f"https://github.com/acme/shop/pull/{number}"}

    def card(self):
        [kickoff] = self.kickoffs()
        return kickoff["type"], kickoff["ticket"], kickoff["branch"], kickoff["pr"] and kickoff["pr"]["number"]

    def test_first_kickoff_ignores_what_the_session_did_before(self):
        self.add_transcript("k1", self.on_branch("feature/old"), *self.created_ticket("SHOP-1"), self.pull(1))
        self.add_kickoff("k1", "feature: new", self.on_branch("feature/old"), gitBranch="feature/old")
        self.assertEqual(self.card(), ("feature", None, None, None))
        self.add_transcript("k1", self.on_branch("dev"), self.on_branch("feature/new"), self.pull(2))
        self.assertEqual(self.card(), ("feature", None, "feature/new", 2))

    def test_pull_request_of_the_starting_branch_is_not_the_task_one(self):
        self.add_kickoff("k1", "feature: new", self.on_branch("feature/old"), gitBranch="feature/old")
        self.add_transcript("k1", self.pull(1))
        self.assertEqual(self.card(), ("feature", None, None, None))
        self.add_transcript("k1", self.on_branch("feature/new"), self.pull(2))
        self.assertEqual(self.card(), ("feature", None, "feature/new", 2))

    def test_repeated_pull_request_of_the_previous_task_is_not_the_new_one(self):
        for start, *then in [("feature/old", "feature/new"), ("main",)]:
            with self.subTest(start=start):
                self.add_kickoff(start[:4], "feature: old", self.on_branch("feature/old"), self.pull(1))
                self.add_kickoff(start[:4], "feature: new", *map(self.on_branch, then), self.pull(1), gitBranch=start)
                pulls = {card["id"]: card["pr"] for card in self.kickoffs()}
                self.assertIsNone(pulls[start[:4]])
                self.add_transcript(start[:4], self.on_branch("feature/new"), self.pull(2), self.pull(1))
                pulls = {card["id"]: card["pr"] for card in self.kickoffs()}
                self.assertEqual(pulls[start[:4]]["number"], 2)

    def test_second_kickoff_of_the_same_ticket_gets_its_pull_request_back(self):
        branch = "feature/SHOP-7-cart"
        for start in (branch, "dev"):
            with self.subTest(start=start):
                self.add_kickoff(start[:3], "feature: other", self.on_branch("feature/other"), self.pull(1))
                self.add_kickoff(start[:3], "feature: SHOP-7 cart", self.on_branch(branch), self.pull(2))
                self.add_kickoff(start[:3], "feature: SHOP-7 cart", self.on_branch(branch), gitBranch=start)
                self.add_transcript(start[:3], self.pull(1), self.pull(2), self.pull(1))
                pulls = {card["id"]: card["pr"] for card in self.kickoffs()}
                self.assertEqual((pulls[start[:3]] or {}).get("number"), 2)

    def test_pull_request_of_a_kickoff_started_on_the_branch_of_its_ticket(self):
        branch = "feature/SHOP-7-cart"
        self.add_kickoff("s1", "feature: SHOP-7 cart", self.on_branch(branch), self.pull(1), gitBranch=branch)
        self.assertEqual(self.kickoffs()[0]["pr"]["number"], 1)

    def test_pull_request_of_a_kickoff_on_a_base_branch(self):
        self.add_kickoff("k1", "feature: new", self.on_branch("main"), self.pull(1), gitBranch="main")
        self.assertEqual(self.card(), ("feature", None, None, 1))

    def test_flow_with_a_type_starts_clean(self):
        self.add_kickoff("k1", "feature: SHOP-1 export", self.on_branch("feature/shop-1-export"), self.pull(1))
        self.add_kickoff("k1", "bugfix: totals", command="flow", gitBranch="feature/shop-1-export")
        self.assertEqual(self.card(), ("bugfix", None, None, None))

    def test_flow_resuming_a_branch_keeps_it(self):
        self.add_transcript("k1", self.on_branch("feature/export"), self.pull(1))
        self.add_kickoff("k1", "", command="flow", gitBranch="feature/export")
        self.assertEqual(self.card(), (None, None, "feature/export", 1))

    def test_docs_branch_after_the_merge_does_not_replace_the_task(self):
        self.add_kickoff("k1", "feature: export", *self.created_ticket("SHOP-9"))
        self.add_transcript("k1", self.on_branch("feature/shop-9-export"), self.pull(1), self.pull(2))
        self.add_transcript("k1", self.on_branch("chore/SHOP-9-docs"), self.pull(3), self.on_branch("develop"))
        self.assertEqual(self.card(), ("feature", "SHOP-9", "feature/shop-9-export", 2))

    def test_flow_with_the_ticket_of_the_branch_is_a_follow_up(self):
        (self.home / "jira.json").write_text('{"project": "SHOP"}')
        self.office = server.Office(self.home)
        self.add_kickoff("k1", "feature: export", self.on_branch("feature/shop-9-export"))
        self.add_kickoff("k1", "SHOP-9", command="flow", gitBranch="feature/shop-9-export")
        self.assertEqual(self.card(), ("feature", "SHOP-9", "feature/shop-9-export", None))
        self.add_kickoff("k1", "SHOP-10", command="flow", gitBranch="feature/shop-9-export")
        self.assertEqual(self.card(), (None, "SHOP-10", None, None))

    def test_develop_is_a_base_branch(self):
        self.add_kickoff("k1", "feature: x", self.on_branch("develop"))
        self.assertEqual(self.card(), ("feature", None, None, None))

    def test_ticket_typed_without_a_link(self):
        cases = {
            "SHOP-7": "SHOP-7",
            "MY_APP-7": "MY_APP-7",
            "bugfix: SHOP-8 login": "SHOP-8",
            "feature: UTF-8 names": None,
        }
        for number, (args, ticket) in enumerate(cases.items()):
            self.add_kickoff(f"k{number}", args)
            with self.subTest(args=args):
                self.assertEqual({k["id"]: k["ticket"] for k in self.kickoffs()}[f"k{number}"], ticket)

    def test_ticket_from_the_branch_needs_the_configured_project(self):
        (self.home / "jira.json").write_text('{"project": "SHOP"}')
        self.office = server.Office(self.home)
        self.add_kickoff("k1", "feature: x", self.on_branch("feature/export-shop-9"))
        self.add_kickoff("k2", "bugfix: y", self.on_branch("bugfix/error-404"))
        self.assertEqual({k["id"]: k["ticket"] for k in self.kickoffs()}, {"k1": "SHOP-9", "k2": None})

    def test_linked_ticket_wins_over_one_created_later(self):
        self.add_kickoff("k1", "take https://acme.atlassian.net/browse/SHOP-7", *self.created_ticket("SHOP-20"))
        self.assertEqual([k["ticket"] for k in self.kickoffs()], ["SHOP-7"])

    def test_a_malformed_session_does_not_hide_the_others(self):
        self.add_session(sessionId="good")
        for name, data in {"a": {}, "b": {"pid": os.getpid()}, "c": [], "d": {"pid": "x"}}.items():
            (self.home / "sessions" / f"{name}.json").write_text(json.dumps(data))
        self.assertEqual([s["id"] for s in self.sessions()], ["good"])

    def test_task_list_that_is_not_utf8(self):
        repo, tasks, _ = self.add_repo("main")
        (tasks / "main.md").write_bytes("- [x] Sesión\n".encode("latin-1"))
        self.add_session(cwd=str(repo))
        self.assertEqual([task["done"] for task in self.sessions()[0]["tasks"]], [True])

    def test_unusual_tool_input_does_not_break_the_state(self):
        odd = {"type": "tool_use", "id": "1", "name": "Quiz", "input": {"questions": ["what?"]}}
        broken = {"type": "assistant", "message": {"content": ["text"]}}
        self.add_session()
        self.add_transcript("s1", {"type": "assistant", "message": {"content": [odd]}}, broken)
        self.add_transcript("s1", {"type": "last-prompt", "lastPrompt": "still here"})
        session = self.sessions()[0]
        self.assertEqual((session["lastAction"], session["lastPrompt"]), ("Quiz", "still here"))

    def test_resume_command_for_a_deleted_worktree(self):
        self.add_kickoff("k1", "feature: x", cwd="/work/shop/.claude/worktrees/gone")
        self.assertEqual([k["resume"] for k in self.kickoffs()], ["cd /work/shop && claude --resume k1"])

    def test_no_resume_command_when_fish_would_misread_the_folder(self):
        self.add_kickoff("k1", "feature: x", cwd="/work/x\\'; echo pwned; #")
        self.assertEqual([k["resume"] for k in self.kickoffs()], [None])

    def test_submodule_is_its_own_project(self):
        library, _, _ = self.add_repo("main")
        parent = self.home.parent / "parent"
        subprocess.run(["git", "init", "-q", str(parent)], check=True)
        add = ["submodule", "--quiet", "add", str(library), "lib"]
        subprocess.run(["git", "-c", "protocol.file.allow=always", "-C", str(parent), *add], check=True)
        self.add_session(cwd=str(parent / "lib"))
        self.assertEqual(self.sessions()[0]["project"], "lib")


class ServerTest(DashboardTest):
    def setUp(self):
        super().setUp()
        self.server = server.Server(self.home, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def get(self, path, **headers):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(connection.close)
        connection.request("GET", path, headers=headers)
        return connection.getresponse()

    def next_state(self, stream):
        deadline = time.monotonic() + 5
        for line in stream:
            if time.monotonic() > deadline:
                self.fail("no new state in 5 seconds")
            if line.startswith(b"data: "):
                return json.loads(line[6:])["sessions"][0]["state"]

    def test_state_change_arrives_in_under_two_seconds(self):
        self.add_session(status="busy")
        response = self.get("/events")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Content-Type"), "text/event-stream")
        self.assertEqual(self.next_state(response), "working")
        self.add_session(status="waiting")
        start = time.monotonic()
        self.assertEqual(self.next_state(response), "needs-you")
        self.assertLess(time.monotonic() - start, 2)

    def test_rejects_foreign_hosts(self):
        for path in ("/", "/events"):
            with self.subTest(path=path):
                self.assertEqual(self.get(path, Host="evil.example").status, 403)
        self.assertEqual(self.get("/", Host=f"localhost:{self.port}").status, 200)

    def test_listens_only_on_loopback(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def launch(self, port, *args, **env):
        return subprocess.run(
            [sys.executable, server.__file__, str(port), *args],
            env={**os.environ, "BROWSER": "true", **env},
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_second_launch_reuses_the_running_server(self):
        proxy = "http://127.0.0.1:9"
        for env in ({}, {"http_proxy": proxy, "no_proxy": "", "NO_PROXY": ""}):
            with self.subTest(env=env):
                result = self.launch(self.port, **env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("Already running", result.stdout)

    def test_no_open_leaves_the_browser_alone(self):
        opened = self.home / "opened"
        browser = f"sh -c 'touch \"$0\"' {opened} %s"
        for args, expected in ((["--no-open"], False), ([], True)):
            with self.subTest(args=args):
                result = self.launch(self.port, *args, BROWSER=browser)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(opened.exists(), expected)

    def test_port_held_by_something_that_is_not_http(self):
        with socket.create_server(("127.0.0.1", 0)) as other:

            def greet():
                with contextlib.suppress(OSError):
                    while True:
                        client, _ = other.accept()
                        with client, contextlib.suppress(OSError):
                            client.sendall(b"SSH-2.0-demo\r\n")

            threading.Thread(target=greet, daemon=True).start()
            result = self.launch(other.getsockname()[1])
        self.assertIn("Could not use port", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_port_held_on_every_interface(self):
        with socket.create_server(("0.0.0.0", 0)) as other, self.assertRaises(OSError) as caught:
            server.Server(self.home, other.getsockname()[1]).server_close()
        self.assertEqual(caught.exception.errno, errno.EADDRINUSE)


if __name__ == "__main__":
    unittest.main()
