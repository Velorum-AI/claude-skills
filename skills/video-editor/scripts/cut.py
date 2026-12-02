#!/usr/bin/env python3
"""Render an EDL to a cut in ONE ffmpeg pass, frame-exact, with short audio fades at every join.

Why one pass: cutting each piece with -ss/-t into separate files and joining them
with the concat demuxer drifts the picture 1 to 3 frames behind the voice over a
few joins, and every AAC piece adds its own priming. Here every kept piece is a
trim/atrim pair inside one filtergraph, joined by the concat FILTER.

Rules applied:
  - every boundary snaps once to the nearest frame of its source (round(t * fps)),
  - pieces from the same source that touch after snapping are merged (no fade notch in a word),
  - audio is trimmed by sample at the same snapped times, then fades in 12 ms and out 15 ms,
  - output is constant frame rate, h264 CRF 18, yuv420p, AAC 48 kHz, +faststart.

One clip or several. A piece may carry its own "source" (and "words") path, relative to
the EDL; pieces without one use the EDL's top-level "source" and "words". With a single
source the pieces are played in time order; with several (a main take plus a pickup, or
two clips) they play in the order they are listed. Make the EDL for several clips with
suggest_edl.py --join. All sources must share the frame rate (make proxies with the same
--fps); a source of a different size is scaled and padded to the first one.

Inputs: edl.json (pieces in source seconds), optionally --words (words.json of the
single source) to remap into the cut timeline; multi-clip EDLs carry their own words paths.
Outputs: cut.mp4, cut.json (pieces with snapped source and output times, frames),
cut_words.json (words that start inside a kept piece, end clamped to it, in cut seconds).

Render the final from the original camera file instead of the proxy with --source,
as long as both share the same timeline (proxy.py keeps it). Single source only.

Examples:
  python3 scripts/cut.py edit/edl.json --words edit/clip_16k_words.json
  python3 scripts/cut.py edit/edl.json --source ../clip.mov --out edit/cut_full.mp4
  python3 scripts/cut.py edit/edl_joined.json          # several clips, words from the EDL
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (progress_flags, EditorError, guard_output, has_filter, info, load_words, main_guard,  # noqa: E402
                     media_summary, need, run, write_json)

FADE_IN_S = 0.012
FADE_OUT_S = 0.015


def resolve(edl_path: Path, p: Optional[str]) -> Optional[Path]:
    if not p:
        return None
    q = Path(p).expanduser()
    return q if q.is_absolute() else (edl_path.parent / q)


def snap_pieces(pieces: List[Dict], fps: float, frames_of: Dict[int, int], ordered: bool) -> List[Dict]:
    seq = pieces if ordered else sorted(pieces, key=lambda x: float(x["start"]))
    snapped: List[Dict] = []
    for p in seq:
        a, b = float(p["start"]), float(p["end"])
        if b <= a:
            raise EditorError(f"piece with end <= start: {p}")
        src = p["_src"]
        fa = max(0, int(round(a * fps)))
        fb = min(frames_of[src], int(round(b * fps)))
        if fb <= fa:
            continue
        last = snapped[-1] if snapped else None
        if last and last["src"] == src and fa <= last["f1"] and fa >= last["f0"]:
            last["f1"] = max(last["f1"], fb)  # same source, touching or overlapping: merge
            last["text"] = (last["text"] + " " + p.get("text", "")).strip()
            continue
        snapped.append({"src": src, "f0": fa, "f1": fb, "text": p.get("text", ""),
                        "shift_ms": round(max(abs(fa / fps - a), abs(fb / fps - b)) * 1000, 1)})
    if not snapped:
        raise EditorError("no pieces left after snapping to frames")
    return snapped


def build_graph(pieces: List[Dict], fps: float, sr: int, media: List[Dict]) -> str:
    lines = []
    W, H = media[0]["width"], media[0]["height"]
    for s in range(len(media)):
        uses = [i for i, p in enumerate(pieces) if p["src"] == s]
        if not uses:
            continue
        k = len(uses)
        vprep = "null" if (media[s]["width"], media[s]["height"]) == (W, H) else \
            f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1"
        lines.append(f"[{s}:v]{vprep},split={k}" + "".join(f"[vs{i}]" for i in uses) + ";")
        lines.append(f"[{s}:a]aresample={sr},aformat=channel_layouts=stereo,asplit={k}"
                     + "".join(f"[as{i}]" for i in uses) + ";")
    for i, p in enumerate(pieces):
        v_start = media[p["src"]].get("v_start", 0.0)
        # video: select frames f0..f1-1 by time with a half-frame guard (robust to float pts)
        t0 = v_start + (p["f0"] - 0.5) / fps
        t1 = v_start + (p["f1"] - 0.5) / fps
        lines.append(f"[vs{i}]trim=start={max(0.0, t0):.6f}:end={t1:.6f},setpts=PTS-STARTPTS[v{i}];")
        # audio: the same snapped seconds, in the container timeline, sample-exact
        a0 = v_start + p["f0"] / fps
        a1 = v_start + p["f1"] / fps
        d = (p["f1"] - p["f0"]) / fps
        lines.append(
            f"[as{i}]atrim=start={a0:.6f}:end={a1:.6f},asetpts=PTS-STARTPTS,"
            f"afade=t=in:d={FADE_IN_S},afade=t=out:st={max(0.0, d - FADE_OUT_S):.6f}:d={FADE_OUT_S}[a{i}];")
    n = len(pieces)
    lines.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vout][aout]")
    return "\n".join(lines)


def remap_words(words_of: Dict[int, List[Dict]], pieces: List[Dict], fps: float) -> Tuple[List[Dict], int]:
    """Keep words that START inside a kept piece; clamp their end to the piece. Others were cut."""
    out, clamped = [], 0
    for p in pieces:
        s, e = p["f0"] / fps, p["f1"] / fps
        off = p["out_start"] - s
        for w in words_of.get(p["src"], []):
            if s - 0.03 <= w["start"] < e - 0.02:
                if w["end"] > e:
                    clamped += 1
                out.append({**w, "start": round(max(w["start"], s) + off, 3),
                            "end": round(min(w["end"], e) + off, 3)})
    return out, clamped


def collect_sources(edl: Dict, edl_path: Path, override: str) -> Tuple[List[Path], List[Optional[Path]], List[Dict]]:
    """Unique sources in first-use order, their words files, and the pieces tagged with a source index."""
    top_src = Path(override).expanduser() if override else resolve(edl_path, edl.get("source"))
    top_words = resolve(edl_path, edl.get("words"))
    sources: List[Path] = []
    words: List[Optional[Path]] = []
    tagged = []
    for p in edl.get("pieces", []):
        sp = resolve(edl_path, p.get("source")) or top_src
        if sp is None:
            raise EditorError("a piece has no source and the EDL has no top-level source")
        key = sp.resolve()
        idx = next((i for i, s in enumerate(sources) if s.resolve() == key), None)
        if idx is None:
            sources.append(sp)
            words.append(resolve(edl_path, p.get("words")) or (top_words if sp == top_src else None))
            idx = len(sources) - 1
        tagged.append({**p, "_src": idx})
    if override and len(sources) > 1:
        raise EditorError("--source only works for a single-source EDL")
    return sources, words, tagged


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("edl", help="edl.json (pieces in source seconds)")
    ap.add_argument("--source", default="", help="override the EDL's source video (single-source EDLs)")
    ap.add_argument("--words", default="", help="words.json in source seconds (single source), remapped to cut_words.json")
    ap.add_argument("--out", default="", help="output video (default: cut.mp4 beside the EDL)")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--preset", default="veryfast", help="x264 preset (default veryfast; use slow for a final)")
    ap.add_argument("--dry-run", action="store_true", help="write the filtergraph, cut.json and cut_words.json, do not render (use after a word fix)")
    args = ap.parse_args()

    need("ffmpeg")
    edl_path = Path(args.edl).expanduser()
    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    sources, words_files, tagged = collect_sources(edl, edl_path, args.source)
    if args.words:
        if len(sources) > 1:
            raise EditorError("--words is for a single-source EDL; multi-clip EDLs list words per clip "
                              "(suggest_edl.py --join adds them)")
        words_files = [Path(args.words).expanduser()]
    media = [media_summary(str(s)) for s in sources]
    fps = None
    for s, m in zip(sources, media):
        if not m["has_video"] or not m["audio_tracks"]:
            raise EditorError(f"{s} needs one video and one audio track")
        if abs(m["r_frame_rate"] - m["avg_frame_rate"]) > 0.01:
            raise EditorError(f"{s} looks variable frame rate ({m['r_frame_rate']:.3f} vs {m['avg_frame_rate']:.3f}). "
                              "Make a CFR proxy first: scripts/proxy.py")
        rate = m["avg_frame_rate"] or m["r_frame_rate"]
        if fps is None:
            fps = rate
        elif abs(rate - fps) > 0.01:
            raise EditorError(f"{s} is {rate:.3f} fps but the first source is {fps:.3f} fps; "
                              f"make both proxies with proxy.py --fps {fps:g}")
    frames_of = {i: (m["nb_frames"] or int(round(m["duration"] * fps))) for i, m in enumerate(media)}
    sr = 48000
    pieces = snap_pieces(tagged, fps, frames_of, ordered=len(sources) > 1)
    t = 0.0
    for p in pieces:
        p["source"] = str(sources[p["src"]])
        p["src_start"] = round(p["f0"] / fps, 6)
        p["src_end"] = round(p["f1"] / fps, 6)
        p["frames"] = p["f1"] - p["f0"]
        p["out_start"] = round(t, 6)
        t += p["frames"] / fps
        p["out_end"] = round(t, 6)
    out = Path(args.out).expanduser() if args.out else edl_path.with_name("cut.mp4")
    guard_output(out, sources)
    graph = build_graph(pieces, fps, sr, media)
    graph_file = out.with_suffix(".filtergraph.txt")
    graph_file.write_text(graph + "\n", encoding="utf-8")
    total = sum(p["frames"] for p in pieces)
    cut_info = {"sources": [str(s) for s in sources], "source": str(sources[0]), "fps": fps, "frames": total,
                "duration": round(total / fps, 6), "max_snap_shift_ms": max(p["shift_ms"] for p in pieces),
                "fades_ms": [FADE_IN_S * 1000, FADE_OUT_S * 1000], "pieces": pieces}
    cut_json = out.with_suffix(".json")
    write_json(cut_json, cut_info)

    words_of = {i: load_words(str(w)) for i, w in enumerate(words_files) if w is not None}
    if words_of:
        missing = [str(sources[i]) for i in range(len(sources)) if i not in words_of]
        if missing:
            info(f"warning: no words file for {', '.join(missing)}; its words are missing from the captions")
        remapped, clamped = remap_words(words_of, pieces, fps)
        wout = out.with_name(out.stem + "_words.json")
        total_words = sum(len(v) for v in words_of.values())
        write_json(wout, {"source": str(out), "timeline": "cut", "clamped_at_cut": clamped, "words": remapped})
        info(f"wrote {wout} ({len(remapped)} of {total_words} words kept, {clamped} ended at a cut)")

    if args.dry_run:
        info(f"dry run: wrote {graph_file} and {cut_json}")
        return
    if not has_filter("concat"):
        raise EditorError("this ffmpeg has no concat filter")
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", *progress_flags()]
    for s in sources:
        cmd += ["-i", str(s)]
    cmd += ["-filter_complex_script", str(graph_file), "-map", "[vout]", "-map", "[aout]",
            "-r", f"{fps:.6f}".rstrip("0").rstrip("."), "-fps_mode", "cfr",
            "-c:v", "libx264", "-crf", str(args.crf), "-preset", args.preset, "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", str(sr), "-movflags", "+faststart", str(out)]
    run(cmd, capture=False)
    got = media_summary(str(out))
    frames = got["nb_frames"]
    info(f"wrote {out}: {len(pieces)} pieces from {len(sources)} source(s), {total} frames planned, "
         f"{frames if frames is not None else '?'} frames rendered, {got['duration']:.3f} s")
    if frames is not None and frames != total:
        info(f"warning: frame count {frames} differs from plan {total}; check the end of the cut")
    info(f"wrote {cut_json} (max snap shift {cut_info['max_snap_shift_ms']} ms)")


if __name__ == "__main__":
    main_guard(main)
