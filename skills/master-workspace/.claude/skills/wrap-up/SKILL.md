---
name: wrap-up
description: Close a working session properly. Writes a session note, files the outputs, cleans up stray files, updates the area's current.md and checks whether a dream is due. Use at the end of every task or session, or when the user says wrap up, done, log this or that's it for today.
---

# Wrap-up

1. **Session note.** Copy `memory/sessions/TEMPLATE.md` to `memory/sessions/YYYY-MM-DD_<area>_<what>.md` (add `_2`, `_3` if that name exists today) and fill every section. Quote the user's own words for any preference or decision. Write "none" for empty sections.
2. **Lessons.** Any fix worth remembering: one line at the bottom of `memory/lessons.md`.
3. **File the work.** Finished work into the area's `outputs/` with a dated name. Plans into `plans/`.
4. **Clean up.** Temporary or superseded files move to `_archive/YYYY-MM-DD_<original-name>`. Never delete anything.
5. **Update status.** Copy the area's `context/current.md` to `context/history/current_YYYY-MM-DD.md`, then rewrite `current.md`: what changed, open loops, next three steps, today's date.
6. **Dream check.** Count the notes in `memory/sessions/` (not TEMPLATE.md, not archive/). If there are 5 or more, say: "A dream is due (N session notes). Say dream when you want it."
7. **Repeated job check.** If this session did a job by hand that was done before, offer to make it a skill.
8. **Save point** (only if the workspace has version history): `git add -A` then `git commit -m "<area>: <what>, YYYY-MM-DD"`. Never push.
9. **Tell the user** in three lines: what was done, what is open, what needs their decision.
