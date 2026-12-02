#!/usr/bin/env python3
"""List the words of a transcript that need a human check, before any cut or caption uses it.

Whisper mishears common words as well as names (a short phrase can come out as other words),
and nothing downstream catches it: the wrong words get burned into the captions. This
script lists:
  1. low-confidence words: probability under --threshold (default 0.5, our working default),
  2. disagreements with a second transcript of the same audio (--other): a second engine
     (faster-whisper vs whisper.cpp) or a second model (small.en vs medium.en). Where two
     transcribers disagree, at least one is wrong.

Each item has its time, the words around it and both readings. Writes <words stem>_review.txt
and .json. Listen to each listed time (or ask the person to), then fix with:
  python3 scripts/transcribe.py edit/clip_16k_words.json --fix "heard words=right words"

Examples:
  python3 scripts/review_transcript.py edit/clip_16k_words.json
  python3 scripts/transcribe.py edit/clip_16k.wav --engine faster-whisper --out edit/clip_fw_words.json
  python3 scripts/review_transcript.py edit/clip_16k_words.json --other edit/clip_fw_words.json
"""
from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import EditorError, info, load_words, main_guard, norm_word, write_json  # noqa: E402

CONTEXT = 4


def context(words: List[Dict], i: int, j: int) -> str:
    left = " ".join(w["text"] for w in words[max(0, i - CONTEXT):i])
    mid = " ".join(w["text"] for w in words[i:j])
    right = " ".join(w["text"] for w in words[j:j + CONTEXT])
    return f"{left} [{mid}] {right}".strip()


def low_confidence(words: List[Dict], threshold: float) -> List[Dict]:
    items = []
    for i, w in enumerate(words):
        p = w.get("p")
        if p is not None and not w.get("fixed") and float(p) < threshold:
            items.append({"kind": "low_confidence", "time": round(w["start"], 2), "p": float(p),
                          "heard": w["text"], "context": context(words, i, i + 1)})
    return items


def disagreements(a: List[Dict], b: List[Dict]) -> List[Dict]:
    na = [norm_word(w["text"]) for w in a]
    nb = [norm_word(w["text"]) for w in b]
    items = []
    sm = difflib.SequenceMatcher(a=na, b=nb, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        t = a[i1]["start"] if i1 < len(a) else (b[j1]["start"] if j1 < len(b) else 0.0)
        items.append({"kind": "engines_disagree", "time": round(t, 2),
                      "heard": " ".join(w["text"] for w in a[i1:i2]) or "(nothing)",
                      "other": " ".join(w["text"] for w in b[j1:j2]) or "(nothing)",
                      "context": context(a, i1, max(i1, i2))})
    return items


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", help="words.json from transcribe.py")
    ap.add_argument("--other", default="", help="a second words.json of the same audio (other engine or model)")
    ap.add_argument("--threshold", type=float, default=0.5, help="flag words under this probability (default 0.5)")
    ap.add_argument("--out", default="", help="report path (default <words stem>_review.txt)")
    args = ap.parse_args()

    words = load_words(args.words)
    items = low_confidence(words, args.threshold)
    agree = None
    if args.other:
        other = load_words(args.other)
        dis = disagreements(words, other)
        items += dis
        agree = round(1 - sum(1 for _ in dis) / max(1, len(words)), 3)
    items.sort(key=lambda x: x["time"])
    out = Path(args.out).expanduser() if args.out else Path(args.words).with_name(
        Path(args.words).stem + "_review.txt")
    lines = [f"Transcript review for {Path(args.words).name}: {len(items)} item(s) to check by ear.", ""]
    for it in items:
        if it["kind"] == "low_confidence":
            lines.append(f"{it['time']:7.2f} s  low confidence (p {it['p']:.2f}): '{it['heard']}'   {it['context']}")
        else:
            lines.append(f"{it['time']:7.2f} s  transcripts differ: '{it['heard']}' vs '{it['other']}'   {it['context']}")
    lines += ["", "Fix with: python3 scripts/transcribe.py <words.json> --fix \"heard words=right words\""]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(out.with_suffix(".json"), {"words": args.words, "other": args.other or None,
                                          "threshold": args.threshold, "items": items})
    for line in lines[:-2]:
        info(line)
    info(f"wrote {out} and {out.with_suffix('.json').name}")
    if not args.other:
        info("tip: a second transcript (--other) catches mishearings that whisper is confident about")


if __name__ == "__main__":
    main_guard(main)
