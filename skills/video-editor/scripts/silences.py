#!/usr/bin/env python3
"""Find the pauses in a voice track from its own energy, not from transcript word times.

Method: 10 ms RMS envelope in dBFS. The speech level is the 90th percentile of the
envelope and the noise floor the 10th percentile. A frame is silent when it is
--below dB under the speech level (default 22, our working default for a
continuous talker; 30 found almost no pauses in our tests), but never lower than
the noise floor + 6 dB and never above -20 dBFS. Silent runs of at least --min
seconds are pauses. Very short sounds inside a pause (a click, under --bridge s)
are bridged.

Output pauses.json (times in the audio file's seconds):
  {"threshold_db", "speech_db", "noise_floor_db", "pauses": [{"start","end","dur"}], "speech": [...]}

Examples:
  python3 scripts/silences.py edit/clip_16k.wav
  python3 scripts/silences.py edit/clip_16k.wav --below 18 --min 0.15
  python3 scripts/silences.py edit/clip_16k.wav --envelope env.json   # also dump the envelope
"""
from __future__ import annotations

import argparse
import sys
import tempfile
import wave
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import EditorError, info, main_guard, need, run, write_json  # noqa: E402

HOP_S = 0.010


def read_wav_mono(path: Path):
    import numpy as np
    with wave.open(str(path), "rb") as w:
        ch, sw, sr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        raise EditorError("expected 16-bit PCM WAV (proxy.py writes one)")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def envelope_db(x, sr: int):
    import numpy as np
    hop = int(round(sr * HOP_S))
    n = len(x) // hop
    if n == 0:
        raise EditorError("audio is shorter than 10 ms")
    frames = x[: n * hop].reshape(n, hop)
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms)


def runs(mask) -> List[Tuple[int, int]]:
    out, start = [], None
    for i, m in enumerate(mask):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(mask)))
    return out


def find_pauses(env, below: float, min_len: float, bridge: float) -> Dict:
    import numpy as np
    speech = float(np.percentile(env, 90))
    floor = float(np.percentile(env, 10))
    thr = min(max(speech - below, floor + 6.0), -20.0)
    silent = env < thr
    # bridge short sounds (clicks) inside silence
    br = int(round(bridge / HOP_S))
    for a, b in runs(~silent):
        if b - a <= br and a > 0 and b < len(silent):
            silent[a:b] = True
    pauses = []
    for a, b in runs(silent):
        dur = (b - a) * HOP_S
        if dur >= min_len:
            pauses.append({"start": round(a * HOP_S, 3), "end": round(b * HOP_S, 3), "dur": round(dur, 3)})
    total = len(env) * HOP_S
    speech_runs = []
    t = 0.0
    for p in pauses:
        if p["start"] > t:
            speech_runs.append({"start": round(t, 3), "end": p["start"]})
        t = p["end"]
    if t < total:
        speech_runs.append({"start": round(t, 3), "end": round(total, 3)})
    return {"threshold_db": round(thr, 1), "speech_db": round(speech, 1), "noise_floor_db": round(floor, 1),
            "duration": round(total, 3), "pauses": pauses, "speech": speech_runs}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", help="audio or video; a 16 kHz mono WAV from proxy.py is fastest")
    ap.add_argument("--out", default="", help="output path (default: <stem>_pauses.json beside input)")
    ap.add_argument("--below", type=float, default=22.0, help="dB under the speech level that counts as silence (default 22)")
    ap.add_argument("--min", type=float, default=0.12, help="shortest pause to report, seconds (default 0.12)")
    ap.add_argument("--bridge", type=float, default=0.03, help="bridge sounds shorter than this inside a pause (default 0.03)")
    ap.add_argument("--envelope", default="", help="also write the 10 ms dB envelope to this JSON file")
    args = ap.parse_args()

    try:
        import numpy  # noqa: F401
    except ImportError:
        raise EditorError("numpy is required: python3 -m pip install numpy")
    src = Path(args.input).expanduser()
    if not src.exists():
        raise EditorError(f"file not found: {src}")
    with tempfile.TemporaryDirectory() as td:
        wav = src
        if src.suffix.lower() != ".wav":
            need("ffmpeg")
            wav = Path(td) / "a.wav"
            run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-i", str(src), "-map", "0:a:0", "-ac", "1",
                 "-ar", "16000", "-c:a", "pcm_s16le", str(wav)])
        x, sr = read_wav_mono(wav)
    env = envelope_db(x, sr)
    res = find_pauses(env, args.below, args.min, args.bridge)
    res.update({"source": str(src), "hop_s": HOP_S, "below_db": args.below, "min_pause_s": args.min})
    out = Path(args.out).expanduser() if args.out else src.with_name(f"{src.stem}_pauses.json")
    write_json(out, res)
    if args.envelope:
        write_json(Path(args.envelope), {"hop_s": HOP_S, "db": [round(float(v), 1) for v in env]})
    n = len(res["pauses"])
    total = sum(p["dur"] for p in res["pauses"])
    info(f"wrote {out}: {n} pauses, {total:.2f} s of {res['duration']:.2f} s; "
         f"speech {res['speech_db']} dB, floor {res['noise_floor_db']} dB, threshold {res['threshold_db']} dB")
    if n == 0:
        info("no pauses found: try a smaller --below (for example 16) or check the audio is the voice")


if __name__ == "__main__":
    main_guard(main)
