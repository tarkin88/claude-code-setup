# Session dashboard

**English** · [Español](dashboard.es.md)

A local page that shows your open Claude Code sessions and your usage statistics. A `SessionStart` hook starts its server when you open Claude Code, without opening the browser: bookmark `http://127.0.0.1:4747`.

## Sessions

It looks like a terminal, and each open session is a panel with a character in their office, with whoever needs you first:

![Four sessions in panels with their pixel art offices: one is waiting for an answer, with its task list open, another is on your turn, and two are working; three have agents helping](images/dashboard-sessions.png)

### States

The label in the top right corner says what each session is doing, and the panel border takes its color:

| Label | Color | What it means |
|-------|-------|---------------|
| `! permission` | Red | Waiting for you to approve an action. |
| `! question` | Yellow | Waiting for you to answer a question. |
| `● your turn` | Green (blue in Rosé Pine) | Finished and waiting for your next message. |
| `● background` | Purple | Finished, but left commands running. |
| `● working` | Teal | Still going. |
| `? unknown` | Gray | Claude Code wrote a state the dashboard doesn't know. |

If it is waiting for another reason, it says `! needs you` in red. The tab title counts the sessions waiting for a permission or an answer.

### Agents

If the session has agents working, they appear behind the main character, who coordinates them:

1. The first one brainstorms at their own whiteboard.
2. The second one stands at the task board.
3. The third one discusses the ideas with the first.
4. The fourth one works at a desk in the back.

From the fifth on they are not drawn, but the panel says how many there are and what each one is doing. They are ordered by id, not by arrival: when one finishes or another arrives, the rest may change places. One that gets cut off midway may stay there until you close the session.

### Tasks and details

Each panel shows the progress of the branch's tasks (`.scratch/tasks/`), and the office whiteboard has one note per task, up to 15: green if done, yellow if pending.

Below the office you always see the model and its effort, the context tokens in use, the agents, the last action, the branch and the work time. Only the task list is folded: click the progress bar to open it. While a session waits for you, its last action is the question or permission shown at the top. The model and context are those of the last response, not counting the agents; after compacting, the context is hidden until the next one.

## Statistics

They are below the sessions, folded into one line with today's totals. Click it to see the charts for today, or for the last 7 or 30 days, which add the chart by day:

![7-day statistics with charts by day, hour and project, in light mode](images/dashboard-stats.png)

The cost is Claude Code's estimate, which it saves, like the lines, when each session closes. That is why neither includes open sessions; the session count and the work time do.

## Appearance

Two sessions fit per row, or one in windows narrower than about 1240 px, and the offices grow with the panel. They are all the same height. A single session gets a wider panel, up to 980 px. This is how everything looks on a wide screen:

![Wide view: four sessions with their offices at the top, two per row, and today's statistics folded into one line below](images/dashboard-wide.png)

You choose the theme at the top right:

- Everforest, the default.
- Rosé Pine: Dawn in light mode and Moon in dark mode.
- Catppuccin: Latte in light mode and Mocha in dark mode.
- Monokai Pro: unofficial version, inspired by [the original](https://monokai.pro/).

A button switches between light and dark; at first it follows the system. Each office window shows the sun in light mode and the moon in dark mode.

## Server

It is read-only, has no dependencies and only accepts connections from your machine. It reads internal Claude Code files (`sessions/` and `projects/`), whose format may change between versions.

The server keeps running when you close Claude Code, and other sessions reuse the same one. To stop it, for example after updating the repository (the next session starts the new version):

```sh
pkill -f 'server.py --no-open'
```

To start it by hand and open the browser, run `python3 ~/.claude/dashboard/server.py`; it accepts another port as an argument if 4747 is taken. If you don't want it to start on its own, remove its hook from `settings.json`.

[← Back to the README](../README.md)
