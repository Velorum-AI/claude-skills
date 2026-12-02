#!/usr/bin/env python3
"""Words -> timed captions (.ass and .srt) and, if a video is given, burned-in captions.

Two styles:
  word    one word at a time, centred, upper case by default (short vertical reels)
          (the .srt for upload is always phrases with sentence capitals, whatever the burned style)
  phrase  one or two lines of mixed case, reading-speed checked (talking heads, anything long)

Burn-in, picked automatically (--burn auto):
  libass  if this ffmpeg has the `subtitles` filter: renders the .ass file.
  png     otherwise (Homebrew ffmpeg often lacks libass and drawtext): every caption is
          drawn with Pillow to a transparent PNG, the PNGs are sequenced with ffmpeg's
          concat demuxer and laid over the video in one overlay pass. Same look either way.

Placement follows safe zones: for vertical, one rectangle for Reels, TikTok and Shorts,
x 120 to 780 and y 288 to 1,248 px at 1080x1920 (a secondary guide's composite);
--platform organic is a looser working default; 16:9 uses the EBU R 95 broadcast
graphics-safe area. By default the caption sits on the safe bottom edge. On a vertical
frame the script also checks the block against each app's own UI zone (Reels, TikTok,
Shorts) and warns which ones it enters, so a --y or --platform organic version says
where it will sit under the app's buttons or caption.
Characters per line: 42 on 16:9 and 25 on 9:16, for burned phrases and the upload .srt
alike. See reference/05-captions.md for the numbers and their sources.

Timing rules (our working defaults, from a studio that cut many reels this way):
  a caption shows 0.03 s before its word, a lone word holds at most 0.55 s,
  every caption lasts at least 3 frames (short words merge into the next),
  all times snap to the video's frames.

Examples:
  python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 --style word
  python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 --style phrase --platform youtube
  python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 --box --font ~/Fonts/Inter-Bold.ttf
  python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 --preview 2.5,9   # stills first
  python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 --preview 2.5,9 --platform organic --label organic
  python3 scripts/captions.py edit/cut_words.json --size 1080x1920 --burn none   # files only
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (progress_flags, EditorError, guard_output, has_filter, info, load_words, main_guard,  # noqa: E402
                     media_summary, need, norm_word, run, srt_time, write_json)

LEAD_S = 0.03
MAX_HOLD_S = 0.55
TAIL_S = 0.12
MIN_FRAMES = 3
SMALL_WORDS = {"a", "an", "to", "of", "the", "in", "on", "at", "is", "i", "and", "or", "it", "so", "for", "my"}

# Safe zones as fractions of the frame: (top, bottom, left, right).
# "vertical" is one rectangle for Reels, TikTok and Shorts: x 120 to 780 px, y 288 to 1,248 px
# at 1080x1920 (Clear Cortex composite, a secondary ad-placement guide; see 05-captions.md).
# "organic" is a looser studio working default for organic posts: x 60 to 930, y 140 to 1,590.
SAFE = {
    "vertical": (288 / 1920, 672 / 1920, 120 / 1080, 300 / 1080),
    "reels": (269 / 1920, 672 / 1920, 65 / 1080, 65 / 1080),
    "tiktok": (240 / 1920, 660 / 1920, 120 / 1080, 300 / 1080),
    "shorts": (288 / 1920, 672 / 1920, 48 / 1080, 192 / 1080),
    "organic": (140 / 1920, 330 / 1920, 60 / 1080, 150 / 1080),
    "landscape": (0.05, 0.05, 0.05, 0.05),   # EBU R 95 broadcast graphics-safe area
    "square": (0.06, 0.12, 0.06, 0.06),       # our working default
}
BOTTOM_MARGIN = 0.015   # gap between the caption block and the safe bottom edge, fraction of height
LINE_H = 1.12           # line height as a multiple of the font size
FONT_HINTS = ["InterTight-ExtraBold", "InterTight-Bold", "Inter-Bold", "Inter-SemiBold", "Geist-Bold",
              "Geist-SemiBold", "Arial Bold", "HelveticaNeue", "Helvetica", "DejaVuSans-Bold",
              "LiberationSans-Bold", "arialbd", "segoeuib", "Roboto-Bold"]
FONT_DIRS = ["~/Library/Fonts", "/Library/Fonts", "/System/Library/Fonts/Supplemental", "/System/Library/Fonts",
             "/usr/share/fonts", "/usr/local/share/fonts", "~/.local/share/fonts", "~/.fonts", "C:/Windows/Fonts"]


# ---------------------------------------------------------------- fonts and colours
def find_font(explicit: str) -> str:
    if explicit:
        p = Path(explicit).expanduser()
        if not p.exists():
            raise EditorError(f"font not found: {p}")
        return str(p)
    files: List[Path] = []
    for d in FONT_DIRS:
        dp = Path(d).expanduser()
        if dp.is_dir():
            files += [p for p in dp.rglob("*") if p.suffix.lower() in (".ttf", ".otf", ".ttc")]
    for hint in FONT_HINTS:
        for f in files:
            if hint.lower().replace(" ", "") in f.name.lower().replace(" ", ""):
                return str(f)
    raise EditorError("no bold sans font found. Install one (for example Inter) or pass --font path/to/font.ttf")


def hex_rgb(h: str) -> Tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) != 6:
        raise EditorError(f"colour must be #RRGGBB, got {h}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def ass_colour(rgb: Tuple[int, int, int], alpha: int = 0) -> str:
    r, g, b = rgb
    return f"&H{alpha:02X}{b:02X}{g:02X}{r:02X}"


# ---------------------------------------------------------------- layout
def frame_kind(w: int, h: int, platform: str) -> str:
    if platform in SAFE:
        return platform
    if platform in ("reel", "auto") and h > w * 1.3:
        return "vertical"
    if abs(w - h) < 0.1 * w:
        return "square"
    return "landscape" if platform in ("auto", "youtube") else "vertical"


def layout(w: int, h: int, kind: str, y_frac: Optional[float], size: int, lines: int) -> Dict:
    """Safe box and default caption centre. By default the caption block sits on the safe
    bottom edge (minus a small margin), so it is inside the safe zone and as low as it can
    be, which keeps it off a talking-head face. --y overrides the centre."""
    top, bottom, left, right = SAFE[kind]
    x0, x1 = left * w, w - right * w
    y_top, y_bot = top * h, h - bottom * h
    block = size * LINE_H * lines
    cy = y_frac * h if y_frac is not None else y_bot - BOTTOM_MARGIN * h - block / 2
    return {"cx": (x0 + x1) / 2, "cy": cy, "max_w": (x1 - x0), "safe": [x0, y_top, x1, y_bot]}


def check_inside(lay: Dict, size: int, lines: int, h: int) -> Optional[str]:
    block = size * LINE_H * lines
    top, bot = lay["cy"] - block / 2, lay["cy"] + block / 2
    x0, y0, x1, y1 = lay["safe"]
    if top < y0 or bot > y1:
        return (f"caption block spans y {top / h:.3f} to {bot / h:.3f} of the height, outside the safe zone "
                f"({y0 / h:.3f} to {y1 / h:.3f}); move it with --y or pick another --platform")
    return None


APP_ZONES = (("reels", "Reels"), ("tiktok", "TikTok"), ("shorts", "Shorts"))


def app_zone_warnings(lay: Dict, size: int, lines: int, w: int, h: int, kind: str,
                      widest: float) -> List[str]:
    """On a vertical frame, name every app whose own UI zone the caption block enters.
    widest is the widest rendered line in px (the block is centred on lay['cx'])."""
    if kind in ("landscape", "square"):
        return []
    block = size * LINE_H * lines
    top, bot = lay["cy"] - block / 2, lay["cy"] + block / 2
    x0, x1 = lay["cx"] - widest / 2, lay["cx"] + widest / 2
    found = []
    for app, name in APP_ZONES:
        t, b, l, r = SAFE[app]
        ay0, ay1, ax0, ax1 = t * h, h - b * h, l * w, w - r * w
        parts = []
        if bot > ay1:
            parts.append(f"bottom edge at {bot:.0f} px, below its UI line at {ay1:.0f} px")
        if top < ay0:
            parts.append(f"top edge at {top:.0f} px, above its UI line at {ay0:.0f} px")
        if x0 < ax0 - 1 or x1 > ax1 + 1:
            parts.append(f"widest line spans x {x0:.0f} to {x1:.0f} px, outside its {ax0:.0f} to {ax1:.0f}")
        if parts:
            found.append(f"{name}: " + "; ".join(parts))
    return found


def sentence_case(events: List[Dict]) -> List[Dict]:
    """New events with the first letter of each sentence in upper case (upload .srt)."""
    out, start = [], True
    for e in events:
        lines = []
        for line in e.get("lines", [e["text"]]):
            toks = []
            for tok in line.split(" "):
                if start and tok[:1].isalpha():
                    tok = tok[0].upper() + tok[1:]
                    start = False
                elif start and tok:
                    start = not any(c.isalnum() for c in tok)
                if tok.endswith((".", "?", "!")):
                    start = True
                toks.append(tok)
            lines.append(" ".join(toks))
        out.append({**e, "lines": lines, "text": " ".join(lines)})
    return out


# ---------------------------------------------------------------- timing
def snap(t: float, fps: float) -> float:
    return round(t * fps) / fps


def word_events(words: List[Dict], fps: float, upper: bool, duration: float = 0.0) -> List[Dict]:
    min_d = MIN_FRAMES / fps
    merged: List[Dict] = []
    pending: Optional[Dict] = None
    for w in words:
        cur = dict(w)
        if pending:
            cur = {"text": pending["text"] + " " + cur["text"], "start": pending["start"], "end": cur["end"]}
            pending = None
        merged.append(cur)
    events = []
    for i, w in enumerate(merged):
        start = w["start"] - LEAD_S
        nxt = merged[i + 1]["start"] - LEAD_S if i + 1 < len(merged) else None
        if nxt is not None and nxt - start <= MAX_HOLD_S + 0.2:
            end = nxt
        else:
            end = min(max(w["end"] + TAIL_S, start + 0.25), start + MAX_HOLD_S)
            if nxt is not None:
                end = min(end, nxt)
        events.append({"start": start, "end": end, "text": w["text"]})
    # merge tiny words into the next, then enforce the minimum on-screen time
    out: List[Dict] = []
    i = 0
    while i < len(events):
        e = dict(events[i])
        while (e["end"] - e["start"] < min_d or norm_word(e["text"]) in SMALL_WORDS and e["end"] - e["start"] < 2 * min_d) \
                and i + 1 < len(events) and events[i + 1]["start"] - e["end"] < 0.05:
            i += 1
            e = {"start": e["start"], "end": events[i]["end"], "text": e["text"] + " " + events[i]["text"]}
        out.append(e)
        i += 1
    final = []
    for e in out:
        s, t = snap(max(0.0, e["start"]), fps), snap(e["end"], fps)
        if final and s < final[-1]["end"]:
            s = final[-1]["end"]
        if t - s < min_d - 1e-6:
            t = s + min_d
        text = strip_caption(e["text"])
        if not text:
            continue
        if duration > 0:
            t = min(t, snap(duration, fps))
            if s >= t:
                continue
        final.append({"start": s, "end": t, "text": text.upper() if upper else text})
    return final


def strip_caption(text: str) -> str:
    """Drop sentence punctuation for word-by-word captions; keep $ % ' and digits."""
    return " ".join(t.strip(".,!?;:\"()[]") for t in text.split()).strip()


def char_wrap(texts: List[str], max_chars: int) -> List[str]:
    """Greedy wrap of words into lines of at most max_chars characters (a longer word gets its own line)."""
    lines: List[str] = []
    cur = ""
    for t in texts:
        trial = (cur + " " + t).strip()
        if len(trial) <= max_chars or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = t
    if cur:
        lines.append(cur)
    return lines


def balance(texts: List[str], max_chars: int, n_lines: int) -> List[str]:
    """Split into n_lines lines as even as possible, each within max_chars when it can be."""
    if n_lines <= 1 or len(texts) < 2:
        return [" ".join(texts)]
    best, best_score = None, None
    for k in range(1, len(texts)):
        a, b = " ".join(texts[:k]), " ".join(texts[k:])
        over = max(0, len(a) - max_chars) + max(0, len(b) - max_chars)
        score = (over, abs(len(a) - len(b)))
        if best_score is None or score < best_score:
            best, best_score = [a, b], score
    return best


def phrase_events(words: List[Dict], fps: float, max_chars: int, max_lines: int, upper: bool,
                  duration: float) -> List[Dict]:
    """Phrases of at most max_lines lines of max_chars characters, broken at punctuation and pauses."""
    chunks: List[List[Dict]] = []
    cur: List[Dict] = []
    for w in words:
        if cur:
            fits = len(char_wrap([x["text"] for x in cur + [w]], max_chars)) <= max_lines
            gap = w["start"] - cur[-1]["end"]
            prev = cur[-1]["text"]
            soft = prev.endswith((",", ";", ":")) and len(" ".join(x["text"] for x in cur)) > 0.6 * max_chars
            if not fits or gap > 0.35 or prev.endswith((".", "?", "!")) or soft:
                chunks.append(cur)
                cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    end_limit = snap(duration, fps) if duration > 0 else None
    events = []
    for k, c in enumerate(chunks):
        start = snap(max(0.0, c[0]["start"] - LEAD_S), fps)
        end = c[-1]["end"] + 0.15
        if k + 1 < len(chunks):
            end = min(end, chunks[k + 1][0]["start"] - LEAD_S)
        texts = [x["text"].upper() if upper else x["text"] for x in c]
        lines = char_wrap(texts, max_chars)
        if len(lines) > 1:
            lines = balance(texts, max_chars, len(lines))
        events.append({"start": start, "end": snap(end, fps), "text": " ".join(texts), "lines": lines})
    # reading speed: extend into a following gap when over 20 characters per second (Netflix limit),
    # never into the next phrase and never past the end of the video
    for k, e in enumerate(events):
        need_s = len(e["text"]) / 20.0
        limit = events[k + 1]["start"] if k + 1 < len(events) else (end_limit if end_limit else e["start"] + need_s)
        if e["end"] - e["start"] < need_s:
            e["end"] = snap(min(e["start"] + need_s, limit), fps)
        if end_limit is not None:
            e["end"] = min(e["end"], end_limit)
        e["end"] = max(e["end"], e["start"] + MIN_FRAMES / fps)
        e["cps"] = round(len(e["text"]) / max(0.001, e["end"] - e["start"]), 1)
    return [e for e in events if end_limit is None or e["start"] < end_limit]


# ---------------------------------------------------------------- outputs
def write_srt(path: Path, events: List[Dict]) -> None:
    rows = []
    for i, e in enumerate(events, 1):
        rows += [str(i), f"{srt_time(e['start'])} --> {srt_time(e['end'])}", "\n".join(e.get("lines", [e["text"]])), ""]
    path.write_text("\n".join(rows), encoding="utf-8")


def ass_time(t: float) -> str:
    cs = int(round(t * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def write_ass(path: Path, events: List[Dict], w: int, h: int, lay: Dict, family: str, size: int,
              opts: argparse.Namespace) -> None:
    fg = ass_colour(hex_rgb(opts.color))
    oc = ass_colour((0, 0, 0))
    back = ass_colour((0, 0, 0), 0x60)
    border_style = 3 if opts.box else 1
    outline = max(2, size // 12) if opts.box else opts.outline
    head = (
        "[Script Info]\nScriptType: v4.00+\nWrapStyle: 2\nScaledBorderAndShadow: yes\n"
        f"PlayResX: {w}\nPlayResY: {h}\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, "
        "MarginR, MarginV, Encoding\n"
        f"Style: Cap,{family},{size},{fg},{fg},{oc if not opts.box else back},{back},0,0,0,0,100,100,0,0,"
        f"{border_style},{outline},0,5,0,0,0,1\n\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    rows = []
    for e in events:
        text = "\\N".join(e.get("lines", [e["text"]])).replace("{", "(").replace("}", ")")
        fs = f"\\fs{e['fit_size']}" if e.get("fit_size") and e["fit_size"] != size else ""
        rows.append(f"Dialogue: 0,{ass_time(e['start'])},{ass_time(e['end'])},Cap,,0,0,0,,"
                    f"{{\\pos({lay['cx']:.0f},{lay['cy']:.0f}){fs}}}{text}")
    path.write_text(head + "\n".join(rows) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- drawing (Pillow fallback)
def fit_font(font_path: str, text_lines: List[str], size: int, max_w: float):
    from PIL import ImageFont
    s = size
    while s > 12:
        font = ImageFont.truetype(font_path, s)
        if max(font.getlength(t) for t in text_lines) <= max_w:
            return font, s
        s -= 2
    return ImageFont.truetype(font_path, s), s


def draw_caption(e: Dict, w: int, h: int, lay: Dict, font_path: str, size: int, opts) -> "object":
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    lines = e["lines"]
    font, used = fit_font(font_path, lines, e.get("fit_size") or size, lay["max_w"] - (0.1 * size if opts.box else 0))
    asc, desc = font.getmetrics()
    line_h = int((asc + desc) * 1.08)
    block_h = line_h * len(lines)
    y = lay["cy"] - block_h / 2
    fg = hex_rgb(opts.color) + (255,)
    emph = {norm_word(x) for x in opts.emphasis.split(",") if x.strip()} if opts.emphasis else set()
    if opts.box:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))   # draw the pill on its own layer, then composite
        d = ImageDraw.Draw(layer)
        pad_x, pad_y = int(0.35 * used), int(0.18 * used)
        widest = max(font.getlength(t) for t in lines)
        d.rounded_rectangle([lay["cx"] - widest / 2 - pad_x, y - pad_y, lay["cx"] + widest / 2 + pad_x,
                             y + block_h + pad_y], radius=int(0.3 * used), fill=(0, 0, 0, int(255 * opts.box_opacity)))
        img = Image.alpha_composite(img, layer)
    d = ImageDraw.Draw(img)
    stroke = 0 if opts.box else opts.outline
    for k, line in enumerate(lines):
        lw = font.getlength(line)
        x = lay["cx"] - lw / 2
        ly = y + k * line_h
        for tok in line.split(" "):
            col = hex_rgb(opts.accent) + (255,) if norm_word(tok) in emph else fg
            d.text((x, ly), tok, font=font, fill=col, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            x += font.getlength(tok + " ")
    return img


def burn_png(video: Path, out: Path, events: List[Dict], w: int, h: int, fps: float, duration: float,
             lay: Dict, font_path: str, size: int, opts) -> None:
    try:
        from PIL import Image
    except ImportError:
        raise EditorError("Pillow is needed for the PNG caption fallback: python3 -m pip install pillow")
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        Image.new("RGBA", (w, h), (0, 0, 0, 0)).save(tmp / "blank.png")
        rate = f"{fps:.6f}".rstrip("0").rstrip(".")
        entries: List[Tuple[str, float]] = []
        t = 0.0
        for i, e in enumerate(events):
            if e["start"] > t + 1e-6:
                entries.append(("blank.png", e["start"] - t))
            name = f"c{i:05d}.png"
            draw_caption(e, w, h, lay, font_path, size, opts).save(tmp / name, optimize=False, compress_level=1)
            entries.append((name, e["end"] - e["start"]))
            t = e["end"]
        entries.append(("blank.png", max(1.0 / fps, duration - t + 1.0)))
        lst = ["ffconcat version 1.0"]
        for name, dur in entries:
            lst += [f"file '{name}'", f"option framerate {rate}", f"duration {dur:.6f}"]
        lst += ["file 'blank.png'", f"option framerate {rate}"]
        (tmp / "list.txt").write_text("\n".join(lst) + "\n", encoding="utf-8")
        graph = (f"[1:v]fps={rate},format=rgba[cap];"
                 f"[0:v][cap]overlay=0:0:eof_action=pass:repeatlast=0:format=auto,format=yuv420p[v]")
        cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", *progress_flags(), "-i", str(video),
               "-f", "concat", "-safe", "0", "-i", str(tmp / "list.txt"),
               "-filter_complex", graph, "-map", "[v]", "-map", "0:a?", "-fps_mode", "cfr", "-r", rate,
               "-c:v", "libx264", "-crf", str(opts.crf), "-preset", opts.preset, "-pix_fmt", "yuv420p",
               "-c:a", "copy", "-movflags", "+faststart", str(out)]
        run(cmd, capture=False)


def burn_libass(video: Path, out: Path, ass: Path, font_path: str, fps: float, opts) -> None:
    work = ass.parent
    fonts = work / "fonts"
    fonts.mkdir(exist_ok=True)
    shutil.copy2(font_path, fonts / Path(font_path).name)
    rate = f"{fps:.6f}".rstrip("0").rstrip(".")
    # run inside the folder so the filter needs no path escaping
    cmd = ["ffmpeg", "-nostdin", "-y", "-v", "error", *progress_flags(), "-i", str(video.resolve()),
           "-vf", f"subtitles=filename={ass.name}:fontsdir=fonts,format=yuv420p",
           "-map", "0:v", "-map", "0:a?", "-fps_mode", "cfr", "-r", rate,
           "-c:v", "libx264", "-crf", str(opts.crf), "-preset", opts.preset, "-c:a", "copy",
           "-movflags", "+faststart", str(out.resolve())]
    import subprocess
    proc = subprocess.run(cmd, cwd=str(work), stdin=subprocess.DEVNULL)
    if proc.returncode != 0:
        raise EditorError("libass burn failed; retry with --burn png")


def write_previews(video: Path, events: List[Dict], w: int, h: int, lay: Dict, font_path: str, size: int,
                   opts, prefix: Path) -> None:
    from PIL import Image, ImageDraw
    for t in [float(x) for x in opts.preview.split(",") if x.strip()]:
        with tempfile.TemporaryDirectory() as td:
            frame = Path(td) / "f.png"
            run(["ffmpeg", "-nostdin", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(video),
                 "-frames:v", "1", str(frame)])
            base = Image.open(frame).convert("RGBA")
        ev = next((e for e in events if e["start"] <= t < e["end"]), None)
        if ev is None:
            ev = min(events, key=lambda e: abs(e["start"] - t))
        img = Image.alpha_composite(base, draw_caption(ev, w, h, lay, font_path, size, opts))
        d = ImageDraw.Draw(img)
        x0, y0, x1, y1 = lay["safe"]
        d.rectangle([x0, y0, x1, y1], outline=(255, 0, 80, 255), width=3)
        out = prefix.with_name(f"{prefix.name}_{t:.2f}s.png")
        img.convert("RGB").save(out)
        info(f"wrote {out} (caption '{ev['text']}'; red box = safe zone)")


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("words", help="words in the CUT timeline (cut_words.json from cut.py)")
    ap.add_argument("--video", default="", help="video to burn captions into")
    ap.add_argument("--size", default="", help="WxH when no video is given, for example 1080x1920")
    ap.add_argument("--style", choices=["word", "phrase"], default="", help="default: word for vertical, phrase otherwise")
    ap.add_argument("--platform", choices=["auto", "reel", "vertical", "reels", "tiktok", "shorts", "organic",
                                           "youtube", "landscape", "square"], default="auto")
    ap.add_argument("--font", default="", help="TTF/OTF file (default: first bold sans found)")
    ap.add_argument("--font-size", type=int, default=0, help="px (default: word 5.6%% of height, phrase 3.7%% (16:9) or 3.3%%)")
    ap.add_argument("--y", type=float, default=None, help="caption centre as a fraction of height (default: the block sits on the safe bottom edge; "
                    "vertical about 0.61)")
    ap.add_argument("--color", default="#FFFFFF", help="text colour (default white)")
    ap.add_argument("--accent", default="#FFD60A", help="colour for --emphasis words")
    ap.add_argument("--emphasis", default="", help="comma list of words to colour with --accent (one per line at most)")
    ap.add_argument("--outline", type=int, default=0, help="outline px (default: about 6%% of font size)")
    ap.add_argument("--box", action="store_true", help="dark rounded pill behind the text (use over light clothing)")
    ap.add_argument("--box-opacity", type=float, default=0.62)
    ap.add_argument("--case", choices=["auto", "upper", "as-is"], default="auto",
                    help="auto: upper for word style, as spoken for phrase style")
    ap.add_argument("--max-chars", type=int, default=0, help="phrase style characters per line (default 42 for 16:9, 25 for 9:16)")
    ap.add_argument("--max-lines", type=int, default=2)
    ap.add_argument("--preview", default="", help="comma list of seconds: write still PNGs with captions and "
                    "safe-zone guides at those times, then stop (check placement before burning)")
    ap.add_argument("--label", default="", help="version name added to every output name (previews, .ass, .srt, "
                    ".json, video), so versions never overwrite each other, for example --label organic")
    ap.add_argument("--burn", choices=["auto", "libass", "png", "none"], default="auto")
    ap.add_argument("--out", default="", help="output video (default <video stem>_captioned[_label].mp4); "
                    "with --preview, the stills are named after it")
    ap.add_argument("--crf", type=int, default=18)
    ap.add_argument("--preset", default="veryfast")
    args = ap.parse_args()

    words = load_words(args.words)
    if args.video:
        need("ffmpeg")
        m = media_summary(args.video)
        w, h, fps, dur = m["width"], m["height"], m["avg_frame_rate"] or 30.0, m["duration"]
        if m.get("rotation") in (90, -90, 270, -270):
            w, h = h, w
    elif args.size:
        w, h = (int(x) for x in args.size.lower().split("x"))
        fps, dur = 30.0, words[-1]["end"] + 1
    else:
        raise EditorError("give --video to burn, or --size WxH to only write caption files")
    if words[-1]["start"] > dur + 0.5:
        raise EditorError("words run past the end of the video: are these words in the CUT timeline (cut_words.json)?")

    kind = frame_kind(w, h, args.platform)
    style = args.style or ("word" if kind not in ("landscape",) else "phrase")
    upper = args.case == "upper" or (args.case == "auto" and style == "word")
    size = args.font_size or int(round(h * (0.056 if style == "word" else (0.037 if kind == "landscape" else 0.033))))
    if not args.outline and not args.box:
        args.outline = max(2, int(round(size * 0.06)))
    font_path = find_font(args.font)
    max_chars = args.max_chars or (42 if kind == "landscape" else 25)
    lines_n = 1 if style == "word" else args.max_lines
    lay = layout(w, h, kind, args.y, size, lines_n)
    problem = check_inside(lay, size, lines_n, h)
    if problem:
        info("warning: " + problem)

    if style == "word":
        events = word_events(words, fps, upper, dur)
        for e in events:
            e["lines"] = [e["text"]]
    else:
        events = phrase_events(words, fps, max_chars, args.max_lines, upper, dur)
    if not events:
        raise EditorError("no caption events were made from these words")
    try:  # font size that fits the safe width, per caption (the PNG path shrinks the same way)
        for e in events:
            e["fit_size"] = fit_font(font_path, e["lines"], size, lay["max_w"] - (0.1 * size if args.box else 0))[1]
        small = [e for e in events if e["fit_size"] < 0.75 * size]
        if small:
            info(f"note: {len(small)} caption(s) shrink below 75% of {size}px to fit the safe width; "
                 f"consider --max-chars {max(8, max_chars - 6)} or a smaller --font-size")
        from PIL import ImageFont
        widest = max(ImageFont.truetype(font_path, e["fit_size"]).getlength(t) for e in events for t in e["lines"])
    except ImportError:
        widest = lay["max_w"]
    app_warn = app_zone_warnings(lay, size, lines_n, w, h, kind, widest)
    for line in app_warn:
        info(f"warning: the caption block enters an app's UI zone. {line}")
    if app_warn and kind == "organic":
        info("  (expected with --platform organic: it trades the strict app zone for room below the face; "
             "say so when you show this version)")

    # Upload file: phrases with sentence capitals, whatever the burned style (accessibility).
    # Same characters per line as burned phrases: 42 on 16:9, 25 on 9:16.
    upload_chars = 42 if kind == "landscape" else 25
    upload = sentence_case(phrase_events(words, fps, upload_chars, 2, False, dur))

    tag = f"_{args.label}" if args.label else ""
    if args.label and not all(c.isalnum() or c in "-_" for c in args.label):
        raise EditorError("--label may use letters, digits, - and _ only")
    base = Path(args.video).expanduser() if args.video else Path(args.words).expanduser()
    stem = base.with_name(base.stem + "_captions" + tag)
    ass, srt, js = stem.with_suffix(".ass"), stem.with_suffix(".srt"), stem.with_suffix(".json")
    family = "Sans"
    try:
        from PIL import ImageFont
        family = ImageFont.truetype(font_path, 20).getname()[0]
    except Exception:
        pass
    write_ass(ass, events, w, h, lay, family, size, args)
    write_srt(srt, upload)
    over = [e for e in events if e.get("cps", 0) > 20]
    write_json(js, {"style": style, "platform": kind, "frame": [w, h], "fps": fps, "font": font_path,
                    "font_size": size, "layout": lay, "safe_zone_warning": problem,
                    "app_zone_warnings": app_warn, "label": args.label or None, "events": events,
                    "reading_speed_over_20cps": len(over)})
    info(f"wrote {ass.name} (burn-in, {len(events)} captions, style {style}), {srt.name} "
         f"(upload: {len(upload)} phrases, sentence capitals), {js.name}; safe zone {kind}, "
         f"font {Path(font_path).name} {size}px, centre y {lay['cy'] / h:.3f}")
    if over:
        info(f"note: {len(over)} phrase(s) read faster than 20 characters per second; consider shorter lines")

    if args.preview and args.video:
        video = Path(args.video).expanduser()
        prefix = (Path(args.out).expanduser().with_suffix("") if args.out
                  else video.with_name(f"{video.stem}_preview{tag}"))
        write_previews(video, events, w, h, lay, font_path, size, args, prefix)
        return
    if not args.video or args.burn == "none":
        return
    video = Path(args.video).expanduser()
    out = Path(args.out).expanduser() if args.out else video.with_name(video.stem + f"_captioned{tag}.mp4")
    guard_output(out, [video])
    mode = args.burn
    if mode == "auto":
        mode = "libass" if has_filter("subtitles") else "png"
    if mode == "libass" and not has_filter("subtitles"):
        raise EditorError("this ffmpeg has no libass (subtitles filter); use --burn png")
    info(f"burning with {mode} ...")
    if mode == "libass":
        burn_libass(video, out, ass, font_path, fps, args)
    else:
        burn_png(video, out, events, w, h, fps, dur, lay, font_path, size, args)
    got = media_summary(str(out))
    info(f"wrote {out} ({got['duration']:.3f} s, {got['nb_frames']} frames)")


if __name__ == "__main__":
    main_guard(main)
