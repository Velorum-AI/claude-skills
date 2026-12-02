#!/usr/bin/env python3
"""Mechanical quality check of a deliverable. Writes <video>.qc.json; exit 0 = PASS, 1 = FAIL.

Checks (FAIL unless marked warn):
  aspect          matches the preset (reel 9:16, youtube 16:9, square 1:1) within 0.01
  video codec     h264, pix_fmt yuv420p
  frame rate      constant (r_frame_rate == avg_frame_rate), one of the standard rates (warn otherwise)
  duration        > 0, and within --expect-duration +-0.1 s when given
  audio           exactly one audio track, 48 kHz (warn otherwise), AAC
  loudness        integrated within --lufs +-1.5 LU (default -14), true peak <= --tp (default -1.0 dBTP),
                  measured with ebur128 on this encoded file
  black frames    no black stretch of 0.5 s or more (blackdetect), warn at the very start/end
  frozen picture  no stretch of 2 s or more where the picture does not change (freezedetect) (warn)
  silence         no silence of 1.5 s or more inside the video (silencedetect -50 dB) (warn)
  faststart       moov atom before mdat, so the video starts playing before it fully downloads (warn)
  colour tags     BT.709 tagged (warn)
  size            under --max-mb when given

It also writes <video>.sheet.png: --sheet stills (default 18) spread evenly over the whole
video, so a short video fills the sheet too. Look at it before you hand over.

What qc.py cannot check is listed under "not_checked" in the report: a person must
watch the whole video with sound before it counts as done.

Examples:
  python3 scripts/qc.py edit/final_reel.mp4 --preset reel
  python3 scripts/qc.py edit/final_youtube.mp4 --preset youtube --lufs -14
  python3 scripts/qc.py edit/final_phone.mp4 --preset reel --max-mb 25 --expect-duration 18.4
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (EditorError, info, main_guard, measure_loudness, media_summary, need, run,  # noqa: E402
                     write_json)

ASPECTS = {"reel": 9 / 16, "youtube": 16 / 9, "square": 1.0}
STANDARD_FPS = [23.976, 24, 25, 29.97, 30, 48, 50, 59.94, 60]
NOT_CHECKED = [
    "watched start to finish with sound by a person",
    "every cut sounds clean (no clipped first words, doubled words or clicks at joins)",
    "captions match the words and the timing feels right",
    "captions and graphics clear of the face and of the platform's buttons",
    "claims and numbers said on screen are true and sourced",
    "music or sound effects only if the person asked for them",
]


def detect(path: str, vf: str = "", af: str = "") -> str:
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-i", path]
    if vf:
        cmd += ["-map", "0:v:0", "-vf", vf]
    if af:
        cmd += ["-map", "0:a:0", "-af", af]
    cmd += ["-f", "null", "-"]
    return run(cmd, check=False).stderr


def faststart(path: str) -> bool:
    with open(path, "rb") as f:
        head = f.read(1024 * 1024)
    moov, mdat = head.find(b"moov"), head.find(b"mdat")
    return moov != -1 and (mdat == -1 or moov < mdat)


def contact_sheet(video: Path, n: int) -> Path:
    """n stills spread evenly over the whole video, 6 per row, every tile filled even on short videos."""
    m = media_summary(str(video))
    dur = m["duration"]
    frames = m.get("nb_frames") or int(dur * (m.get("avg_frame_rate") or 30))
    n = max(1, min(n, frames))
    cols = min(6, n)
    rows = -(-n // cols)
    tile_w = 270 if m.get("height", 0) > m.get("width", 0) else 320
    out = video.with_name(video.stem + ".sheet.png")
    # pick n frames at the middle of n equal slices, by frame number (exact, no empty tiles)
    picks = sorted({min(frames - 1, int((k + 0.5) * frames / n)) for k in range(n)})
    expr = "+".join(f"eq(n\\,{f})" for f in picks)
    run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(video),
         "-vf", f"select='{expr}',scale={tile_w}:-2,tile={cols}x{rows}:padding=6:color=black",
         "-fps_mode", "passthrough", "-frames:v", "1", "-update", "1", str(out)])
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--preset", choices=["reel", "youtube", "square", "any"], default="any")
    ap.add_argument("--lufs", type=float, default=-14.0)
    ap.add_argument("--lufs-tolerance", type=float, default=1.5)
    ap.add_argument("--tp", type=float, default=-1.0)
    ap.add_argument("--expect-duration", type=float, default=None)
    ap.add_argument("--max-mb", type=float, default=None)
    ap.add_argument("--out", default="", help="report path (default <video>.qc.json)")
    ap.add_argument("--sheet", type=int, default=18,
                    help="contact sheet with this many stills spread over the whole video (default 18, 0 = none)")
    args = ap.parse_args()

    need("ffmpeg")
    path = str(Path(args.video).expanduser())
    m = media_summary(path)
    results: List[Dict] = []

    def add(check: str, ok: bool, detail: str, severity: str = "fail") -> None:
        results.append({"check": check, "ok": bool(ok), "detail": detail, "severity": severity})

    if not m["has_video"]:
        raise EditorError("no video stream")
    w, h = m["width"], m["height"]
    if m.get("rotation") in (90, -90, 270, -270):
        w, h = h, w
    if args.preset != "any":
        ratio = ASPECTS[args.preset]
        add(f"aspect {args.preset}", abs(w / h - ratio) <= 0.01, f"{w}x{h}")
    add("h264", m["vcodec"] == "h264", str(m["vcodec"]))
    add("yuv420p", m["pix_fmt"] == "yuv420p", str(m["pix_fmt"]))
    cfr = abs(m["r_frame_rate"] - m["avg_frame_rate"]) < 0.01
    add("constant frame rate", cfr, f"r {m['r_frame_rate']:.3f}, avg {m['avg_frame_rate']:.3f}")
    add("standard frame rate", any(abs(m["avg_frame_rate"] - f) < 0.01 for f in STANDARD_FPS),
        f"{m['avg_frame_rate']:.3f} fps", "warn")
    vdur = (m["nb_frames"] / m["avg_frame_rate"]) if (m.get("nb_frames") and m["avg_frame_rate"]) else m["duration"]
    add("has duration", vdur > 0, f"{vdur:.3f} s video, {m['duration']:.3f} s container")
    if args.expect_duration is not None:
        add("duration as planned", abs(vdur - args.expect_duration) <= 0.1,
            f"{vdur:.3f} s vs planned {args.expect_duration:.3f} s")
    add("one audio track", m["audio_tracks"] == 1, f"{m['audio_tracks']} audio track(s)")
    if m["audio_tracks"]:
        add("audio 48 kHz", m.get("sample_rate") == 48000, f"{m.get('sample_rate')} Hz", "warn")
        add("audio aac", m.get("acodec") == "aac", str(m.get("acodec")), "warn")
        loud = measure_loudness(path)
        add(f"loudness {args.lufs:g} LUFS +-{args.lufs_tolerance:g}", abs(loud["I"] - args.lufs) <= args.lufs_tolerance,
            f"{loud['I']:.1f} LUFS")
        add(f"true peak <= {args.tp:g} dBTP", loud["TP"] <= args.tp, f"{loud['TP']:.1f} dBTP")
        sil = detect(path, af="silencedetect=noise=-50dB:d=1.5")
        spans = re.findall(r"silence_start: (-?[\d.]+)", sil)
        inner = [float(s) for s in spans if 0.3 < float(s) < vdur - 1.6]
        add("no long silence inside", not inner, f"silence starts at {inner}" if inner else "none of 1.5 s or more",
            "warn")
    blk = detect(path, vf="blackdetect=d=0.5:pix_th=0.10")
    blacks = [(float(a), float(b)) for a, b in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", blk)]
    inner_black = [b for b in blacks if b[0] > 0.05 and b[1] < vdur - 0.05]
    add("no black stretch inside", not inner_black, f"{inner_black}" if inner_black else "none of 0.5 s or more")
    edge_black = [b for b in blacks if b not in inner_black]
    if edge_black:
        add("no black at start or end", False, f"{edge_black}", "warn")
    frz = detect(path, vf="freezedetect=n=-60dB:d=2")
    freezes = re.findall(r"freeze_start: ([\d.]+)", frz)
    add("no frozen picture (2 s+)", not freezes, f"freeze at {freezes}" if freezes else "none", "warn")
    add("faststart", faststart(path), "moov before mdat" if faststart(path) else "moov at the end", "warn")
    add("BT.709 colour tags", m.get("color_primaries") == "bt709" or m.get("color_transfer") == "bt709",
        f"primaries {m.get('color_primaries')}, transfer {m.get('color_transfer')}", "warn")
    size_mb = Path(path).stat().st_size / (1024 * 1024)
    if args.max_mb is not None:
        add(f"size <= {args.max_mb:g} MB", size_mb <= args.max_mb, f"{size_mb:.1f} MB")

    failed = [r for r in results if not r["ok"] and r["severity"] == "fail"]
    warned = [r for r in results if not r["ok"] and r["severity"] == "warn"]
    verdict = "PASS" if not failed else "FAIL"
    report = {"file": path, "verdict": verdict, "failed": len(failed), "warnings": len(warned),
              "size_mb": round(size_mb, 2), "results": results, "not_checked": NOT_CHECKED}
    out = Path(args.out).expanduser() if args.out else Path(path + ".qc.json")
    if args.sheet > 0:
        sheet = contact_sheet(Path(args.video).expanduser(), args.sheet)
        report["contact_sheet"] = str(sheet)
        print(f"contact sheet: {sheet} (look at it: captions, face, black or frozen frames)")
    write_json(out, report)
    for r in results:
        mark = "ok  " if r["ok"] else ("FAIL" if r["severity"] == "fail" else "warn")
        print(f"[{mark}] {r['check']}: {r['detail']}")
    print(f"\n{verdict}: {len(failed)} failed, {len(warned)} warnings. Report: {out}")
    print("Not checked by a machine (a person must watch with sound):")
    for n in NOT_CHECKED:
        print(f"  - {n}")
    sys.exit(0 if verdict == "PASS" else 1)


if __name__ == "__main__":
    main_guard(main)
