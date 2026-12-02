# video-editor: a Claude skill for editing talking-head video

Give Claude your raw footage. Get back a cut, captioned, loudness-correct video that passed an automated check, plus every file that made it.

The skill is the operating procedure Claude follows: what to run, in what order, where to stop and ask you, and how to check the result. The scripts do the media work with free tools on your own machine. Nothing is uploaded anywhere.

## What it does

1. Checks your setup and tells you what to install.
2. Makes an editing proxy and a word-timed transcript, then lists the words it may have misheard for a check.
3. Drafts a cut list: trims dead air, shortens long pauses, drops lone "um"s, and flags retakes and filler for you to approve.
4. Renders the cut in one frame-exact pass, with silent joins, re-checks every join, and has you watch the cut with sound.
5. Optionally lays your approved motion graphics onto the cut (stills first, then motion).
6. Burns in captions last, on top of everything (word by word or phrases), inside the platform safe zone. It shows you stills of each version first; that is where Claude checks the captions stay off your face, and where you choose.
7. Normalises loudness (-14 LUFS for social by default) and measures it on the file that ships.
8. Exports for Reels, TikTok and Shorts (9:16, one preset for all three), YouTube (16:9), square, and a phone copy under a size cap.
9. Runs QC (aspect, codec, frame rate, loudness, true peak, black and frozen frames, silences) and gives you a watch-through list.

How to make the motion graphics, taste and review are covered in [PLAYBOOK.md](PLAYBOOK.md) and the reference files. Claude asks before any visual choice and shows you versions.

It never deletes or overwrites your originals. Everything it makes goes into an `edit/` folder next to your footage.

## Install

**Claude Code** (recommended): copy this folder to `~/.claude/skills/video-editor/` to use it in every project, or to `.claude/skills/video-editor/` inside one project ([Claude docs](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)).

```bash
mkdir -p ~/.claude/skills && cp -r video-editor ~/.claude/skills/
```

**Claude apps**: zip the folder and upload it under Customize > Skills, with code execution on ([Claude help](https://support.claude.com/en/articles/12512180-using-skills-in-claude)). The apps run skills in a sandbox, which suits planning and cut lists more than rendering. See [reference/01-setup.md](reference/01-setup.md).

## Requirements

- Python 3.9 or newer, with numpy (and Pillow if your ffmpeg has no libass)
- ffmpeg and ffprobe
- whisper.cpp (`whisper-cli` plus a model) or faster-whisper
- Node.js only for Remotion or HyperFrames motion graphics

Check everything at once:

```bash
python3 ~/.claude/skills/video-editor/scripts/check_setup.py
```

It prints the install command for your OS for anything missing; Python packages go into a virtual environment (`python3 -m venv .venv && . .venv/bin/activate`, then `pip install ...`). Full instructions for macOS, Windows and Linux are in [reference/01-setup.md](reference/01-setup.md).

## Your first prompt

Open Claude Code in the folder with your footage and say:

> Edit `my-clip.mov` into a 9:16 reel for Instagram and TikTok, word-by-word captions, as tight as it reads. Show me the cut list before you render.

Claude checks setup, asks what it cannot see from the file, transcribes, shows you the cut list, waits for your yes, shows caption stills, burns the one you pick, normalises, exports and runs QC. Then you watch it with sound.

More prompts for every stage are in [reference/10-prompts.md](reference/10-prompts.md).

## What is in the folder

| Path | What it is |
|---|---|
| `SKILL.md` | the procedure Claude follows |
| `PLAYBOOK.md` | the long guide for you: why each step works, practitioner tips, common mistakes |
| `reference/` | one file per stage, with commands, numbers and sources |
| `scripts/` | the tools: `check_setup`, `proxy`, `transcribe`, `review_transcript`, `silences`, `suggest_edl`, `cut`, `captions`, `loudness`, `export`, `qc` (each has `--help`) |
| `templates/` | a project brief, a taste file and an example cut list |
| `evals/` | three test cases to check the skill behaves |

## Numbers and sources

Every figure in these files links to its source (EBU, Netflix, BBC, Spotify, Apple, YouTube, the ffmpeg docs) or is marked "our working default", which means a setting that worked in a studio that edits this way every week, not a published standard. Platform safe zones come from secondary guides, because the platforms do not publish them as text. Check on your own phone.

## Credits and licences

- The scripts, templates and text in this folder were written for this skill.
- [ffmpeg](https://ffmpeg.org/) ([licence](https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md)), [whisper.cpp](https://github.com/ggml-org/whisper.cpp) (MIT) and [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (MIT) are called as tools; none of their code is copied here.
- [Remotion](https://www.remotion.dev/) is free for individuals, non-profits and companies of up to 3 employees; anyone else needs a Company License ([pricing](https://www.remotion.dev/pricing), [LICENSE.md](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md)). Its official agent skills are at [remotion-dev/skills](https://github.com/remotion-dev/skills); we link to them and do not copy them.
- [HyperFrames](https://github.com/heygen-com/hyperframes) (Apache 2.0) and its [skills](https://github.com/heygen-com/hyperframes/tree/main/skills), and [GSAP skills](https://github.com/greensock/gsap-skills) (MIT), are linked as alternatives for motion graphics.
- Related MIT-licensed skills worth reading: [ECC video-editing](https://github.com/affaan-m/ECC/tree/main/skills/video-editing), [claude-code-video-toolkit](https://github.com/digitalsamba/claude-code-video-toolkit), [manim_skill](https://github.com/adithya-s-k/manim_skill). Nothing from them is copied here.
- Caption reading-speed and line rules follow the [BBC subtitle guidelines](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/) and the [Netflix timed text style guide](https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide). Loudness follows [EBU R 128](https://tech.ebu.ch/docs/r/r128.pdf) measurement.
- Fonts are not included. Use your own or a free one such as [Inter](https://github.com/rsms/inter) (SIL Open Font License).
