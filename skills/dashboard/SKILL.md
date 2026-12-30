---
name: dashboard
description: Open the local dashboard of Claude Code sessions in the browser - what each session is doing, which ones need the user, usage stats, and the latest kickoffs. Use when the user types /dashboard or asks to open the sessions dashboard.
---

# /dashboard

Run it with Bash and `run_in_background: true`, so the server lives as long as this session:

```bash
python3 ~/.claude/dashboard/server.py
```

The script opens the browser. Read its output once and reply in one line, in the user's language:

- `Dashboard at <url>`: give the link and say that it stops when this session closes.
- `Already running: <url>`: give the link; it lives in the session that started it.
- `Could not use port…`: another program holds 4747. Run it again with another port as the argument (e.g. `server.py 4748`).

It is read-only and listens only on `127.0.0.1`. Do not expose it to the network.
