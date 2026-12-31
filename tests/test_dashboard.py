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

    def test_model_effort_and_context_of_the_last_reply(self):
        self.add_session()

        def reply(model, effort, *tokens, **data):
            keys = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
            message = {"model": model, "usage": {"output_tokens": 9, **dict(zip(keys, tokens))}, "content": []}
            return {"type": "assistant", "effort": effort, "message": message, **data}

        compacted = {"type": "system", "subtype": "compact_boundary", "compactMetadata": {"postTokens": 40}}
        for record, expected in (
            ({"type": "last-prompt", "lastPrompt": "hi"}, (None, None, None)),
            (reply("claude-opus-5-6", "medium", 1, 20, 300), ("claude-opus-5-6", "medium", 321)),
            (reply("<synthetic>", None, 0, 0, 0), ("claude-opus-5-6", "medium", 321)),
            (reply("claude-haiku-5-5", "low", 5, isSidechain=True), ("claude-opus-5-6", "medium", 321)),
            (compacted, ("claude-opus-5-6", "medium", None)),
            (reply("claude-haiku-5-5", None, 7), ("claude-haiku-5-5", None, 7)),
        ):
            with self.subTest(record=record):
                self.add_transcript("s1", record)
                session = self.sessions()[0]
                self.assertEqual(tuple(session.get(key) for key in ("model", "effort", "context")), expected)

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

    def test_stats_name_the_project_of_each_folder(self):
        for folder, project in (
            ("/var/www/shop", "shop"),
            ("/work/shop/.claude/worktrees/gone", "shop"),
            ("/private/tmp/x", "temporary"),
            ("/tmp/x", "temporary"),
            ("/var/folders/ab/x", "temporary"),
            ("/private/var/folders/ab/x", "temporary"),
        ):
            with self.subTest(folder=folder):
                self.add_transcript("s", {**self.turn(1), "cwd": folder})
                self.assertEqual([found["name"] for found in self.stats(1)["projects"]], [project])
                self.office = server.Office(self.home)
                (self.home / "projects" / "demo" / "s.jsonl").unlink()

    def test_session_work_time(self):
        self.add_session()
        self.add_transcript("s1", self.turn(10, days_ago=1), self.turn(5))
        self.assertEqual(self.sessions()[0].get("workMs"), 900000)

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
