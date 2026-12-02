#!/usr/bin/env python3
"""Word-level transcript with timestamps: words.json, plus .srt and .txt.

Engines (auto-detected, or pick with --engine):
  whisper-cli     whisper.cpp, free and local. Needs a ggml model file
                  (search order: --model, $WHISPER_MODEL, ~/.whisper-models/, ~/whisper.cpp/models/).
  faster-whisper  Python package (in a venv: pip install faster-whisper "av<16"), word_timestamps=True, VAD on.

How whisper-cli is used: one normal pass (not word mode: -ml 1 is known to drop
speech and invent lines such as "Thanks for watching") with full JSON output and
DTW token timestamps (-dtw <model> -nfa; flash attention must be off or the DTW
times come back empty). Tokens are joined into words (a token that starts with a
space starts a new word). A word's start is its first token's DTW time minus
0.16 s, because DTW stamps a word about 0.16 to 0.19 s after its voiced onset
(our measurement). If the model has no DTW preset, token times are used instead.

Per-piece mode (--pieces cut.json): transcribe each kept piece of a cut alone,
padded with 0.4 s of silence, and add the piece offset back. Use it when captions
drift on a long cut; for short reels, the remapped words from cut.py are enough.

Fixes without re-transcribing: pass the words.json itself with --fix. Keys can be one word or
several ("two words=three new words"); "word@12.3" limits a fix to the run starting near 12.3 s.
--fix takes a JSON file {"wrong": "Right"} or inline pairs "wrong=Right,two words=one".
words.json, .srt and .txt are all rewritten. Low-confidence words are marked (?) in the .txt.
Proper nouns: --prompt "Comma, list, of, names" biases whisper toward them.

Word ends are not cut points. Cut in measured silence (silences.py).

Examples:
  python3 scripts/transcribe.py edit/clip_16k.wav
  python3 scripts/transcribe.py edit/clip_16k.wav --prompt "Claude, ffmpeg, Remotion"
  python3 scripts/transcribe.py edit/clip_16k_words.json --fix "heard words=right words,remotion=Remotion"
  python3 scripts/transcribe.py edit/cut.mp4 --pieces edit/cut.json --out edit/cut_words.json
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (EditorError, info, main_guard, need, norm_word, run, srt_time,  # noqa: E402
                     write_json)

MODEL_DIRS = ["~/.whisper-models", "~/whisper.cpp/models", "~/models",
              "/opt/homebrew/share/whisper-cpp", "/usr/local/share/whisper-cpp", "/usr/share/whisper-cpp"]
PAD_S = 0.4
DTW_LAG_S = 0.16
MIN_WPS = 0.6   # fewer words per second than this on speech means whisper skipped some
LOW_P = 0.5   # our working default: words under this probability are marked for review
DTW_PRESETS = ["tiny.en", "tiny", "base.en", "base", "small.en", "small", "medium.en", "medium",
               "large.v1", "large.v2", "large.v3.turbo", "large.v3"]


def find_model(explicit: str) -> str:
    if explicit:
        p = Path(explicit).expanduser()
        if not p.exists():
            raise EditorError(f"model not found: {p}")
        return str(p)
    env = os.environ.get("WHISPER_MODEL", "")
    if env and Path(env).expanduser().exists():
        return str(Path(env).expanduser())
    for d in MODEL_DIRS:
        dp = Path(d).expanduser()
        for name in ("ggml-small.en.bin", "ggml-small.bin", "ggml-medium.en.bin", "ggml-large-v3-turbo.bin",
                     "ggml-base.en.bin", "ggml-base.bin"):
            if (dp / name).exists():
                return str(dp / name)
    raise EditorError("no whisper.cpp model found. Download one, for example:\n"
                      "  mkdir -p ~/.whisper-models && curl -L -o ~/.whisper-models/ggml-small.en.bin "
                      "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.en.bin\n"
                      "or pass --model, or set WHISPER_MODEL.")


def dtw_preset(model_path: str) -> str:
    name = Path(model_path).name.lower().replace("ggml-", "").replace(".bin", "")
    name = re.sub(r"-q\d.*$", "", name).replace("-", ".")
    return name if name in DTW_PRESETS else ""


def to_wav16k(src: Path, dst: Path, start: Optional[float] = None, end: Optional[float] = None,
              pad: float = 0.0) -> None:
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error"]
    if start is not None:
        cmd += ["-ss", f"{start:.3f}"]
        if end is not None:
            cmd += ["-t", f"{end - start:.3f}"]
    cmd += ["-i", str(src), "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000"]
    if pad > 0:
        cmd += ["-af", f"adelay={int(pad * 1000)},apad=pad_dur={pad}"]
    cmd += ["-c:a", "pcm_s16le", str(dst)]
    run(cmd)


def tokens_to_words(segments: List[Dict[str, Any]], use_dtw: bool) -> List[Dict[str, Any]]:
    """Join whisper.cpp tokens into words. A token that starts with a space starts a new word."""
    words: List[Dict[str, Any]] = []
    for seg in segments:
        for tok in seg.get("tokens", []):
            text = tok.get("text", "")
            if not text or text.startswith("[_") or text.startswith("<|"):
                continue
            t0 = tok["offsets"]["from"] / 1000.0
            t1 = tok["offsets"]["to"] / 1000.0
            dtw = tok.get("t_dtw", -1)
            start = max(0.0, dtw / 100.0 - DTW_LAG_S) if (use_dtw and dtw is not None and dtw >= 0) else t0
            p = float(tok.get("p", 1.0))
            if (text.startswith(" ") or not words) and norm_word(text):
                words.append({"text": text.strip(), "start": start, "tok_start": t0, "tok_end": t1, "p": [p]})
            elif words:
                words[-1]["text"] += text.strip() if not text.startswith(" ") else text
                words[-1]["tok_end"] = max(words[-1]["tok_end"], t1)
                words[-1]["p"].append(p)
    # ends: the next word's start (minus a hair), capped by the word's own token length
    for i, w in enumerate(words):
        own = max(0.12, w["tok_end"] - w["tok_start"])
        nxt = words[i + 1]["start"] if i + 1 < len(words) else w["start"] + own
        w["end"] = max(w["start"] + 0.04, min(nxt - 0.01, w["start"] + min(own, 1.2)))
        w["p"] = round(min(w["p"]), 3)
        del w["tok_end"], w["tok_start"]
    for i in range(1, len(words)):  # monotonic
        if words[i]["start"] < words[i - 1]["start"]:
            words[i]["start"] = words[i - 1]["start"]
    return words


def run_whisper_cli(wav: Path, model: str, prompt: str, lang: str) -> Tuple[List[Dict], List[Dict], Dict]:
    exe = shutil.which("whisper-cli") or shutil.which("whisper-cpp")
    if not exe:
        raise EditorError("whisper-cli not found. Install whisper.cpp (mac: brew install whisper-cpp) "
                          "or use --engine faster-whisper.")
    preset = dtw_preset(model)
    with tempfile.TemporaryDirectory() as td:
        stem = Path(td) / "out"
        cmd = [exe, "-m", model, "-f", str(wav), "-l", lang, "-ojf", "-of", str(stem), "-np"]
        if preset:
            cmd += ["-dtw", preset, "-nfa"]
        if prompt:
            cmd += ["--prompt", prompt]
        run(cmd)
        path = Path(str(stem) + ".json")
        if not path.exists():
            raise EditorError("whisper-cli wrote no JSON; check the model file and the audio")
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    trans = data.get("transcription", [])
    segs = [{"start": s["offsets"]["from"] / 1000.0, "end": s["offsets"]["to"] / 1000.0, "text": s["text"].strip()}
            for s in trans if s.get("text", "").strip()]
    words = tokens_to_words(trans, use_dtw=bool(preset))
    return words, segs, {"words": len(words), "timing": f"dtw {preset} minus {DTW_LAG_S}s" if preset else "token offsets"}


def run_faster_whisper(wav: Path, model_name: str, prompt: str, lang: str) -> Tuple[List[Dict], List[Dict], Dict]:
    if importlib.util.find_spec("faster_whisper") is None:
        raise EditorError("faster-whisper is not installed. In a virtual environment: "
                          "python3 -m venv .venv && . .venv/bin/activate && pip install faster-whisper \"av<16\" "
                          "(in our test av 19 broke faster-whisper 1.2.1 and av<16 worked; see reference/01-setup.md)")
    from faster_whisper import WhisperModel  # type: ignore
    model = WhisperModel(model_name or "small.en", device="cpu", compute_type="int8")
    segments, _info = model.transcribe(str(wav), language=None if lang == "auto" else lang, beam_size=5,
                                       word_timestamps=True, vad_filter=True, initial_prompt=prompt or None)
    words, segs = [], []
    for s in segments:
        segs.append({"start": float(s.start), "end": float(s.end), "text": s.text.strip()})
        for w in s.words or []:
            if norm_word(w.word):
                words.append({"text": w.word.strip(), "start": float(w.start), "end": float(w.end),
                              "p": round(float(w.probability), 3)})
    return words, segs, {"words": len(words), "timing": "faster-whisper word_timestamps"}


def load_fixes(arg: str) -> Dict[str, str]:
    """A JSON file path, or inline pairs: "wrong=Right,two words=three new words,WORD@12.3=Right"."""
    path = Path(arg).expanduser()
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    if "=" not in arg:
        raise EditorError(f"--fix: no such file and no wrong=Right pairs: {arg}")
    pairs = [p.split("=", 1) for p in arg.split(",") if "=" in p]
    return {k.strip(): v.strip() for k, v in pairs}


def apply_fixes(words: List[Dict], fixes: Dict[str, str]) -> Tuple[List[Dict], int]:
    """Replace a word or a run of words. Keys are matched on normalised text; "words@12.3" only
    matches the run starting within 0.5 s of 12.3 s. The new words share the old run's time span,
    split by character length. Returns a new list (the input is not changed)."""
    rules = []
    for key, new in fixes.items():
        phrase, at = (key.rsplit("@", 1) + [None])[:2] if "@" in key else (key, None)
        toks = [norm_word(t) for t in phrase.split() if norm_word(t)]
        if not toks:
            raise EditorError(f"--fix: empty pattern in {key!r}")
        rules.append((toks, float(at) if at is not None else None, new.split()))
    rules.sort(key=lambda r: (r[1] is None, -len(r[0])))   # timed and longer patterns first
    out: List[Dict] = []
    n, i = 0, 0
    while i < len(words):
        hit = None
        for toks, at, new in rules:
            k = len(toks)
            run_ = words[i:i + k]
            if len(run_) == k and [norm_word(w["text"]) for w in run_] == toks and \
                    (at is None or abs(run_[0]["start"] - at) < 0.5):
                hit = (run_, new)
                break
        if not hit:
            out.append(dict(words[i]))
            i += 1
            continue
        run_, new = hit
        a0, a1 = run_[0]["start"], run_[-1]["end"]
        trail = run_[-1]["text"][len(run_[-1]["text"].rstrip(".,!?;:")):]
        total = sum(len(t) for t in new) or 1
        t = a0
        for j, txt in enumerate(new):
            span = (a1 - a0) * len(txt) / total
            item = {"text": txt + (trail if j == len(new) - 1 else ""), "start": round(t, 3),
                    "end": round(a1 if j == len(new) - 1 else t + span, 3), "p": 1.0, "fixed": True}
            if "piece" in run_[0]:
                item["piece"] = run_[0]["piece"]
            out.append(item)
            t += span
        n += 1
        i += len(run_)
    return out, n


def rebuild_segments(segs: List[Dict], words: List[Dict]) -> List[Dict]:
    """Segment text from the (fixed) words, so .srt and .txt match words.json."""
    out = []
    for s in segs:
        inside = [w["text"] for w in words if s["start"] - 0.05 <= w["start"] < s["end"]]
        out.append({**s, "text": " ".join(inside) if inside else s["text"]})
    return out


def write_outputs(out: Path, data: Dict, threshold: float) -> None:
    words, segs = data["words"], data["segments"]
    write_json(out, data)
    write_srt(out.with_suffix(".srt"), segs)
    lines = []
    for s in segs:
        toks = [f"{w['text']}(?)" if float(w.get("p", 1.0)) < threshold else w["text"]
                for w in words if s["start"] - 0.05 <= w["start"] < s["end"]]
        lines.append(f"[{s['start']:7.2f} - {s['end']:7.2f}] {' '.join(toks) if toks else s['text']}")
    out.with_suffix(".txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def wav_seconds(path: Path) -> float:
    import wave
    try:
        with wave.open(str(path), "rb") as w:
            return w.getnframes() / float(w.getframerate())
    except (wave.Error, OSError):
        return 0.0


def pick_engine(requested: str) -> str:
    if requested != "auto":
        return requested
    if shutil.which("whisper-cli") or shutil.which("whisper-cpp"):
        return "whisper-cli"
    if importlib.util.find_spec("faster_whisper") is not None:
        return "faster-whisper"
    raise EditorError("no transcriber found. Install whisper.cpp or faster-whisper (scripts/check_setup.py shows how).")


def transcribe_file(wav: Path, args) -> Tuple[List[Dict], List[Dict], Dict]:
    if args.engine == "faster-whisper":
        return run_faster_whisper(wav, args.model, args.prompt, args.language)
    return run_whisper_cli(wav, find_model(args.model), args.prompt, args.language)


def write_srt(path: Path, segs: List[Dict]) -> None:
    lines = []
    for i, s in enumerate(segs, 1):
        lines += [str(i), f"{srt_time(s['start'])} --> {srt_time(s['end'])}", s["text"], ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="audio or video (a 16 kHz mono WAV from proxy.py is fastest), or a words.json to re-fix")
    ap.add_argument("--out", default="", help="output words.json path (default: <input stem>_words.json beside input)")
    ap.add_argument("--engine", choices=["auto", "whisper-cli", "faster-whisper"], default="auto")
    ap.add_argument("--model", default="", help="whisper.cpp model path, or faster-whisper model name (default small.en)")
    ap.add_argument("--language", default="en", help="spoken language code, or 'auto' (default en)")
    ap.add_argument("--prompt", default="", help="names and terms the speaker says, comma separated")
    ap.add_argument("--fix", default="", help="word fixes: a JSON file {\"wrong\": \"Right\", \"WORD@12.3\": \"Right\"} or inline \"wrong=Right,WORD@12.3=Right\"")
    ap.add_argument("--pieces", default="", help="cut.json from cut.py: transcribe each kept piece of the cut alone")
    args = ap.parse_args()

    src = Path(args.input).expanduser()
    if not src.exists():
        raise EditorError(f"file not found: {src}")
    if src.suffix.lower() == ".json":   # re-apply fixes to an existing transcript, no re-transcription
        if not args.fix:
            raise EditorError("a .json input only makes sense with --fix (to correct words without re-transcribing)")
        data = json.loads(src.read_text(encoding="utf-8"))
        if "words" not in data or "segments" not in data:
            raise EditorError(f"{src} is not a words.json from transcribe.py")
        words, fixed = apply_fixes(data["words"], load_fixes(args.fix))
        data = {**data, "words": words, "segments": rebuild_segments(data["segments"], words),
                "stats": {**data.get("stats", {}), "fixed": data.get("stats", {}).get("fixed", 0) + fixed}}
        out = Path(args.out).expanduser() if args.out else src
        write_outputs(out, data, LOW_P)
        info(f"applied {fixed} fix(es); rewrote {out.name}, {out.with_suffix('.srt').name}, {out.with_suffix('.txt').name}")
        if fixed == 0:
            info("warning: no fix matched. Patterns match whole words in order, ignoring case and punctuation.")
        return
    need("ffmpeg")
    args.engine = pick_engine(args.engine)
    out = Path(args.out).expanduser() if args.out else src.with_name(f"{src.stem}_words.json")

    all_words: List[Dict] = []
    all_segs: List[Dict] = []
    stats: Dict[str, Any] = {}
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        if args.pieces:
            cut = json.loads(Path(args.pieces).read_text(encoding="utf-8"))
            ranges = [(float(pc["out_start"]), float(pc["out_end"])) for pc in cut.get("pieces", [])]
            if not ranges:
                raise EditorError(f"no pieces in {args.pieces}")
            for i, (a, b) in enumerate(ranges):
                wav = tmp / f"p{i:03d}.wav"
                to_wav16k(src, wav, a, b, pad=PAD_S)
                words, segs, st = transcribe_file(wav, args)
                shift = a - PAD_S
                for w in words:
                    w["start"] = min(max(w["start"] + shift, a), b)
                    w["end"] = min(max(w["end"] + shift, a), b)
                    w["piece"] = i
                for s in segs:
                    s["start"] = max(s["start"] + shift, a)
                    s["end"] = min(s["end"] + shift, b)
                all_words += words
                all_segs += segs
                stats = {**st, "words": len(all_words)}
                info(f"piece {i + 1}/{len(ranges)} ({a:.2f}-{b:.2f} s): {len(words)} words")
        else:
            wav = src
            if src.suffix.lower() != ".wav":
                wav = tmp / "in16k.wav"
                to_wav16k(src, wav)
            all_words, all_segs, stats = transcribe_file(wav, args)
            secs = wav_seconds(wav)
            if args.prompt and secs > 5 and len(all_words) / secs < MIN_WPS:
                info(f"warning: only {len(all_words)} words in {secs:.1f} s with --prompt. A prompt can make whisper "
                     "skip speech; transcribing again without it. Fix names afterwards with --fix.")
                args.prompt = ""
                all_words, all_segs, stats = transcribe_file(wav, args)
                stats = {**stats, "prompt_dropped": True}
            if secs > 5 and len(all_words) / secs < MIN_WPS:
                info(f"warning: only {len(all_words)} words in {secs:.1f} s. Check the .txt against the audio; "
                     "try another model or engine if speech is missing.")

    fixed = 0
    if args.fix:
        all_words, fixed = apply_fixes(all_words, load_fixes(args.fix))
        all_segs = rebuild_segments(all_segs, all_words)
    for w in all_words:
        w["start"] = round(w["start"], 3)
        w["end"] = round(w["end"], 3)
    for s in all_segs:
        s["start"] = round(s["start"], 3)
        s["end"] = round(s["end"], 3)
    data = {
        "source": str(src),
        "engine": args.engine,
        "model": args.model or ("small.en" if args.engine == "faster-whisper" else find_model("")),
        "language": args.language,
        "timeline": "cut" if args.pieces else "source",
        "stats": {**stats, "fixed": fixed, "low_confidence": sum(1 for w in all_words if float(w.get("p", 1.0)) < LOW_P)},
        "note": "Word ends are not cut points. Place cuts in measured silence (silences.py).",
        "words": all_words,
        "segments": all_segs,
    }
    write_outputs(out, data, LOW_P)
    info(f"wrote {out} ({len(all_words)} words, timing: {stats.get('timing', '?')}), "
         f"{out.with_suffix('.srt').name}, {out.with_suffix('.txt').name}")
    low = [w for w in all_words if float(w.get("p", 1.0)) < LOW_P]
    info(f"{len(low)} low-confidence word(s) (p < {LOW_P}) are marked (?) in the .txt. Check them, then run "
         f"python3 scripts/review_transcript.py {out}, and fix with: python3 scripts/transcribe.py {out} --fix \"wrong words=right words\"")


if __name__ == "__main__":
    main_guard(main)
