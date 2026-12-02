---
name: dream
description: Consolidate memory. Reads every session note since the last dream, finds patterns, updates lessons, proposes changes to the CLAUDE.md files, writes a dream report and archives the notes. Use when the user says dream, or when 5 or more session notes have piled up.
---

# Dream

A periodic pass that turns many session notes into a smarter workspace. Never run it in the middle of other work, and run one dream at a time.

1. **Gather.** Read every file in `memory/sessions/` (not TEMPLATE.md, not archive/), `memory/lessons.md`, and the last report in `memory/dreams/`. If your environment keeps its own automatic memory about the user (in Claude Code, `/memory` shows it), read that too: anything useful there becomes a proposal for the workspace files, which stay the source of truth.
2. **Extract.** From each note: the user's quoted words, what worked, what failed, lessons, open questions.
3. **Find patterns.**
   - The same preference said twice: a rule for WORKING-WITH-ME.md or the area's CLAUDE.md.
   - The same failure twice: a lesson with its fix.
   - The same job done twice by hand: a skill to make.
   - Two notes that contradict: ask the user, never pick silently.
   - A lesson that no longer holds: mark it superseded with the date.
4. **Tidy lessons.** Copy `memory/lessons.md` to `memory/backups/lessons_YYYY-MM-DD.md`, then rewrite it into clean sections, merge duplicates, keep every rule that still holds.
5. **Propose, do not impose.** Changes to any CLAUDE.md, WORKING-WITH-ME.md or a skill are written as proposals (the exact lines to add or change) for the user to approve. Apply them only after a yes.
6. **Report.** Write `memory/dreams/YYYY-MM-DD_dream.md`: notes processed, what was learned, lessons changed, proposals waiting, skills to make.
7. **Archive.** Move the processed notes to `memory/sessions/archive/`. Move, never delete.
8. **Tell the user** in five lines: what was learned, what changed, what needs their yes.
