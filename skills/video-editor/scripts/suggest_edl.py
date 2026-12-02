#!/usr/bin/env python3
"""Draft a cut list (EDL) from words.json + pauses.json. Claude and the person confirm it before any render.

What it does on its own (safe, reversible, listed in cuts_applied):
  - trims dead air before the first word and after the last (keeps a short lead and tail),
  - shortens long pauses to a target that depends on the pause type:
      sentence (after . ? !), beat (after , ; : or a list word), phrase (anything else),
  - drops isolated fillers (um, uh, erm...) only when there is silence on both sides.
What it only flags (needs a yes, listed in flags with a suggested cut):
  - retakes: the same 3+ words said again within --window seconds (keeps the LAST take),
  - immediate repeated words ("I I", "the the"),
  - hesitations: a long pause right after a function word (of, the, to...), left untouched,
  - soft fillers (basically, actually, kind of...), never cut without a yes,
  - boundaries that could not be placed in measured silence ("check by ear").

Every cut edge sits inside a measured pause, never on a transcript word edge.
Pause targets are our working defaults:
  reel          phrase 0.18 s, beat 0.30 s, sentence 0.22 s
  talking-head  phrase 0.30 s, beat 0.40 s, sentence 0.50 s

Apply flags after review by re-running with --apply 2,5 (flag ids). Applied flags move to
flags_done, overlapping cuts merge, and flags inside an applied cut close. If you edited
edl.json by hand, a re-run stops instead of overwriting it (pass --force to overwrite).

Several clips (a main take and a pickup, or two takes): make one EDL per clip, then join
them in play order with --join; reorder pieces by hand to put a pickup where its line was.

Examples:
  python3 scripts/suggest_edl.py --words edit/clip_16k_words.json --pauses edit/clip_16k_pauses.json \
      --source edit/clip_proxy.mp4 --preset reel --out edit/edl.json
  python3 scripts/suggest_edl.py ... --apply 1,3
  python3 scripts/suggest_edl.py --join edit/edl_main.json edit/edl_pickup.json --out edit/edl_joined.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (FILLERS, EditorError, info, load_words, main_guard, media_summary,  # noqa: E402
                     norm_word, write_json)

PRESETS = {
    "reel": {"phrase": 0.18, "beat": 0.30, "sentence": 0.22, "lead": 0.08, "tail": 0.15},
    "talking-head": {"phrase": 0.30, "beat": 0.40, "sentence": 0.50, "lead": 0.12, "tail": 0.25},
}
SLACK = 0.06            # a pause must exceed its target by this much before it is touched
LEAD_SHARE = 0.55       # share of kept silence that stays after the previous word (decay side)
MIN_AFTER = 0.06
MIN_PIECE = 0.12        # kept pieces shorter than this are merged away
SNAP_WINDOW = 0.30      # how far a word edge may be from a pause to snap into it
FUNCTION_WORDS = {"of", "the", "a", "an", "to", "and", "but", "or", "will", "is", "are", "was", "for", "with",
                  "in", "on", "at", "that", "my", "your", "our", "i", "we", "it's", "its", "this", "if", "so"}
LIST_WORDS = {"first", "second", "third", "next", "then", "finally", "step", "also"}
SOFT_FILLERS_1 = {"basically", "actually", "literally", "honestly"}
SOFT_FILLERS_2 = {("kind", "of"), ("sort", "of"), ("you", "know"), ("i", "mean"), ("in", "order")}


def classify(prev_text: str) -> str:
    t = prev_text.strip()
    if t.endswith((".", "?", "!")):
        return "sentence"
    if t.endswith((",", ";", ":")) or norm_word(t) in LIST_WORDS:
        return "beat"
    if norm_word(t) in FUNCTION_WORDS:
        return "hesitation"
    return "phrase"


def word_before(words: List[Dict], t: float) -> Optional[Dict]:
    cands = [w for w in words if w["start"] < t + 0.05]
    return cands[-1] if cands else None


def pause_near(pauses: List[Dict], t: float) -> Optional[Dict]:
    best, bestd = None, SNAP_WINDOW
    for p in pauses:
        d = 0.0 if p["start"] <= t <= p["end"] else min(abs(t - p["start"]), abs(t - p["end"]))
        if d <= bestd:
            best, bestd = p, d
    return best


def trim_range(p: Dict, target: float) -> Tuple[float, float]:
    after = max(MIN_AFTER, LEAD_SHARE * target)
    before = max(0.04, target - after)
    return round(p["start"] + after, 3), round(p["end"] - before, 3)


def subtract(span: Tuple[float, float], cuts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    pieces = [span]
    for a, b in sorted(cuts):
        nxt = []
        for s, e in pieces:
            if b <= s or a >= e:
                nxt.append((s, e))
                continue
            if a > s:
                nxt.append((s, a))
            if b < e:
                nxt.append((b, e))
        pieces = nxt
    return [(round(s, 3), round(e, 3)) for s, e in pieces]


def find_retakes(words: List[Dict], pauses: List[Dict], window: float, target: float) -> List[Dict]:
    norms = [norm_word(w["text"]) for w in words]
    flags, i = [], 0
    while i < len(words):
        found = None
        for n in (6, 5, 4, 3):
            if i + n > len(words):
                continue
            gram = norms[i:i + n]
            for j in range(i + 1, len(words) - n + 1):
                if words[j]["start"] - words[i]["start"] > window:
                    break
                if norms[j:j + n] == gram:
                    found = (j, n)
                    break
            if found:
                break
        if not found:
            i += 1
            continue
        j, n = found
        p_start = pause_near(pauses, words[i]["start"])
        p_end = pause_near(pauses, words[j]["start"])
        exact = bool(p_start and p_end and p_start is not p_end)
        a = trim_range(p_start, target)[0] if p_start else round(words[i]["start"] - 0.05, 3)
        b = trim_range(p_end, target)[1] if p_end else round(words[j]["start"] - 0.05, 3)
        if b > a:
            flags.append({
                "type": "retake",
                "start": words[i]["start"], "end": words[j]["start"],
                "cut": [a, b],
                "text": " ".join(w["text"] for w in words[i:j]),
                "retake_text": " ".join(w["text"] for w in words[j:j + n + 4]),
                "suggestion": "Earlier take of a line said again; keep the last take unless the earlier one is better.",
                "confidence": "high" if (n >= 4 and exact) else "check",
                "edges_in_silence": exact,
            })
        i = j
    return flags


def pieces_hash(pieces: List[Dict]) -> str:
    key = json.dumps([[round(float(p["start"]), 3), round(float(p["end"]), 3), p.get("source", "")]
                      for p in pieces])
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def refuse_hand_edits(out: Path, force: bool) -> None:
    """Re-running would replace pieces someone edited by hand. Stop unless --force."""
    if not out.exists() or force:
        return
    try:
        old = json.loads(out.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        raise EditorError(f"{out} exists and is not valid JSON; fix it or pass --force to overwrite")
    if old.get("generated") and pieces_hash(old.get("pieces", [])) != old["generated"]:
        backup = out.with_suffix(".hand.json")
        raise EditorError(f"{out} was edited by hand since it was generated. Re-running would lose those edits. "
                          f"Copy it (for example to {backup.name}) and pass --force, or write elsewhere with --out")


def merge_cuts(cuts: List[Dict]) -> List[Dict]:
    """Sort and merge overlapping or touching cuts into one, keeping every reason."""
    merged: List[Dict] = []
    for c in sorted(cuts, key=lambda c: c["start"]):
        if merged and c["start"] <= merged[-1]["end"] + 1e-3:
            last = merged[-1]
            merged[-1] = {"start": last["start"], "end": max(last["end"], c["end"]),
                          "reason": last["reason"] + "; " + c["reason"]}
        else:
            merged.append(dict(c))
    return merged


def join_edls(args) -> None:
    """Several per-clip EDLs -> one EDL whose pieces each name their own source and words file."""
    if not args.out:
        raise EditorError("--join needs --out (for example edit/edl_joined.json)")
    out = Path(args.out).expanduser()
    refuse_hand_edits(out, args.force)
    pieces: List[Dict] = []
    fps_seen = set()
    parts = []
    for e in args.join:
        ep = Path(e).expanduser()
        edl = json.loads(ep.read_text(encoding="utf-8"))
        if any(p.get("source") for p in edl.get("pieces", [])):
            raise EditorError(f"{ep} is already a joined EDL; join the per-clip EDLs instead")
        src = (ep.parent / edl["source"]).resolve()
        words = (ep.parent / edl["words"]).resolve() if edl.get("words") else None
        fps_seen.add(round(float(edl.get("fps", 0)), 2))
        open_flags = edl.get("stats", {}).get("flags_open", 0)
        if open_flags:
            info(f"note: {ep.name} still has {open_flags} open flag(s); resolve them in that EDL first")
        for p in edl.get("pieces", []):
            item = {**p, "source": os.path.relpath(src, out.resolve().parent)}
            if words:
                item["words"] = os.path.relpath(words, out.resolve().parent)
            pieces.append(item)
        parts.append({"edl": os.path.relpath(ep.resolve(), out.resolve().parent),
                      "kept_s": edl.get("stats", {}).get("kept_s")})
    if len(fps_seen) > 1:
        raise EditorError(f"the clips have different frame rates {sorted(fps_seen)}; make proxies with the same --fps")
    kept = sum(float(p["end"]) - float(p["start"]) for p in pieces)
    edl = {"version": 1, "fps": fps_seen.pop() if fps_seen else 0, "timeline": "source seconds, per piece source",
           "joined_from": parts, "pieces": pieces,
           "stats": {"kept_s": round(kept, 2), "pieces": len(pieces), "flags_open": 0},
           "how_to_review": "Pieces play in the order listed. Reorder, drop or move pieces by hand to place a "
                            "pickup where the line it replaces was; each piece keeps its own source and words."}
    edl["generated"] = pieces_hash(pieces)
    write_json(out, edl)
    info(f"wrote {out}: {len(pieces)} pieces from {len(parts)} clip(s), {kept:.2f} s")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--words", default="", help="words.json from transcribe.py (source timeline)")
    ap.add_argument("--pauses", default="", help="pauses.json from silences.py (same audio)")
    ap.add_argument("--source", default="", help="the video the EDL cuts (usually the proxy)")
    ap.add_argument("--join", nargs="+", default=None, metavar="EDL",
                    help="join per-clip EDLs, in play order, into one multi-clip EDL (needs --out)")
    ap.add_argument("--force", action="store_true", help="overwrite an EDL that was edited by hand")
    ap.add_argument("--preset", choices=sorted(PRESETS), default="reel")
    ap.add_argument("--window", type=float, default=12.0, help="seconds to look ahead for a retake (default 12)")
    ap.add_argument("--keep-fillers", action="store_true", help="do not drop isolated um/uh")
    ap.add_argument("--keep-pauses", action="store_true", help="do not shorten pauses (only trim head and tail)")
    ap.add_argument("--apply", default="", help="comma list of flag ids to apply as cuts")
    ap.add_argument("--out", default="", help="output EDL path (default edl.json beside the words file)")
    args = ap.parse_args()
    if args.join:
        join_edls(args)
        return
    if not (args.words and args.pauses and args.source):
        raise EditorError("give --words, --pauses and --source (or --join EDL EDL ... --out edl.json)")

    words = load_words(args.words)
    pdata = json.loads(Path(args.pauses).read_text(encoding="utf-8"))
    pauses = pdata.get("pauses", [])
    src = Path(args.source).expanduser()
    media = media_summary(str(src))
    dur = media["duration"]
    fps = media.get("avg_frame_rate") or 30.0
    pre = PRESETS[args.preset]
    out = Path(args.out).expanduser() if args.out else Path(args.words).with_name("edl.json")
    refuse_hand_edits(out, args.force)

    # 1. head and tail from measured speech, not word times
    speech = pdata.get("speech") or [{"start": 0.0, "end": dur}]
    onset, offset = speech[0]["start"], min(speech[-1]["end"], dur)
    span = (round(max(0.0, onset - pre["lead"]), 3), round(min(dur, offset + pre["tail"]), 3))
    applied: List[Dict] = []
    flags: List[Dict] = []

    # 2. pauses
    for p in pauses:
        if p["start"] <= span[0] + 0.01 or p["end"] >= span[1] - 0.01:
            continue
        prev = word_before(words, p["start"])
        kind = classify(prev["text"]) if prev else "phrase"
        if kind == "hesitation":
            if p["dur"] > pre["beat"]:
                flags.append({"type": "hesitation", "start": p["start"], "end": p["end"],
                              "cut": list(trim_range(p, pre["phrase"])),
                              "text": f"pause of {p['dur']:.2f} s after '{prev['text']}'",
                              "suggestion": "Mid-sentence hesitation. Trim only if the line still reads naturally.",
                              "confidence": "check"})
            continue
        target = pre[kind]
        if not args.keep_pauses and p["dur"] > target + SLACK:
            a, b = trim_range(p, target)
            applied.append({"start": a, "end": b, "reason": f"{kind} pause {p['dur']:.2f} s -> {target:.2f} s"})

    # 3. fillers
    for k, w in enumerate(words):
        n = norm_word(w["text"])
        before = pause_near(pauses, w["start"])
        after = pause_near(pauses, w["end"])
        if n in FILLERS:
            if not args.keep_fillers and before and after and before is not after:
                a, b = trim_range(before, pre["phrase"])[0], trim_range(after, pre["phrase"])[1]
                if b > a:
                    applied.append({"start": a, "end": b, "reason": f"isolated filler '{w['text']}'"})
                    continue
            flags.append({"type": "filler", "start": w["start"], "end": w["end"], "cut": [w["start"], w["end"]],
                          "text": w["text"], "suggestion": "Filler without clean silence around it; check by ear.",
                          "confidence": "check"})
        elif n in SOFT_FILLERS_1 or (k + 1 < len(words) and (n, norm_word(words[k + 1]["text"])) in SOFT_FILLERS_2):
            flags.append({"type": "soft_filler", "start": w["start"], "end": w["end"], "cut": None, "text": w["text"],
                          "suggestion": "Wording to tighten. Never cut without the speaker's yes.", "confidence": "info"})
        if k > 0 and n and n == norm_word(words[k - 1]["text"]) and w["start"] - words[k - 1]["end"] < 0.6:
            p = pause_near(pauses, w["start"])
            flags.append({"type": "repeat_word", "start": words[k - 1]["start"], "end": w["end"],
                          "cut": list(trim_range(p, pre["phrase"])) if p else [words[k - 1]["start"], w["start"]],
                          "text": f"{words[k - 1]['text']} {w['text']}",
                          "suggestion": "Word said twice. Confirm two voiced onsets in the waveform before cutting.",
                          "confidence": "check"})

    # 4. retakes
    flags += find_retakes(words, pauses, args.window, pre["sentence"])
    flags.sort(key=lambda f: f["start"])
    for idx, f in enumerate(flags, 1):
        f["id"] = idx

    # 5. apply chosen flags
    chosen = {int(x) for x in args.apply.split(",") if x.strip()} if args.apply else set()
    unknown = chosen - {f["id"] for f in flags}
    if unknown:
        raise EditorError(f"--apply: no flag with id {sorted(unknown)}; ids are listed by the last run")
    for f in flags:
        if f["id"] in chosen:
            if not f.get("cut"):
                raise EditorError(f"flag {f['id']} ({f['type']}) has no suggested cut; edit edl.json by hand")
            applied.append({"start": f["cut"][0], "end": f["cut"][1], "reason": f"flag {f['id']}: {f['type']}"})
            f["applied"] = True
    applied = merge_cuts(applied)
    for f in flags:   # a flag whose range is already removed by an applied cut is no longer open
        if not f.get("applied") and f.get("cut") and any(c["start"] <= f["cut"][0] and f["cut"][1] <= c["end"]
                                                         for c in applied):
            f["covered"] = True

    raw = subtract(span, [(c["start"], c["end"]) for c in applied])
    pieces = []
    for s, e in raw:
        if e - s < MIN_PIECE:
            flags.append({"id": len(flags) + 1, "type": "tiny_piece_dropped", "start": s, "end": e, "cut": None,
                          "text": "", "suggestion": "A sound under 0.12 s between two cuts was dropped; check by ear.",
                          "confidence": "check"})
            continue
        text = " ".join(w["text"] for w in words if s <= (w["start"] + w["end"]) / 2 < e)
        pieces.append({"start": s, "end": e, "text": text})
    if not pieces:
        raise EditorError("the draft EDL is empty; check pauses.json and words.json come from the same audio")

    kept = sum(p["end"] - p["start"] for p in pieces)
    edl = {
        "version": 1,
        "source": os.path.relpath(src.resolve(), out.resolve().parent),
        "fps": round(fps, 3),
        "timeline": "source seconds",
        "preset": args.preset,
        "pieces": pieces,
        "words": os.path.relpath(Path(args.words).resolve(), out.resolve().parent),
        "cuts_applied": applied,
        "flags": [f for f in flags if not f.get("applied") and not f.get("covered")],
        "flags_done": [f for f in flags if f.get("applied") or f.get("covered")],
        "stats": {"source_s": round(dur, 2), "kept_s": round(kept, 2), "removed_s": round(dur - kept, 2),
                  "pieces": len(pieces), "flags_open": sum(1 for f in flags if not f.get("applied") and not f.get("covered"))},
        "how_to_review": "Read pieces[].text top to bottom: it is the script of the cut. For each open flag, "
                         "listen to the range, then re-run with --apply <ids> or edit pieces by hand.",
    }
    edl["generated"] = pieces_hash(pieces)
    write_json(out, edl)
    n_open = edl["stats"]["flags_open"]
    info(f"wrote {out}: {len(pieces)} pieces, {kept:.2f} s kept of {dur:.2f} s, {n_open} open flag(s)")
    for f in flags:
        if f.get("applied") or f.get("covered"):
            continue
        cut = f"cut {f['cut'][0]:.2f}-{f['cut'][1]:.2f}" if f.get("cut") else "no cut"
        info(f"  flag {f['id']} [{f['type']}, {f['confidence']}] at {f['start']:.2f}s, {cut}: {f['text'][:70]}")


if __name__ == "__main__":
    main_guard(main)
