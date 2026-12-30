#!/usr/bin/env python3
"""Local dashboard of the Claude Code sessions."""

import argparse
import errno
import http.client
import json
import os
import re
import shlex
import socket
import socketserver
import subprocess
import threading
import time
import webbrowser
from collections import Counter
from datetime import date, datetime, timedelta
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP = "ClaudeDashboard"
PAGE = Path(__file__).with_name("index.html")
# "shell" is a finished turn that left commands running in the background.
STATES = {
    "waiting": "needs-you",
    "idle": "your-turn",
    "shell": "your-turn",
    "busy": "working",
}
WAITING = {"permission prompt": "permission", "input needed": "question"}
KICKOFFS = 7
RANGES = (1, 7, 30)
TOTALS = ("cost", "added", "removed", "ms")
BASE_BRANCHES = {"dev", "develop", "main", "master", "staging", "HEAD", ""}
TEMPORARY = ("/private/tmp/", "/private/var/folders/", "/tmp/", "/var/folders/")
TICKET = r"[A-Z][A-Z0-9_]+-\d+"
MALFORMED = (ValueError, KeyError, TypeError, AttributeError)
COMMAND = re.compile(
    r"\s*(?:<command-message>.*?</command-message>\s*)?<command-name>/(kickoff|flow)</command-name>"
    r"(?:.*?<command-args>(.*?)</command-args>)?",
    re.DOTALL,
)

PASTED = re.compile(r"</?pasted_content[^>]*>")
STOPPED = re.compile(
    r"<task-id>(\w+)</task-id>(?:(?!<status>).)*<status>(?:killed|stopped|failed)</status>",
    re.DOTALL,
)


def is_alive(pid):
    # shortcut: a recycled pid passes as alive, compare procStart if ghost sessions ever show up
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def git(cwd, *args):
    result = subprocess.run(
        ["git", "-C", cwd, *args], check=False, capture_output=True, text=True
    )
    return result.stdout.strip()


@lru_cache(maxsize=None)
def main_checkout(cwd):
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if "/.git/modules/" in common:
        return Path(git(cwd, "rev-parse", "--show-toplevel"))
    if common:
        return Path(common).parent
    return Path(cwd.split("/.claude/worktrees/")[0])


def read_tasks(checkout, branch):
    try:
        text = (
            checkout / ".scratch" / "tasks" / f"{branch.replace('/', '-')}.md"
        ).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return [
        {"name": name, "done": mark != " "}
        for mark, name in re.findall(r"^- \[([ xX])\] (.+)", text, re.MULTILINE)
    ]


def read_agents(folders, started, stopped):
    """The subagents still working, by the files Claude Code keeps for each one."""
    found = []
    for folder in folders:
        for file in folder.glob("agent-*.meta.json"):
            name = file.name[: -len(".meta.json")]
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                # shortcut: one cut off without a notice stays until the session closes.
                touched = file.with_name(f"{name}.jsonl").stat().st_mtime * 1000
                over = data.get("finished") or data.get("stoppedByUser")
                # Its last lines reach the disk just after the notice, hence the margin.
                since = max(started, stopped.get(name[len("agent-") :], 0) + 2000)
                if not over and touched >= since:
                    task = data.get("description") or data.get("agentType")
                    found.append({"id": name[len("agent-") :], "task": task})
            except (OSError, *MALFORMED):
                continue
    return sorted(found, key=lambda agent: agent["id"])


def badge(data):
    status = data.get("status")
    if status == "waiting":
        return WAITING.get(data.get("waitingFor"), "needs-you")
    return "background" if status == "shell" else STATES.get(status, "unknown")


def describe(tool):
    data = tool.get("input") or {}
    questions = data.get("questions")
    if isinstance(questions, list) and questions and isinstance(questions[0], dict):
        return questions[0].get("question")
    if data.get("description"):
        return data["description"]
    return f"{tool['name']} {Path(data.get('file_path') or '').name}".strip()


def split_type(args):
    match = re.match(r"\s*(feature|bugfix|bug|hotfix)\b[:\s]*", args, re.IGNORECASE)
    if not match:
        return None, args.strip()
    kind = match[1].lower()
    return "bugfix" if kind == "bug" else kind, args[match.end() :].strip()


def ticket_in(args):
    """The ticket linked anywhere, or typed as the first word after the type."""
    match = re.search(rf"/browse/({TICKET})", args) or re.match(
        rf"(?!UTF-|ISO-|SHA-)({TICKET})\b", split_type(args)[1]
    )
    return match and match[1]


def names(branch, ticket):
    return bool(
        branch and ticket and re.search(rf"\b{ticket}\b", branch, re.IGNORECASE)
    )


class Transcript:
    """Digest of an append-only .jsonl: each refresh reads only what is new."""

    MARKERS = (
        b'"last-prompt"',
        b'"gitBranch"',
        b'"message"',
        b'"ai-title"',
        b'"pr-link"',
        b'"cost-state"',
        b'"turn_duration"',
        b'"queue-operation"',
    )

    def __init__(self, path):
        self.path = path
        self.reset()

    def reset(self):
        self.offset = 0
        self.last_prompt = self.last_action = self.title = self.kickoff = self.pr = None
        self.branch = self.current = self.created_ticket = self.previous_branch = None
        self.create_calls = set()
        self.stopped = {}
        self.seen_prs, self.earlier_prs = set(), set()
        self.cwd = self.moment = None
        self.usage = {}
        self.replies = set()
        self.spent = {}

    def refresh(self):
        size = self.path.stat().st_size
        if size < self.offset:
            self.reset()
        if size == self.offset:
            return
        with self.path.open("rb") as file:
            file.seek(self.offset)
            for line in file:
                if not line.endswith(b"\n"):
                    break
                self.offset += len(line)
                if any(marker in line for marker in self.MARKERS):
                    try:
                        self.read(json.loads(line))
                    except MALFORMED:
                        continue

    def read(self, record):
        kind = record.get("type")
        if kind == "last-prompt":
            self.last_prompt = record.get("lastPrompt") or self.last_prompt
        elif kind == "ai-title":
            self.title = record.get("aiTitle")
        elif kind == "pr-link" and self.is_task_pr(record.get("prUrl")):
            self.pr = {"number": record.get("prNumber"), "url": record.get("prUrl")}
        if kind == "pr-link":
            self.seen_prs.add(record.get("prUrl"))
        self.follow_branch(record.get("gitBranch"))
        self.measure(record)
        if kind == "queue-operation" and record.get("operation") == "enqueue":
            notice = STOPPED.search(record.get("content") or "")
            if notice:
                self.stopped[notice[1]] = self.moment.timestamp() * 1000
        message = record.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for block in content or []:
            self.read_block(block, record)

    def is_task_pr(self, url):
        if url in self.earlier_prs:
            return False
        if not self.branch and (self.previous_branch or "") not in BASE_BRANCHES:
            return False  # Still on the branch of the work before the kickoff.
        return not self.pr or self.current == self.branch

    def follow_branch(self, branch):
        if not branch:
            return
        self.current = branch
        if names(self.branch, self.ticket):
            return  # The task's own branch stays, whatever the session visits later.
        if branch != self.previous_branch:
            self.previous_branch = None
        if branch not in BASE_BRANCHES and (
            branch != self.previous_branch or names(branch, self.ticket)
        ):
            self.branch = branch

    def measure(self, record):
        self.cwd = self.cwd or record.get("cwd")
        if record.get("timestamp"):
            self.moment = datetime.fromisoformat(
                record["timestamp"].replace("Z", "+00:00")
            ).astimezone()
        if record.get("subtype") == "turn_duration":
            self.today()["ms"] += record.get("durationMs") or 0
        elif record.get("type") == "cost-state" and self.moment:
            # shortcut: the record has no date, so its cost goes to the last active day.
            spent = tuple(
                record.get(key) or 0
                for key in ("totalCostUSD", "totalLinesAdded", "totalLinesRemoved")
            )
            run = record.get("startTime")
            before = self.spent.get(run, (0, 0, 0))
            self.spent[run] = spent
            if spent != before:
                for key, new, old in zip(TOTALS, spent, before):
                    self.today()[key] += new - old
        elif record.get("type") == "assistant" and self.moment:
            # One reply spans several records with the same id.
            reply = (record.get("message") or {}).get("id")
            if reply not in self.replies:
                self.replies.add(reply)
                self.today()["hours"][self.moment.hour] += 1

    def today(self):
        return self.usage.setdefault(
            self.moment.date(), {**dict.fromkeys(TOTALS, 0), "hours": [0] * 24}
        )

    def read_block(self, block, record):
        if block.get("type") == "tool_use":
            self.last_action = describe(block)
            if block["name"].endswith("createJiraIssue"):
                self.create_calls.add(block["id"])
        elif (
            block.get("type") == "tool_result"
            and block.get("tool_use_id") in self.create_calls
        ):
            key = re.search(rf"key\W+({TICKET})", json.dumps(block.get("content")))
            self.created_ticket = self.created_ticket or (key and key[1])
        elif (
            block.get("type") == "text"
            and record["type"] == "user"
            and not record.get("isMeta")
        ):
            command = COMMAND.match(block["text"])
            if command:
                self.read_command(command[1], command[2] or "", record)
            elif (record.get("origin") or {}).get("kind") == "human" and not block[
                "text"
            ].startswith("<command-"):
                # Claude Code does not write a "last-prompt" record for every message.
                self.last_prompt = PASTED.sub("", block["text"]).strip()

    @property
    def ticket(self):
        return (self.kickoff and ticket_in(self.kickoff["args"])) or self.created_ticket

    def read_command(self, command, args, record):
        branch, asked = record.get("gitBranch"), ticket_in(args)
        same_task = asked and (
            asked == self.ticket or names(self.branch, asked) or names(branch, asked)
        )
        # shortcut: "/flow <description>" without its type passes as a follow-up, nothing tells it from "ya hice push".
        resumes = (
            command == "flow" and not split_type(args)[0] and (not asked or same_task)
        )
        if resumes and self.kickoff:
            return
        if not resumes:
            own_pr = {self.pr["url"]} if same_task and self.pr else set()
            self.earlier_prs = self.seen_prs - own_pr
            self.previous_branch = branch
            self.branch = self.created_ticket = self.pr = None
            self.create_calls.clear()
        self.kickoff = {"at": record["timestamp"], "cwd": record["cwd"], "args": args}


class Office:
    def __init__(self, home):
        self.home = Path(home)
        self.transcripts = {}
        try:
            self.jira_project = json.loads(
                (self.home / "jira.json").read_text(encoding="utf-8")
            )["project"]
        except (OSError, *MALFORMED):
            self.jira_project = None

    def state(self):
        self.refresh_transcripts()
        return {
            "sessions": self.sessions(),
            "kickoffs": self.kickoffs(),
            "stats": self.stats(),
        }

    def refresh_transcripts(self):
        for path in (self.home / "projects").glob("*/*.jsonl"):
            try:
                transcript = self.transcripts.setdefault(path.stem, Transcript(path))
                # Claude Code moves the file when the session enters or leaves a worktree.
                transcript.path = path
                transcript.refresh()
            except OSError:
                continue

    def sessions(self):
        found = []
        for file in sorted((self.home / "sessions").glob("*.json")):
            try:
                data = json.loads(file.read_text(encoding="utf-8"))
                if is_alive(data["pid"]):
                    found.append(self.session(data))
            except (OSError, *MALFORMED):
                continue  # Claude may be rewriting or deleting it right now.
        return found

    def session(self, data):
        checkout = main_checkout(data["cwd"])
        branch = git(data["cwd"], "branch", "--show-current")
        transcript = self.transcripts.get(data["sessionId"])
        return {
            "id": data["sessionId"],
            "name": data.get("name"),
            "project": checkout.name,
            "branch": branch,
            "tasks": read_tasks(checkout, branch),
            "agents": read_agents(
                (self.home / "projects").glob(f"*/{data['sessionId']}/subagents"),
                data.get("startedAt") or 0,
                transcript.stopped if transcript else {},
            ),
            "lastPrompt": transcript and transcript.last_prompt,
            "lastAction": transcript and transcript.last_action,
            "workMs": sum(day["ms"] for day in transcript.usage.values())
            if transcript
            else 0,
            "state": STATES.get(data.get("status"), "unknown"),
            "badge": badge(data),
            "since": data.get("statusUpdatedAt"),
        }

    def stats(self):
        return {str(days): self.stats_for(days) for days in RANGES}

    def stats_for(self, length):
        days = [date.today() - timedelta(days=ago) for ago in reversed(range(length))]
        totals = {"sessions": 0, **dict.fromkeys(TOTALS, 0), "hours": [0] * 24}
        by_day = dict.fromkeys(days, 0)
        by_project = Counter()
        for transcript in self.transcripts.values():
            used = {
                day: usage for day, usage in transcript.usage.items() if day in by_day
            }
            totals["sessions"] += bool(used)
            for day, usage in used.items():
                for key in TOTALS:
                    totals[key] += usage[key]
                totals["hours"] = [
                    total + count
                    for total, count in zip(totals["hours"], usage["hours"])
                ]
                by_day[day] += usage["ms"]
                by_project[self.project_of(transcript)] += usage["ms"]
        return {
            **totals,
            "days": [{"day": day.isoformat(), "ms": ms} for day, ms in by_day.items()],
            "projects": [
                {"name": name, "ms": ms} for name, ms in by_project.most_common() if ms
            ],
        }

    def project_of(self, transcript):
        cwd = transcript.cwd or ""
        return "temporary" if cwd.startswith(TEMPORARY) else main_checkout(cwd).name

    def kickoffs(self):
        started = [
            (transcript.kickoff["at"], session_id)
            for session_id, transcript in self.transcripts.items()
            if transcript.kickoff
            and not transcript.kickoff["cwd"].startswith(TEMPORARY)
        ]
        return [
            self.kickoff(session_id)
            for _, session_id in sorted(started, reverse=True)[:KICKOFFS]
        ]

    def ticket_of_branch(self, branch):
        if not branch or not self.jira_project:
            return None
        match = re.search(
            rf"\b{re.escape(self.jira_project)}-\d+\b", branch, re.IGNORECASE
        )
        return match and match[0].upper()

    def kickoff(self, session_id):
        transcript = self.transcripts[session_id]
        kind, summary = split_type(transcript.kickoff["args"])
        cwd = transcript.kickoff["cwd"]
        checkout = main_checkout(cwd)
        folder = cwd if Path(cwd).is_dir() else str(checkout)
        resume = f"cd {shlex.quote(folder)} && claude --resume {session_id}"
        return {
            "id": session_id,
            "type": kind,
            "title": transcript.title,
            "summary": summary[:200],
            "project": checkout.name,
            "at": transcript.kickoff["at"],
            # fish reads a backslash inside single quotes as an escape, so the quoting would not hold.
            "resume": None if "\\" in folder else resume,
            "ticket": transcript.ticket or self.ticket_of_branch(transcript.branch),
            "branch": transcript.branch,
            "pr": transcript.pr,
            "tasks": read_tasks(checkout, transcript.branch or ""),
        }


class Handler(BaseHTTPRequestHandler):
    server_version = APP

    def do_GET(self):
        port = self.server.server_address[1]
        # Without this check, a site that points its domain at 127.0.0.1 could read the sessions.
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.send_error(403)
        elif self.path == "/":
            self.reply("text/html; charset=utf-8")
            self.wfile.write(PAGE.read_bytes())
        elif self.path == "/events":
            self.reply("text/event-stream")
            self.stream()
        else:
            self.send_error(404)

    def reply(self, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def stream(self):
        sent = None
        try:
            while True:
                state = self.server.state()
                # Writing the empty comment is what reveals a closed tab.
                self.wfile.write(
                    b":\n\n" if state == sent else f"data: {state}\n\n".encode()
                )
                sent = state
                time.sleep(1)
        except ConnectionError:
            pass

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    def __init__(self, home, port):
        self.office = Office(home)
        self.lock = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)

    def server_bind(self):
        # macOS lets this bind succeed over a program that listens on every interface.
        with socket.socket() as probe:
            probe.settimeout(1)
            if probe.connect_ex(self.server_address) == 0:
                raise OSError(errno.EADDRINUSE, os.strerror(errno.EADDRINUSE))
        # HTTPServer.server_bind does a reverse DNS lookup that can take seconds.
        socketserver.TCPServer.server_bind(self)

    def state(self):
        with self.lock:
            return json.dumps(self.office.state())


def is_running(port):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        connection.request("GET", "/")
        return (connection.getresponse().getheader("Server") or "").startswith(APP)
    except (OSError, http.client.HTTPException):
        return False
    finally:
        connection.close()


def main(port, open_browser):
    url = f"http://127.0.0.1:{port}/"
    try:
        server = Server(Path.home() / ".claude", port)
    except OSError as error:
        if error.errno != errno.EADDRINUSE or not is_running(port):
            raise SystemExit(
                f"Could not use port {port}: {error.strerror}. Try another one: server.py <port>"
            )
        print(f"Already running: {url}")
        if open_browser:
            webbrowser.open(url)
        return
    print(f"Dashboard at {url}", flush=True)
    if open_browser:
        webbrowser.open(url)
    server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("port", nargs="?", type=int, default=4747)
    parser.add_argument("--no-open", action="store_true", help="do not open the browser")
    options = parser.parse_args()
    try:
        main(options.port, not options.no_open)
    except KeyboardInterrupt:
        pass
