---
name: new-skill
description: Turn a job the user keeps asking for into a reusable skill. Use the second time the same kind of task is done by hand, or when the user says make this a skill, remember how to do this, or every time I ask for X.
---

# New skill

1. **Name the job** in a few words and confirm it with the user (for example "weekly client report").
2. **Collect the recipe** from what was just done: inputs, steps in order, where the output goes, the format, and the user's own corrections from this session.
3. **Write it** to `.claude/skills/<kebab-name>/SKILL.md` at the workspace root, so it can always be run by name. (A skill saved inside an area folder only appears once Claude is working in that area.) The frontmatter has `name` and a `description` that says what it does and when to use it, in the words the user would say. The body is numbered steps, plus rules and one good example if there is one.
4. **Supporting files** (a template, a checklist, a script) go next to SKILL.md in the same folder.
5. **List it** under "Recurring jobs" in the area's CLAUDE.md.
6. **Test it** in the next session (new skills may not load until then) on a real task, and fix what the user corrects.
