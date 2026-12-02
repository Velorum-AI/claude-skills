# 01. Setup

Everything in this kit is free and runs on your own machine. You need four things for the core edit and one more for motion graphics.

| Tool | What it does here | Required |
|---|---|---|
| Python 3.9 or newer | runs the scripts | yes |
| ffmpeg (with ffprobe) | every cut, encode and measurement | yes |
| whisper.cpp (`whisper-cli`) or faster-whisper | word-timed transcript | yes, one of them |
| numpy | silence finder, audio checks | yes |
| Pillow | caption fallback when ffmpeg has no libass | only without libass |
| Node.js | Remotion or HyperFrames motion graphics | only for motion |

## Check first

```bash
python3 scripts/check_setup.py
```

It prints what it found, what is missing, and the install command for your OS. Add `--json` for a machine-readable report, `--model path/to/ggml-model.bin` to test a specific whisper model, and `--dir path/to/footage` to check free space where you will work. Exit code 0 means ready.

It does not stop at imports: for each whisper engine it finds, it transcribes a 2-second test tone for real (whisper-cli with the model, or faster-whisper `tiny.en` in a separate process), so a broken install shows up here and not halfway through an edit. `--no-smoke` skips that if you are offline.

Pin `av` below 16 when you install faster-whisper. In our test, av 19 broke faster-whisper 1.2.1 (`open() got an unexpected keyword argument 'metadata_errors'`) and `pip install "av<16"` fixed it. A later faster-whisper release may lift this; the smoke test tells you.

## Install per OS

The Python packages go into a virtual environment (a `.venv` folder) in your project folder. Homebrew's Python and Debian 12+ or Ubuntu 23.04+ refuse a plain `pip install` with "externally-managed-environment" ([PEP 668](https://peps.python.org/pep-0668/)), and a venv also keeps the pinned `av` away from other projects. Activate it in every new terminal before you run the scripts (`. .venv/bin/activate`; on Windows `.venv\Scripts\activate`); then `python3` (or `python`) is the venv's Python. If you would rather not activate, call it directly: `.venv/bin/python scripts/check_setup.py`.

### macOS (Homebrew)

```bash
brew install ffmpeg whisper-cpp python@3.12
python3 -m venv .venv && . .venv/bin/activate
pip install numpy pillow
mkdir -p ~/.whisper-models
curl -L -o ~/.whisper-models/ggml-small.en.bin \
  https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin
brew install node        # only for motion graphics; Node 22 or newer
```

For faster-whisper as well (the second engine for the transcript diff), add `pip install faster-whisper "av<16"` inside the venv.

Homebrew's ffmpeg may come without libass and drawtext. That is fine: `captions.py` falls back to PNG captions with Pillow. If you want libass, install a build that includes it, for example the [homebrew-ffmpeg tap](https://github.com/homebrew-ffmpeg/homebrew-ffmpeg).

### Windows (winget or Chocolatey)

```powershell
winget install Gyan.FFmpeg            # or: choco install ffmpeg-full
winget install Python.Python.3.12
py -3 -m venv .venv
.venv\Scripts\activate
pip install numpy pillow faster-whisper "av<16"
winget install OpenJS.NodeJS.LTS      # only for motion graphics; Node 22 or newer
```

The Gyan "full" build includes libass. faster-whisper downloads its model the first time it runs. If you prefer whisper.cpp, build it from [ggml-org/whisper.cpp](https://github.com/ggml-org/whisper.cpp) and download a model as on macOS. On Windows the command is `python` or `py -3`, not `python3`.

### Linux (Debian or Ubuntu)

```bash
sudo apt install ffmpeg python3 python3-venv
python3 -m venv .venv && . .venv/bin/activate
pip install numpy pillow faster-whisper "av<16"
```

Distribution ffmpeg packages usually include libass. On Fedora, use `dnf` (`python3` there already includes `venv`).

Node.js, only for motion graphics: HyperFrames needs Node 22 or newer, and distribution packages are often older ([Ubuntu 24.04 ships 18](https://packages.ubuntu.com/noble/nodejs)). Install it with [nvm](https://github.com/nvm-sh/nvm) (`nvm install 22`) or from [NodeSource](https://github.com/nodesource/distributions), then check with `node --version`. `check_setup.py` warns below 22.

## Which whisper model

| Model | Use it when | Notes |
|---|---|---|
| `small.en` | English, a laptop, most talking-head work | our working default: good names and timing, fast enough on a recent laptop |
| `medium.en` | names keep coming out wrong | slower; try `--prompt` with the names first |
| `small` or `large-v3-turbo` | the speaker is not speaking English | pass `--language` |

`transcribe.py` looks for a model in this order: `--model`, the `WHISPER_MODEL` environment variable, then `~/.whisper-models/`, `~/whisper.cpp/models/` and the Homebrew share folders.

## Claude Code versus the Claude apps

- **Claude Code** (terminal or desktop): the full kit works. Install the skill folder to `~/.claude/skills/video-editor/` for every project, or `.claude/skills/video-editor/` inside one project ([Claude docs](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)). Claude runs the scripts on your files and can look at the stills it renders.
- **Claude apps** (web, desktop chat): upload the folder as a ZIP under Customize > Skills, with code execution turned on ([Claude help](https://support.claude.com/en/articles/12512180-using-skills-in-claude)). The skill then runs in a sandbox. Uploading large video into chat is limited, and the sandbox may not have whisper or your fonts. Use the apps for planning, scripts and the cut list; use Claude Code for the render.
- **API**: skills there run in a container "with no network access and no runtime package installation" ([Claude docs](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)). Not suited to this kit.

## Disk and speed

- Keep at least 5 GB free where you edit (our working default; `check_setup.py` warns below it). Proxies and renders add up.
- Large phone or camera files (4K or 8K HEVC) decode slowly. Make the proxy once, then work only on the proxy. Test every command on a 60-second slice first (`proxy.py --start 0 --duration 60`).
- Run long renders in the background and do not start two heavy encodes at once on a laptop.

## Fonts

Captions need a font file. `captions.py` looks for common bold sans fonts on your system and tells you which one it picked. To use your own, pass `--font path/to/Font-Bold.ttf`. Free options with open licences: [Inter](https://github.com/rsms/inter) and [Geist](https://github.com/vercel/geist-font) (SIL Open Font License).
