# <Name>'s workspace

Read this first in every session. It tells you who I am, where things live and how we work.

## Who I am
<2 to 4 lines: name, what they do, where, language.>

## The areas: which folder for what
| Area | What it is | Go here for |
|---|---|---|
| `<Area>/` | <one line> | <typical tasks> |

<If there is a Personal area:> If a task spans areas, start in `Personal/`.
If you are not sure which area a task belongs to, ask, or say which one you picked and why.

## Read order (every session)
1. This file.
2. `WORKING-WITH-ME.md`.
3. Once the task's area is clear: that area's `CLAUDE.md`, then its `context/current.md`.
4. `memory/lessons.md`, and the newest file in `memory/dreams/` if there is one.
Load other files only when the task needs them.

## House rules
- <their rules from the interview, in their words>
- Never delete a file. Move it to `_archive/YYYY-MM-DD_<original-name>`.
- Secrets never go in any file in this workspace. <where they keep them>.
- New finished work goes in the area's `outputs/`, named `YYYY-MM-DD_<what>.md`.

## How we work (rituals)
- **Write as you go.** When I state a preference or a rule, add it to the right file straight away, not at the end.
- **After each task:** run the `wrap-up` skill (session note, clean-up, update `current.md`).
- **Every 5 session notes:** tell me a dream is due and run the `dream` skill when I say yes.
- **Second time I ask for the same kind of job:** offer to turn it into a skill with `new-skill`.
- **Lessons:** when something goes wrong and we find the fix, add one line to `memory/lessons.md`.
- **These files are the source of truth.** Claude's own automatic memory may also keep notes about me. When they disagree, these files win, and anything useful in auto memory moves into them at the next dream.
<If they chose version history:>
- **Save points:** this workspace is a private git history. Wrap-up saves a commit at the end of every task. Never push it anywhere unless I ask.
