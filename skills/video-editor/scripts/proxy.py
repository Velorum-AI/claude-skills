#!/usr/bin/env python3
"""Make an editing proxy (small h264, constant frame rate, streams starting at 0) and a 16 kHz mono WAV.

Why: phone and camera footage is often 4K/8K HEVC, variable frame rate, or has
audio and video starting at slightly different times. Editing, transcribing and
cutting all get easier and frame-accurate on a clean CFR proxy. The original is
never touched. Final renders can come from the original later (see cut.py --source).

Outputs (default folder: edit/ next to the input):
  <stem>_proxy.mp4   h264 CRF 20, long side 1920 px (keeps aspect), CFR, AAC 48 kHz
  <stem>_16k.wav     16 kHz mono PCM, for whisper and the silence finder

Examples:
  python3 scripts/proxy.py clip.mov
  python3 scripts/proxy.py clip.mp4 --fps 30 --long-side 1280 --out edit/
  python3 scripts/proxy.py long_8k.mp4 --start 0 --duration 120   # a 2-minute test slice
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import progress_flags, EditorError, default_edit_dir, guard_output, info, main_guard, media_summary, need, run  # noqa: E402

STANDARD_RATES = [23.976, 24.0, 25.0, 29.97, 30.0, 48.0, 50.0, 59.94, 60.0]


def pick_fps(summary: dict, wanted: float) -> float:
    if wanted > 0:
        return wanted
    r = summary.get("avg_frame_rate") or summary.get("r_frame_rate") or 30.0
    return min(STANDARD_RATES, key=lambda x: abs(x - r))


def fps_arg(fps: float) -> str:
    table = {23.976: "24000/1001", 29.97: "30000/1001", 59.94: "60000/1001"}
    return table.get(round(fps, 3), f"{fps:g}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="source video (any format ffmpeg reads)")
    ap.add_argument("--out", default="", help="output folder (default: edit/ next to the input)")
    ap.add_argument("--long-side", type=int, default=1920, help="long side in px (default 1920)")
    ap.add_argument("--fps", type=float, default=0, help="force this frame rate (default: nearest standard rate to the source)")
    ap.add_argument("--crf", type=int, default=20, help="x264 CRF (default 20)")
    ap.add_argument("--start", type=float, default=None, help="start time in seconds (optional slice)")
    ap.add_argument("--duration", type=float, default=None, help="duration in seconds (optional slice)")
    ap.add_argument("--audio-only", action="store_true", help="only write the 16 kHz WAV")
    args = ap.parse_args()

    need("ffmpeg")
    src = Path(args.input).expanduser()
    s = media_summary(str(src))
    if not s["audio_tracks"]:
        raise EditorError("the input has no audio track; transcription and cutting need the voice")
    outdir = Path(args.out).expanduser() if args.out else default_edit_dir(src)
    outdir.mkdir(parents=True, exist_ok=True)
    proxy = outdir / f"{src.stem}_proxy.mp4"
    wav = outdir / f"{src.stem}_16k.wav"
    guard_output(proxy, [src])
    guard_output(wav, [src])

    head = ["ffmpeg", "-nostdin", "-y", "-v", "error", *progress_flags()]
    if args.start is not None:
        head += ["-ss", f"{args.start:.3f}"]
    if args.duration is not None:
        head += ["-t", f"{args.duration:.3f}"]
    head += ["-i", str(src)]

    if args.audio_only or not s["has_video"]:
        run(head + ["-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav)], capture=False)
        info(f"wrote {wav}")
        return

    fps = pick_fps(s, args.fps)
    vfr = abs((s.get("r_frame_rate") or 0) - (s.get("avg_frame_rate") or 0)) > 0.01
    if vfr:
        info(f"note: source looks variable frame rate (r={s['r_frame_rate']:.3f}, avg={s['avg_frame_rate']:.3f}); "
             f"the proxy is forced to constant {fps:g} fps")
    if s["width"] * s["height"] > 3840 * 2160:
        info("note: source is larger than 4K; this decode is slow. Test on a slice first with --start/--duration.")
    ls = args.long_side
    vf = (f"scale='if(gte(iw,ih),{ls},-2)':'if(gte(iw,ih),-2,{ls})':flags=bicubic,"
          f"fps={fps_arg(fps)},format=yuv420p")
    cmd = head + [
        "-map", "0:v:0", "-map", "0:a:0",
        "-vf", vf, "-fps_mode", "cfr",
        "-c:v", "libx264", "-crf", str(args.crf), "-preset", "veryfast", "-g", str(int(round(fps))),
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-avoid_negative_ts", "make_zero", "-movflags", "+faststart", str(proxy),
        "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(wav),
    ]
    run(cmd, capture=False)
    p = media_summary(str(proxy))
    info(f"wrote {proxy} ({p['width']}x{p['height']}, {p['avg_frame_rate']:.3f} fps, {p['duration']:.2f} s)")
    info(f"wrote {wav}")
    gap = p.get("a_start", 0) - p.get("v_start", 0)
    if abs(gap) > 0.05:   # about 21 ms is normal: AAC encoder priming, players hide it
        info(f"warning: proxy audio and video start {gap:+.3f} s apart; check lip sync on a still strip")


if __name__ == "__main__":
    main_guard(main)
