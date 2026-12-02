"""Shared helpers for the video-editor scripts. Python 3.9+, stdlib only.

Not meant to be run directly. Every other script imports it from the same folder.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

FILLERS = {"um", "uh", "erm", "ah", "uhm", "hmm", "mm", "er", "umm", "uhh"}
SOFT_FILLERS = {"basically", "actually", "literally", "like", "so", "right", "okay", "you know", "i mean", "kind of", "sort of"}


class EditorError(RuntimeError):
    """A clear, user-facing failure."""


def die(msg: str, code: int = 1) -> None:
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(code)


def info(msg: str) -> None:
    print(msg, file=sys.stderr)


def progress_flags() -> List[str]:
    """ffmpeg progress: one line every 5 s in a terminal, none when the output is captured
    (an agent's tool call), so long encodes do not flood the log."""
    return ["-stats", "-stats_period", "5"] if sys.stderr.isatty() else ["-nostats"]


def need(tool: str, hint: str = "") -> str:
    path = shutil.which(tool)
    if not path:
        extra = f" {hint}" if hint else " Run scripts/check_setup.py for install commands."
        raise EditorError(f"'{tool}' was not found on PATH.{extra}")
    return path


def run(cmd: List[str], capture: bool = True, check: bool = True) -> subprocess.CompletedProcess:
    """Run a command. Output is decoded with errors='replace' (whisper can print half a UTF-8 char)."""
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        stdin=subprocess.DEVNULL,
    )
    out = proc.stdout.decode("utf-8", errors="replace") if capture and proc.stdout is not None else ""
    err = proc.stderr.decode("utf-8", errors="replace") if capture and proc.stderr is not None else ""
    result = subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    if check and proc.returncode != 0:
        tail = "\n".join(err.strip().splitlines()[-15:])
        raise EditorError(f"command failed ({proc.returncode}): {' '.join(map(str, cmd[:6]))} ...\n{tail}")
    return result


def ffprobe(path: str) -> Dict[str, Any]:
    need("ffprobe")
    if not Path(path).exists():
        raise EditorError(f"file not found: {path}")
    res = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)])
    return json.loads(res.stdout)


def parse_rate(rate: str) -> float:
    if not rate or rate in ("0/0", "0"):
        return 0.0
    if "/" in rate:
        n, d = rate.split("/")
        return float(n) / float(d) if float(d) else 0.0
    return float(rate)


def video_stream(probe: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    for s in probe.get("streams", []):
        if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic", 0) == 0:
            return s
    return None


def audio_streams(probe: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]


def media_summary(path: str) -> Dict[str, Any]:
    p = ffprobe(path)
    v = video_stream(p)
    a = audio_streams(p)
    fmt = p.get("format", {})
    out: Dict[str, Any] = {
        "path": str(path),
        "duration": float(fmt.get("duration") or 0.0),
        "has_video": v is not None,
        "audio_tracks": len(a),
    }
    if v:
        rotation = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rotation = int(float(sd["rotation"]))
        tags_rot = (v.get("tags") or {}).get("rotate")
        if tags_rot:
            rotation = int(float(tags_rot))
        out.update(
            {
                "vcodec": v.get("codec_name"),
                "width": int(v.get("width", 0)),
                "height": int(v.get("height", 0)),
                "rotation": rotation,
                "pix_fmt": v.get("pix_fmt"),
                "r_frame_rate": parse_rate(v.get("r_frame_rate", "0/0")),
                "avg_frame_rate": parse_rate(v.get("avg_frame_rate", "0/0")),
                "nb_frames": int(v["nb_frames"]) if str(v.get("nb_frames", "")).isdigit() else None,
                "v_start": float(v.get("start_time") or 0.0),
                "color_transfer": v.get("color_transfer"),
                "color_primaries": v.get("color_primaries"),
            }
        )
    if a:
        out.update(
            {
                "acodec": a[0].get("codec_name"),
                "sample_rate": int(a[0].get("sample_rate", 0) or 0),
                "channels": int(a[0].get("channels", 0) or 0),
                "a_start": float(a[0].get("start_time") or 0.0),
            }
        )
    return out


def has_filter(name: str) -> bool:
    try:
        res = run(["ffmpeg", "-hide_banner", "-filters"], check=False)
    except FileNotFoundError:
        return False
    return re.search(rf"^\s*\S+\s+{re.escape(name)}\s", res.stdout, re.M) is not None


def has_encoder(name: str) -> bool:
    res = run(["ffmpeg", "-hide_banner", "-encoders"], check=False)
    return re.search(rf"^\s*\S+\s+{re.escape(name)}\s", res.stdout, re.M) is not None


def measure_loudness(path: str) -> Dict[str, float]:
    """Integrated loudness (LUFS), loudness range (LU) and true peak (dBTP) of the first audio track.

    Measured with ffmpeg's ebur128 filter on the file as given (measure the encoded file, not a WAV).
    """
    res = run(
        ["ffmpeg", "-nostats", "-hide_banner", "-i", str(path), "-map", "0:a:0",
         "-af", "ebur128=peak=true", "-f", "null", "-"],
        check=False,
    )
    text = res.stderr
    summary = text[text.rfind("Summary:"):] if "Summary:" in text else text
    def grab(pattern: str) -> Optional[float]:
        m = re.search(pattern, summary)
        return float(m.group(1)) if m else None
    i = grab(r"I:\s+(-?[\d.]+|-inf)\s+LUFS")
    lra = grab(r"LRA:\s+(-?[\d.]+)\s+LU")
    tp = grab(r"Peak:\s+(-?[\d.]+|-inf)\s+dBFS")
    if i is None:
        raise EditorError(f"could not measure loudness of {path} (no audio track?)")
    return {"I": i, "LRA": lra if lra is not None else 0.0, "TP": tp if tp is not None else 0.0}


def load_words(path: str) -> List[Dict[str, Any]]:
    """Load words from words.json (this kit), whisper.cpp -oj/-ojf output, or faster-whisper style dumps."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    words: List[Dict[str, Any]] = []
    if isinstance(data, dict) and "words" in data:
        for w in data["words"]:
            text = w.get("text", w.get("word", "")).strip()
            if text:
                words.append({"text": text, "start": float(w["start"]), "end": float(w["end"]),
                              **({"p": w["p"]} if "p" in w else {})})
    elif isinstance(data, dict) and "transcription" in data:
        for seg in data["transcription"]:
            text = seg.get("text", "").strip()
            off = seg.get("offsets", {})
            if text and off:
                words.append({"text": text, "start": off["from"] / 1000.0, "end": off["to"] / 1000.0})
    elif isinstance(data, dict) and "segments" in data:
        for seg in data["segments"]:
            for w in seg.get("words", []) or []:
                text = w.get("word", w.get("text", "")).strip()
                if text:
                    words.append({"text": text, "start": float(w["start"]), "end": float(w["end"])})
    elif isinstance(data, list):
        for w in data:
            if isinstance(w, (list, tuple)) and len(w) >= 3:
                words.append({"text": str(w[2]), "start": float(w[0]), "end": float(w[1])})
    if not words:
        raise EditorError(f"no words found in {path}")
    words.sort(key=lambda w: w["start"])
    return words


def norm_word(text: str) -> str:
    return re.sub(r"[^\w$%']+", "", text.lower())


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def srt_time(t: float) -> str:
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def guard_output(out: Path, inputs: List[Path]) -> None:
    """Never overwrite an input (protects the user's originals)."""
    o = out.resolve()
    for i in inputs:
        if i.exists() and o == i.resolve():
            raise EditorError(f"refusing to overwrite an input file: {out}")


def default_edit_dir(source: Path) -> Path:
    """Outputs go to an edit/ folder next to the footage unless told otherwise."""
    return source.resolve().parent / "edit"


def main_guard(fn) -> None:
    try:
        fn()
    except EditorError as e:
        die(str(e))
    except FileNotFoundError as e:
        die(f"file not found: {e.filename}")
    except json.JSONDecodeError as e:
        die(f"not valid JSON ({e.msg} at line {e.lineno}); check the file you passed")
    except KeyboardInterrupt:
        die("interrupted", 130)
