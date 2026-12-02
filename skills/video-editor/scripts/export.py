#!/usr/bin/env python3
"""Export a finished edit to a delivery preset. One encode, explicit colour tags, faststart.

Presets:
  reel     1080x1920 (9:16), h264 High, CRF 18, yuv420p, BT.709 tags, CFR
  youtube  1920x1080 (16:9), same settings
  square   1080x1080 (1:1)
  phone    keeps the size of the input, two-pass h264 to stay under --max-mb (default 25 MB,
           our working default for sending over chat apps), AAC 128k

Framing when the input aspect differs from the preset (there is no default: the script
stops and asks for a choice, because a crop can cut off a face or burned-in captions):
  --fit cover    scale to fill and crop. Move the crop with --crop-x / --crop-y (0..1).
  --fit contain  scale to fit and pad with black.
The phone copy never asks for a higher bitrate than the input already has.

Frame rate: keeps the source rate unless --fps is given (YouTube asks for upload at the
recorded rate). Audio: copied when it is already AAC at 48 kHz (so measured loudness and
true peak do not move), else AAC 192k 48 kHz.

Examples:
  python3 scripts/export.py edit/cut_captioned_loud.mp4 --preset reel
  python3 scripts/export.py edit/cut.mp4 --preset youtube --fit contain   # 9:16 cut into 16:9 with bars
  python3 scripts/export.py edit/final_reel.mp4 --preset phone --max-mb 16
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import progress_flags, EditorError, guard_output, info, main_guard, media_summary, need, run  # noqa: E402

PRESETS = {"reel": (1080, 1920), "youtube": (1920, 1080), "square": (1080, 1080)}
COLOR = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def frame_filter(w: int, h: int, fit: str, cx: float, cy: float) -> str:
    if fit == "contain":
        return (f"scale={w}:{h}:force_original_aspect_ratio=decrease:flags=lanczos,"
                f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1")
    return (f"scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={w}:{h}:(iw-{w})*{cx:.3f}:(ih-{h})*{cy:.3f},setsar=1")


def rate_str(fps: float) -> str:
    table = {23.976: "24000/1001", 29.97: "30000/1001", 59.94: "60000/1001"}
    return table.get(round(fps, 3), f"{fps:.6f}".rstrip("0").rstrip("."))


def audio_args(m: dict, bitrate: str) -> list:
    if m.get("acodec") == "aac" and m.get("sample_rate") == 48000 and bitrate == "copy-if-aac":
        return ["-c:a", "copy"]
    return ["-c:a", "aac", "-b:a", "192k" if bitrate == "copy-if-aac" else bitrate, "-ar", "48000"]


def video_kbps(src: Path, m: dict) -> int:
    """Average video bitrate of the input in kbps (file size minus about 192 kbps of audio)."""
    dur = m.get("duration") or 0
    if dur <= 0:
        return 0
    total_k = src.stat().st_size * 8 / 1024 / dur
    return max(0, int(total_k - (192 if m.get("audio_tracks") else 0)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input")
    ap.add_argument("--preset", choices=["reel", "youtube", "square", "phone"], required=True)
    ap.add_argument("--fit", choices=["cover", "contain"], default="",
                    help="needed when the input aspect differs from the preset: cover crops, contain adds bars")
    ap.add_argument("--crop-x", type=float, default=0.5, help="cover crop position 0..1 (default 0.5 centre)")
    ap.add_argument("--crop-y", type=float, default=0.5)
    ap.add_argument("--fps", type=float, default=0, help="output frame rate (default: keep the source rate)")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--max-mb", type=float, default=25.0, help="phone preset size cap in MB (default 25)")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    need("ffmpeg")
    src = Path(args.input).expanduser()
    m = media_summary(str(src))
    if not m["has_video"]:
        raise EditorError("no video stream")
    fps = args.fps or m["avg_frame_rate"] or 30.0
    out = Path(args.out).expanduser() if args.out else src.with_name(f"{src.stem}_{args.preset}.mp4")
    guard_output(out, [src])
    head = ["ffmpeg", "-nostdin", "-y", "-v", "error", *progress_flags(), "-i", str(src), "-map", "0:v:0", "-map", "0:a:0?"]

    if args.preset == "phone":
        dur = m["duration"]
        if dur <= 0:
            raise EditorError("cannot read the duration")
        audio_k = 128
        kbps = int(args.max_mb * 8192 / dur - audio_k - 40)   # 40 kbps of container headroom
        kbps = min(kbps, 9000)
        src_k = video_kbps(src, m)
        if src_k and kbps > src_k:
            info(f"capping the phone copy at the input's own video bitrate ({src_k} kbps): more would only add size")
            kbps = src_k
        if kbps < 300:
            raise EditorError(f"{args.max_mb} MB is too small for {dur:.0f} s; raise --max-mb or shorten")
        vf = f"fps={rate_str(fps)},format=yuv420p"
        with tempfile.TemporaryDirectory() as td:
            log = os.path.join(td, "pass")
            common = ["-vf", vf, "-c:v", "libx264", "-preset", "slow", "-b:v", f"{kbps}k", "-pix_fmt", "yuv420p",
                      "-profile:v", "high"] + COLOR + ["-passlogfile", log]
            run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src), "-map", "0:v:0"] + common
                + ["-pass", "1", "-an", "-f", "mp4", os.devnull])
            run(head + common + ["-pass", "2", "-c:a", "aac", "-b:a", f"{audio_k}k", "-ar", "48000",
                                 "-movflags", "+faststart", str(out)], capture=False)
        size_mb = out.stat().st_size / (1024 * 1024)
        info(f"wrote {out}: {size_mb:.1f} MB at {kbps} kbps video (cap {args.max_mb} MB)")
        if size_mb > args.max_mb:
            raise EditorError("phone copy is over the cap; lower --max-mb a little and run again")
        return

    w, h = PRESETS[args.preset]
    src_aspect = m["width"] / m["height"] if m["height"] else 0
    if abs(src_aspect - w / h) > 0.01 * (w / h) and not args.fit:
        raise EditorError(
            f"the input is {m['width']}x{m['height']} and {args.preset} is {w}x{h}: a different shape. Ask the "
            "person, then choose --fit cover (crop to fill; set --crop-x/--crop-y from a still) or --fit contain "
            "(keep the whole frame with black bars). Re-make captions for the new frame (see 07-export.md).")
    vf = frame_filter(w, h, args.fit or "contain", args.crop_x, args.crop_y)
    vf += f",fps={rate_str(fps)},format=yuv420p"
    if (m["width"], m["height"]) != (w, h):
        info(f"reframing {m['width']}x{m['height']} -> {w}x{h} ({args.fit})")
    cmd = head + ["-vf", vf, "-fps_mode", "cfr", "-c:v", "libx264", "-crf", str(args.crf), "-preset", "slow",
                  "-profile:v", "high", "-pix_fmt", "yuv420p"] + COLOR + audio_args(m, "copy-if-aac") + \
        ["-movflags", "+faststart", str(out)]
    run(cmd, capture=False)
    got = media_summary(str(out))
    info(f"wrote {out}: {got['width']}x{got['height']}, {got['avg_frame_rate']:.3f} fps, {got['duration']:.3f} s, "
         f"{out.stat().st_size / (1024 * 1024):.1f} MB")


if __name__ == "__main__":
    main_guard(main)
