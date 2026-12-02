# Claude skills

Free Claude skills, prompts and setups from Velorum AI. Each one comes from a short video: comment the keyword, and this is what you get. Every folder here works on its own, so take only what you need.

| Skill | What it does | Keyword | Page |
|---|---|---|---|
| [video-editor](skills/video-editor) | A Claude skill that turns raw talking-head footage into a cut, captioned, loudness-correct video with free tools on your own machine, then checks it. | EDITOR | [velorum-ai.com/resources/editor](https://velorum-ai.com/resources/editor) |
| [master-workspace](skills/master-workspace) | A Claude master workspace: one document you attach and say "interview me", plus the starter folder with three skills (dream, new-skill, wrap-up). | WORKSPACE | [velorum-ai.com/resources/workspace](https://velorum-ai.com/resources/workspace) |
| [website-playbook](skills/website-playbook) | One file you attach to Claude Code or Codex. It takes you from an empty folder to a live website on your own domain, one stage at a time. | WEBSITE | [velorum-ai.com/resources/website](https://velorum-ai.com/resources/website) |
| [client-outreach](skills/client-outreach) | Five copy-paste prompts for getting clients: ideal customer profile, buying signals, the email, follow-ups, and outreach rules for your Claude Project. | LIMIT | [relaystrike.com/resources/limit](https://relaystrike.com/resources/limit) |

## Install

**A skill folder** (video-editor) in Claude Code: copy it into `~/.claude/skills/` for every project, or `.claude/skills/` inside one project.

```bash
git clone https://github.com/Velorum-AI/claude-skills.git
mkdir -p ~/.claude/skills && cp -r claude-skills/skills/video-editor ~/.claude/skills/
```

**The master workspace:** copy `skills/master-workspace` to where you want your workspace, open Claude Code or Cowork there, attach `claude-master-workspace.md` and say **interview me**.

**The website playbook:** make an empty folder, open Claude Code or Codex in it, attach `website-playbook.md` and say **let's build my website**.

**The outreach prompts:** open each file, paste the prompt into Claude and fill in the `[BRACKETS]`. Start with prompt 1.

Each folder has its own README or start file with the details.

## Credits

Everything here was written for these drops. Tools and skills by other people (ffmpeg, whisper.cpp, faster-whisper, Remotion, Superpowers and others) are linked, not copied. The video-editor README lists each one with its licence.

## Licence

[MIT](LICENSE). Use it, change it, share it.

If one of these saves you an afternoon, star the repo. New skills land here first, one for each video.
