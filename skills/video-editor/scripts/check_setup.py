#!/usr/bin/env python3
"""Check that this machine can run the video-editor kit, and print the commands that fix what is missing.

Checks: Python version, ffmpeg and ffprobe (and whether ffmpeg has libass subtitles,
drawtext, loudnorm, ebur128, silencedetect, freezedetect, blackdetect, libx264),
a transcriber (whisper.cpp's whisper-cli with a model file, or the faster-whisper
Python package), numpy, Pillow (needed for the caption fallback), Node.js (only
for motion frameworks), a usable caption font, and free disk space.

Exit code 0 when the core chain can run, 1 when something required is missing.

Examples:
  python3 scripts/check_setup.py
  python3 scripts/check_setup.py --json
  python3 scripts/check_setup.py --model ~/models/ggml-small.en.bin
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import has_encoder, has_filter  # noqa: E402

MODEL_DIRS = [
    "~/.whisper-models",
    "~/whisper.cpp/models",
    "~/models",
    "/opt/homebrew/share/whisper-cpp",
    "/usr/local/share/whisper-cpp",
    "/usr/share/whisper-cpp",
]
FONT_CANDIDATES = [
    # name fragments searched in common font folders, best first
    "InterTight-Bold", "InterTight-ExtraBold", "Inter-Bold", "Inter-SemiBold", "Geist-Bold", "Geist-SemiBold",
    "Arial Bold", "Helvetica", "DejaVuSans-Bold", "LiberationSans-Bold", "arialbd", "segoeuib", "Roboto-Bold",
]
FONT_DIRS = [
    "~/Library/Fonts", "/Library/Fonts", "/System/Library/Fonts", "/System/Library/Fonts/Supplemental",
    "/usr/share/fonts", "/usr/local/share/fonts", "~/.local/share/fonts", "~/.fonts", "C:/Windows/Fonts",
]


def os_name() -> str:
    s = platform.system()
    return {"Darwin": "mac", "Windows": "windows"}.get(s, "linux")


# Python packages go in a virtual environment in the project folder: Homebrew Python and
# Debian 12+ / Ubuntu 23.04+ refuse a plain pip install (PEP 668, "externally-managed-environment").
VENV = {
    "mac": "python3 -m venv .venv && . .venv/bin/activate",
    "linux": "python3 -m venv .venv && . .venv/bin/activate",
    "windows": "py -3 -m venv .venv && .venv\\Scripts\\activate",
}

FIX = {
    "ffmpeg": {
        "mac": "brew install ffmpeg",
        "windows": "winget install Gyan.FFmpeg   (or: choco install ffmpeg-full)",
        "linux": "sudo apt install ffmpeg   (Fedora: sudo dnf install ffmpeg)",
    },
    "libass": {
        "mac": "Optional. Homebrew's ffmpeg may ship without libass; the kit falls back to Pillow PNG captions. "
               "For libass, use a build that includes it, for example the homebrew-ffmpeg tap (see its README for options).",
        "windows": "Optional. The Gyan 'full' build includes libass: winget install Gyan.FFmpeg",
        "linux": "Optional. Distro ffmpeg packages usually include libass (sudo apt install ffmpeg).",
    },
    "whisper": {
        "mac": "brew install whisper-cpp, then download a model: "
               "mkdir -p ~/.whisper-models && curl -L -o ~/.whisper-models/ggml-small.en.bin "
               "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin   "
               "(or faster-whisper: " + VENV["mac"] + " && pip install faster-whisper \"av<16\")",
        "windows": VENV["windows"] + " && pip install faster-whisper \"av<16\"   "
                   "(or build whisper.cpp from github.com/ggml-org/whisper.cpp)",
        "linux": VENV["linux"] + " && pip install faster-whisper \"av<16\"   "
                 "(or build whisper.cpp from github.com/ggml-org/whisper.cpp)",
    },
    "faster-whisper": {k: VENV[k] + ' && pip install faster-whisper "av<16"   (optional if whisper-cli works; '
                       'in our test av 19 broke faster-whisper 1.2.1 and av<16 worked)' for k in ("mac", "windows", "linux")},
    "numpy": {k: VENV[k] + " && pip install numpy" for k in ("mac", "windows", "linux")},
    "pillow": {k: VENV[k] + " && pip install pillow" for k in ("mac", "windows", "linux")},
    "node": {
        "mac": "brew install node   (Node 22 or newer; only needed for Remotion or HyperFrames motion graphics)",
        "windows": "winget install OpenJS.NodeJS.LTS   (Node 22 or newer; only needed for motion graphics)",
        "linux": "Node 22 or newer (HyperFrames needs it; distribution packages are often older): "
                 "nvm (github.com/nvm-sh/nvm) then nvm install 22, or NodeSource (github.com/nodesource/distributions). "
                 "Only needed for motion graphics",
    },
    "python": {
        "mac": "brew install python@3.12",
        "windows": "winget install Python.Python.3.12",
        "linux": "sudo apt install python3 python3-venv",
    },
    "font": {
        "mac": "Install a bold sans font (for example Inter from fonts.google.com) or pass --font to captions.py",
        "windows": "Install a bold sans font (for example Inter from fonts.google.com) or pass --font to captions.py",
        "linux": "sudo apt install fonts-dejavu-core   (or install Inter from fonts.google.com)",
    },
}


def version_of(cmd: list) -> str:
    try:
        out = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=20)
        return out.stdout.decode("utf-8", errors="replace").strip().splitlines()[0] if out.stdout else ""
    except Exception:
        return ""


def find_model(explicit: str = "") -> str:
    if explicit:
        p = Path(explicit).expanduser()
        return str(p) if p.exists() else ""
    env = os.environ.get("WHISPER_MODEL", "")
    if env and Path(env).expanduser().exists():
        return str(Path(env).expanduser())
    for d in MODEL_DIRS:
        dp = Path(d).expanduser()
        if dp.is_dir():
            for name in ("ggml-small.en.bin", "ggml-small.bin", "ggml-base.en.bin", "ggml-medium.en.bin",
                         "ggml-large-v3-turbo.bin", "ggml-base.bin"):
                if (dp / name).exists():
                    return str(dp / name)
            anyb = sorted(dp.glob("ggml-*.bin"))
            if anyb:
                return str(anyb[0])
    return ""


def find_font() -> str:
    files = []
    for d in FONT_DIRS:
        dp = Path(d).expanduser()
        if dp.is_dir():
            try:
                files.extend(p for p in dp.rglob("*") if p.suffix.lower() in (".ttf", ".otf", ".ttc"))
            except PermissionError:
                continue
    for frag in FONT_CANDIDATES:
        for f in files:
            if frag.lower().replace(" ", "") in f.name.lower().replace(" ", ""):
                return str(f)
    return ""


def smoke_test(engine: str, model: str) -> str:
    """Transcribe 2 s of generated audio for real. Returns "" when it runs, else the error."""
    if not shutil.which("ffmpeg"):
        return "ffmpeg missing"
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "t.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                        "-ac", "1", "-ar", "16000", str(wav)], stdin=subprocess.DEVNULL, check=False)
        if engine == "whisper-cli":
            exe = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
            cmd = [exe, "-m", model, "-f", str(wav), "-np", "-nt"]
        else:
            code = ("from faster_whisper import WhisperModel\n"
                    "m = WhisperModel('tiny.en', device='cpu', compute_type='int8')\n"
                    f"segs, _ = m.transcribe({str(wav)!r}, word_timestamps=True)\n"
                    "list(segs)\n")
            cmd = [sys.executable, "-c", code]
        try:
            proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                                  timeout=300)
        except subprocess.TimeoutExpired:
            return "timed out after 300 s"
        if proc.returncode != 0:
            tail = proc.stderr.decode("utf-8", errors="replace").strip().splitlines()[-1:] or ["no output"]
            return tail[0][:200]
    return ""


def disk_free_gb(path: str) -> float:
    try:
        return shutil.disk_usage(path).free / 1e9
    except Exception:
        return -1.0


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="", help="path to a whisper.cpp ggml model to check")
    ap.add_argument("--dir", default=".", help="folder whose disk space to check (default: current)")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    ap.add_argument("--no-smoke", action="store_true",
                    help="skip the 2-second test transcription (faster-whisper downloads a small model for it)")
    args = ap.parse_args()

    osn = os_name()
    rows = []

    def add(name, ok, detail, required, fix_key=None):
        rows.append({"check": name, "ok": bool(ok), "detail": detail, "required": required,
                     "fix": (FIX[fix_key][osn] if fix_key and not ok else "")})

    py_ok = sys.version_info >= (3, 9)
    add("python >= 3.9", py_ok, platform.python_version(), True, "python")

    ff = shutil.which("ffmpeg")
    fp = shutil.which("ffprobe")
    add("ffmpeg", ff, version_of(["ffmpeg", "-version"]) if ff else "not found", True, "ffmpeg")
    add("ffprobe", fp, "found" if fp else "not found", True, "ffmpeg")
    libass = drawtext = False
    if ff:
        for f in ("loudnorm", "ebur128", "silencedetect", "freezedetect", "blackdetect", "concat", "overlay"):
            add(f"ffmpeg filter: {f}", has_filter(f), "present" if has_filter(f) else "missing", True, "ffmpeg")
        add("ffmpeg encoder: libx264", has_encoder("libx264"), "present" if has_encoder("libx264") else "missing", True, "ffmpeg")
        libass = has_filter("subtitles")
        drawtext = has_filter("drawtext")
        add("ffmpeg libass (subtitles filter)", libass,
            "present: captions burn with libass" if libass else "missing: captions use the Pillow PNG fallback",
            False, "libass")
        add("ffmpeg drawtext", drawtext, "present" if drawtext else "missing (not needed by this kit)", False)

    wc = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    model = find_model(args.model)
    fw = importlib.util.find_spec("faster_whisper") is not None
    add("whisper.cpp (whisper-cli)", wc, wc or "not found", False, "whisper")
    add("whisper.cpp model file", model, model or "no ggml-*.bin found (set WHISPER_MODEL or pass --model)", False, "whisper")
    add("faster-whisper (python)", fw, "importable" if fw else "not installed", False, "faster-whisper")
    ready_engines = []
    for engine, present in (("whisper-cli", bool(wc and model)), ("faster-whisper", fw)):
        if not present:
            continue
        if args.no_smoke:
            ready_engines.append(engine)
            continue
        err = smoke_test(engine, model)
        add(f"{engine} test transcription (2 s)", not err, "ran" if not err else f"failed: {err}", False,
            "whisper" if engine == "whisper-cli" else "faster-whisper")
        if not err:
            ready_engines.append(engine)
    add("a transcriber is ready", ready_engines, ", ".join(ready_engines) or "none that runs", True, "whisper")

    np_ok = importlib.util.find_spec("numpy") is not None
    add("numpy", np_ok, "importable" if np_ok else "not installed", True, "numpy")
    pil_ok = importlib.util.find_spec("PIL") is not None
    add("Pillow", pil_ok, "importable" if pil_ok else "not installed", not libass, "pillow")

    node = shutil.which("node")
    nv = version_of(["node", "--version"]) if node else ""
    major = int(re.sub(r"[^\d].*", "", nv.lstrip("v")) or 0) if nv else 0
    add("node (motion graphics only)", node, nv or "not found", False, "node")
    if node:
        add("node >= 22 (HyperFrames needs 22+)", major >= 22, nv, False, "node")

    font = find_font()
    add("caption font", font, font or "no bold sans font found", False, "font")

    free = disk_free_gb(args.dir)
    add("free disk >= 5 GB (our working default)", free >= 5, f"{free:.1f} GB free in {Path(args.dir).resolve()}", False)

    required_ok = all(r["ok"] for r in rows if r["required"])
    if args.json:
        print(json.dumps({"os": osn, "ready": required_ok, "font": font, "model": model,
                          "libass": libass, "checks": rows}, indent=2))
    else:
        print(f"video-editor setup check ({osn}, Python {platform.python_version()})\n")
        for r in rows:
            mark = "OK  " if r["ok"] else ("MISS" if r["required"] else "warn")
            print(f"[{mark}] {r['check']}: {r['detail']}")
            if r["fix"]:
                print(f"       fix: {r['fix']}")
        print()
        print("READY: the core chain can run." if required_ok else
              "NOT READY: fix the MISS lines above, then run this again.")
        if font:
            print(f"Caption font that captions.py will use by default: {font}")
        if model:
            print(f"Whisper model that transcribe.py will use by default: {model}")
    sys.exit(0 if required_ok else 1)


if __name__ == "__main__":
    main()
