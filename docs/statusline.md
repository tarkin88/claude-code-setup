# Status line

**English** · [Español](statusline.es.md)

Shows the directory, the git branch, the model and its effort, the context, the 5-hour usage and the session duration at the bottom of Claude Code. It is optional: the [installer](../README.md#2-run-the-installer) asks whether you want it.

![Status line: directory, branch, model, effort, context, 5-hour usage and duration, and a second line with task progress](images/statusline.png)

- Next to the branch, `*` means there are uncommitted changes and `(W)` that you are in a worktree.
- The context and 5-hour usage bars turn yellow at 70% and red at 90%.
- The colors come from your terminal theme, so they may differ from the image.

## Tasks

If the branch has `/kickoff` tasks, a second line shows the progress with the last one done, the current one and the next one. They come from `.scratch/tasks/<branch>.md`, with `/` replaced by `-`. This is how it progresses:

![Task line at four moments: at the start, halfway, on the last task and when finished](images/statusline-tasks.png)

## Removing it or adding it back

To remove the status line or add it back, run `~/.claude/install.py`.

[← Back to the README](../README.md)
