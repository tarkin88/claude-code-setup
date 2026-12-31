#!/usr/bin/env python3
"""Local dashboard of the Claude Code sessions."""

import argparse
import errno
import http.client
import json
import os
import re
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
RANGES = (1, 7, 30)
TOTALS = ("cost", "added", "removed", "ms")
TEMPORARY = ("/private/tmp/", "/private/var/folders/", "/tmp/", "/var/folders/")
MALFORMED = (ValueError, KeyError, TypeError, AttributeError)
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


class Transcript:
    """Digest of an append-only .jsonl: each refresh reads only what is new."""

    MARKERS = (
        b'"last-prompt"',
        b'"gitBranch"',
        b'"message"',
        b'"cost-state"',
        b'"turn_duration"',
        b'"queue-operation"',
        b'"compact_boundary"',
    )

    def __init__(self, path):
        self.path = path
        self.reset()

    def reset(self):
        self.offset = 0
        self.last_prompt = self.last_action = None
        self.model = self.effort = self.context = None
        self.stopped = {}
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
        self.measure(record)
        self.follow_context(record)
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

    def follow_context(self, record):
        if record.get("subtype") == "compact_boundary":
            # Its "postTokens" leaves out what gets loaded again, two or three times as much.
            self.context = None
        message = record.get("message")
        if record.get("type") != "assistant" or record.get("isSidechain"):
            return
        usage = message.get("usage")
        # Claude Code signs its own notices, such as an API error, as "<synthetic>".
        if usage and message.get("model") != "<synthetic>":
            self.model, self.effort = message.get("model"), record.get("effort")
            self.context = sum(
                usage.get(key) or 0
                for key in (
                    "input_tokens",
                    "cache_creation_input_tokens",
                    "cache_read_input_tokens",
                )
            )

    def today(self):
        return self.usage.setdefault(
            self.moment.date(), {**dict.fromkeys(TOTALS, 0), "hours": [0] * 24}
        )

    def read_block(self, block, record):
        if block.get("type") == "tool_use":
            self.last_action = describe(block)
        elif (
            block.get("type") == "text"
            and record["type"] == "user"
            and not record.get("isMeta")
            and (record.get("origin") or {}).get("kind") == "human"
            and not block["text"].startswith("<command-")
        ):
            # Claude Code does not write a "last-prompt" record for every message.
            self.last_prompt = PASTED.sub("", block["text"]).strip()


class Office:
    def __init__(self, home):
        self.home = Path(home)
        self.transcripts = {}

    def state(self):
        self.refresh_transcripts()
        return {
            "sessions": self.sessions(),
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
            "model": transcript and transcript.model,
            "effort": transcript and transcript.effort,
            "context": transcript and transcript.context,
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
