#!/usr/bin/env python3
"""Normalise loudness to a target (integrated LUFS and true peak) with two-pass loudnorm. Video is copied.

Pass 1 measures (loudnorm print_format=json). Pass 2 applies the measured values
with linear=true, so the voice keeps its dynamics. ffmpeg silently falls back to
dynamic mode when linear gain would break the true-peak ceiling or the target LRA
is below the source LRA (ffmpeg filter docs). This script reads which mode was used;
on a fall-back it redoes the job as plain gain plus a true-peak limiter instead,
which keeps the voice natural.

The result is measured again on the ENCODED file (AAC adds a little true peak),
and the script retries with more headroom if the peak is over the ceiling.

Targets (see reference/04-audio.md for sources):
  social (default)  -14 LUFS, -1 dBTP   common working target for voice-led social video
  podcast           -16 LUFS, -1 dBTP   Apple Podcasts
  speech-stream     -18 LUFS, -1 dBTP   AES TD1008 speech
  broadcast         -23 LUFS, -1 dBTP   EBU R128

Examples:
  python3 scripts/loudness.py edit/cut_captioned.mp4
  python3 scripts/loudness.py edit/cut.mp4 --target podcast --out edit/cut_loud.mp4
  python3 scripts/loudness.py edit/voice.wav --lufs -16 --tp -1.5
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (EditorError, guard_output, info, main_guard, measure_loudness, media_summary,  # noqa: E402
                     need, run, write_json)

TARGETS = {"social": (-14.0, -1.0), "podcast": (-16.0, -1.0), "speech-stream": (-18.0, -1.0), "broadcast": (-23.0, -1.0)}
TOLERANCE_LU = 0.5


def loudnorm_json(stderr: str) -> Dict:
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.S)
    if not m:
        raise EditorError("could not read loudnorm output")
    return json.loads(m[-1])


def encode(src: Path, out: Path, af: str, is_video: bool, bitrate: str) -> None:
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src)]
    if is_video:
        cmd += ["-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy"]
    else:
        cmd += ["-map", "0:a:0"]
    cmd += ["-af", af, "-ar", "48000"]
    if is_video or out.suffix.lower() in (".m4a", ".mp4", ".mov"):
        cmd += ["-c:a", "aac", "-b:a", bitrate]
    else:
        cmd += ["-c:a", "pcm_s24le"]
    if out.suffix.lower() in (".mp4", ".mov", ".m4a"):
        cmd += ["-movflags", "+faststart"]
    run(cmd + [str(out)])


def two_pass(src: Path, out: Path, lufs: float, tp: float, lra: float, is_video: bool, bitrate: str) -> Dict:
    base = f"loudnorm=I={lufs}:TP={tp}:LRA={lra}"
    p1 = run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(src), "-map", "0:a:0",
              "-af", base + ":print_format=json", "-f", "null", "-"], check=True)
    m = loudnorm_json(p1.stderr)
    target_lra = max(lra, float(m["input_lra"]) + 0.1)   # keeps linear mode possible
    af2 = (f"loudnorm=I={lufs}:TP={tp}:LRA={target_lra:.1f}:measured_I={m['input_i']}:measured_LRA={m['input_lra']}"
           f":measured_TP={m['input_tp']}:measured_thresh={m['input_thresh']}:offset={m['target_offset']}"
           f":linear=true:print_format=json")
    p2 = run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(src), "-map", "0:a:0", "-af", af2,
              "-ar", "48000", "-f", "null", "-"], check=True)
    m2 = loudnorm_json(p2.stderr)
    mode = m2.get("normalization_type", "unknown")
    if mode == "linear":
        encode(src, out, af2.replace(":print_format=json", ""), is_video, bitrate)
    return {"pass1": m, "mode": mode}


def gain_limiter(src: Path, out: Path, lufs: float, tp: float, is_video: bool, bitrate: str, start_gain: float) -> Dict:
    """Plain gain plus a limiter. Iterates until the integrated level is within 0.3 LU of the target
    and the true peak of the ENCODED file is under the ceiling (AAC can add a little peak)."""
    gain = start_gain
    headroom = 1.0   # start the limiter 1 dB under the ceiling
    for _ in range(6):
        ceiling = 10 ** ((tp - headroom) / 20)
        af = f"volume={gain:.2f}dB,alimiter=limit={ceiling:.4f}:attack=5:release=80:level=disabled"
        encode(src, out, af, is_video, bitrate)
        res = measure_loudness(str(out))
        miss = lufs - res["I"]
        if abs(miss) <= 0.3 and res["TP"] <= tp:
            break
        if res["TP"] > tp:
            headroom += 0.5
        gain += miss
    return {"mode": "gain+limiter", "gain_db": round(gain, 2), "limiter_headroom_db": headroom}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="video or audio file")
    ap.add_argument("--target", choices=sorted(TARGETS), default="social")
    ap.add_argument("--lufs", type=float, default=None, help="override integrated target (LUFS)")
    ap.add_argument("--tp", type=float, default=None, help="override true-peak ceiling (dBTP)")
    ap.add_argument("--lra", type=float, default=11.0, help="loudness range allowed (default 11 LU, our choice)")
    ap.add_argument("--bitrate", default="192k", help="AAC bitrate (default 192k)")
    ap.add_argument("--out", default="", help="output path (default <stem>_loud<ext>)")
    args = ap.parse_args()

    need("ffmpeg")
    src = Path(args.input).expanduser()
    lufs, tp = TARGETS[args.target]
    lufs = args.lufs if args.lufs is not None else lufs
    tp = args.tp if args.tp is not None else tp
    m = media_summary(str(src))
    if not m["audio_tracks"]:
        raise EditorError("no audio track to normalise")
    is_video = m["has_video"]
    out = Path(args.out).expanduser() if args.out else src.with_name(f"{src.stem}_loud{src.suffix}")
    guard_output(out, [src])

    before = measure_loudness(str(src))
    info(f"before: {before['I']:.1f} LUFS, LRA {before['LRA']:.1f} LU, true peak {before['TP']:.1f} dBTP")
    report = {"input": str(src), "output": str(out), "target_lufs": lufs, "target_tp": tp, "before": before}
    step = two_pass(src, out, lufs, tp, args.lra, is_video, args.bitrate)
    report["loudnorm_mode"] = step["mode"]
    if step["mode"] != "linear":
        info(f"loudnorm wanted '{step['mode']}' mode (it would squash the voice); using gain + limiter instead")
        report.update(gain_limiter(src, out, lufs, tp, is_video, args.bitrate, lufs - before["I"]))
    after = measure_loudness(str(out))
    if after["TP"] > tp:   # AAC overshoot after a linear pass: redo with gain + limiter
        info(f"true peak {after['TP']:.1f} dBTP after encoding is over {tp}; redoing with gain + limiter")
        report.update(gain_limiter(src, out, lufs, tp, is_video, args.bitrate, lufs - before["I"]))
        after = measure_loudness(str(out))
    report["after"] = after
    needed = (before["TP"] + (lufs - before["I"])) - tp
    report["peak_reduction_needed_db"] = round(max(0.0, needed), 1)
    if needed > 6.0:
        info(f"note: the limiter had to take about {needed:.1f} dB off the peaks. If the voice sounds squashed, "
             "listen to the loudest moments (laughs, plosives, emphasis); if they pump or flatten, try a lower target "
             "(for example --target podcast) or re-record the peaky line.")
    report["ok"] = abs(after["I"] - lufs) <= TOLERANCE_LU + 1.0 and after["TP"] <= tp + 0.05
    write_json(out.with_suffix(".loudness.json"), report)
    info(f"after:  {after['I']:.1f} LUFS, LRA {after['LRA']:.1f} LU, true peak {after['TP']:.1f} dBTP "
         f"(measured on the encoded file) -> {out}")
    lra_drop = before["LRA"] - after["LRA"]
    report["lra_drop_lu"] = round(lra_drop, 1)
    if lra_drop > 2.0:   # our working default
        info(f"listen: loudness range fell {before['LRA']:.1f} -> {after['LRA']:.1f} LU. Limiting flattened the "
             "voice's natural rise and fall; play it with sound and check it does not sound squashed.")
    if not report["ok"]:
        raise EditorError("loudness did not land on target; see the .loudness.json report")


if __name__ == "__main__":
    main_guard(main)
