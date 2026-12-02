# 05. Captions

Contents: The command; Timing; Position: safe zones and the face; Look; Stills before burn-in (the gate); Burn-in: libass or the PNG fallback; Checks; Caption styles.

Captions are timed from the words of the cut, placed inside the platform safe zone, kept off the face, and burned in. Also keep the `.srt` file: upload it as a proper caption track where the platform allows, because burned-in text does not replace a caption file for accessibility ([WCAG 1.2.2](https://www.w3.org/WAI/WCAG22/Understanding/captions-prerecorded.html)).

## The command

```bash
python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 --style word
```

Writes, next to the video:
- `cut_captions.ass`: the styled caption file (libass format).
- `cut_captions.srt`: the upload caption file, always phrases of up to two lines with the transcript's punctuation and a capital at the start of each sentence, whatever the burned style is, because single upper-case words are hard to follow with a screen reader or as closed captions.
- `cut_captions.json`: every caption event with its time and position, the placement warnings, for review.
- `cut_captioned.mp4`: the video with captions burned in (unless `--burn none`).

`--label NAME` adds `_NAME` to every one of these names (and to the preview stills), so versions never overwrite each other: `cut_captions_organic.srt`, `cut_captioned_organic.mp4`.

**Characters per line, one number per format:** 42 on 16:9 and 25 on 9:16, for burned phrase captions and the upload `.srt` alike. 42 is the [Netflix](https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide) line length for landscape. 25 comes from the [BBC](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/), whose vertical-video guidance gives about 25 characters across 90% of a 9:16 frame: past that, a line at a readable size no longer fits the narrow frame, and the app shows the upload file in the same narrow frame. `--max-chars` changes the burned number only.

## Timing

Caption times come from `cut_words.json`, written by `cut.py`. Never time captions from the raw transcript: every cut shifts everything after it.

**Word style** (`--style word`), our working defaults:
- a word appears 0.03 s before it is spoken, so it lands with the sound;
- it holds at most 0.55 s, then clears, so long pauses are not filled with a stale word;
- it stays 0.12 s after it is spoken when the next word is not already due;
- it is on screen for at least 3 frames, so it never flickers;
- short words ("a", "of", "to") merge with their neighbour, so the rhythm reads in phrases;
- upper case by default (`--case as-is` to keep the transcript's case).

**Phrase style** (`--style phrase`):
- up to 42 characters per line on 16:9 and 25 on 9:16 (the reason is above), two lines at most;
- a phrase is held longer when it would otherwise be faster than 20 characters per second (Netflix's adult limit), as long as the next phrase is not due;
- lines break at punctuation and between phrases, not inside them; a phrase that needs more lines than allowed is split into two captions, never squeezed;
- two-line captions are balanced so the lines are close in length;
- if a line still does not fit the safe width at the chosen size, the font shrinks for that caption only and the script says so;
- no caption runs past the end of the video.

Set `--max-chars` and `--max-lines` to override.

## Position: safe zones and the face

The app interface covers part of every vertical video: the caption and buttons at the bottom, the icons on the right, the header at the top. Captions must sit inside what stays visible.

`captions.py` picks the zone from `--platform` (or from the aspect when `auto`). The figures, their sources and their limits are in "Safe zones" at the end of this file; this section only says how the script uses them. Platforms change their interface, so check on your own phone.

- `vertical` (default for 9:16), `reels`, `shorts`: the one layout for all three apps.
- `tiktok`: the same, with the right edge moved in for TikTok's button column.
- `organic`: a looser working default for organic posts, for tight shots where the strict zone puts words on the mouth.
- `landscape` (default for 16:9): the broadcast graphics-safe area.

By default the caption block sits on the bottom edge of the zone, a small margin above it (on a 1080x1920 frame with the strict zone, centre about 0.60 of the height; with `organic`, about 0.78). `--y 0.7` sets the centre yourself, as a fraction of the height. The preview stills draw the zone in red.

Two warnings, both printed and saved in `cut_captions.json`:
- the block leaves the chosen zone at the chosen size (for example a `--y` below it);
- on vertical video, the block enters an app's own UI zone. The script checks Reels, TikTok and Shorts one by one (the rows in "Safe zones" below) and names each app, with the pixel line it crosses. The default `vertical` zone passes all three; `organic` and a low `--y` do not, and the warning says so.

The face rule: captions never cover the eyes or mouth. No script can see a face: Claude checks the stills, and the user decides.

**The trade-off on a chest-up shot, TikTok in particular.** The strict zone ends 1,248 px down (1,260 px for TikTok's 660 px bottom band), which on a chest-up framing is often mouth or chin height. In our test the strict zone put the word on the mouth and chin, and `organic` (centre about 0.78) cleared the face but sat under TikTok's bottom UI (its caption and sound line), with a warning for all three apps. Neither is free: the strict zone keeps the words clear of the app and covers the face; organic keeps the face clear and lets the app's own text sit over the words for viewers who do not swipe it away. Show both as stills, say what each gives up, and let the user pick. A third way, if they want neither: a smaller font or one-line phrases with a `--y` just inside the zone, or reframe with more headroom when filming next time.

## Look

- `--font path/to/Bold.ttf`: any TTF or OTF. Without it, the script finds a bold sans on the system and says which.
- `--font-size`: in pixels at the video's size. The default scales with the frame height.
- `--color "#FFFFFF"`, `--outline 3`: text colour and outline width in px. An outline or box keeps white text readable on any background.
- `--box --box-opacity 0.55`: a rounded box behind the text instead of an outline.
- `--emphasis "free,today" --accent "#FFD23F"`: these words in the accent colour. One per line at most, or nothing stands out.

Check contrast: text against its background should meet at least 4.5 to 1 ([WCAG 1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)). An outline or a box is the reliable way to get there over moving video.

## Stills before burn-in (the gate)

```bash
python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 \
    --style word --preview 2.5,8,15 --burn none --label strict
python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 \
    --style word --preview 2.5,8,15 --burn none --platform organic --label organic
```

Writes `cut_preview_strict_2.50s.png`, `cut_preview_organic_2.50s.png` and so on: the real frame with the caption as it will look and the safe zone drawn as a red box. Without `--label` the stills are `cut_preview_2.50s.png`; with `--out edit/v3.mp4` they are named after it (`v3_2.50s.png`). Pick moments with the longest caption and the closest framing. Look at every still yourself first: inside the red box, off the face, readable at phone size.

Give each version its own `--label` and put the stills side by side. Let the user pick one, then burn with exactly the same settings and label. If stage 3 laid graphics on the cut, preview and burn on `edit/cut_gfx.mp4`, so you see the captions over the graphics.

## Burn-in: libass or the PNG fallback

`--burn auto` (default) picks the path:

- **libass**, when ffmpeg has the `subtitles` filter: ffmpeg renders the `.ass` file. The script copies the font into a `fonts/` folder beside it and runs ffmpeg there, so the right font is found on every OS.
- **PNG overlay**, when it does not (many builds, including some Homebrew ffmpeg builds, lack libass and drawtext): Pillow draws each caption as a transparent PNG, an ffconcat list gives each image its exact duration at the video frame rate, and one ffmpeg `overlay` pass puts them on the video. Timing is frame-exact, the same as libass.

Force a path with `--burn libass` or `--burn png`. `--burn none` writes the files without rendering.

## Checks

- Play the captioned video at 0.5 speed and read along, or ask the user to. Every word should land with its sound.
- Read `cut_captions.srt` top to bottom for spelling, names and numbers. Fix the words with `transcribe.py <words.json> --fix "wrong words=right words"` (no new transcription), then `cut.py edit/edl.json --dry-run` so `cut_words.json` picks up the fix without a new render, then `captions.py`.
- Look at the contact sheet `qc.py` writes (08-qc.md) and check that no frame has a caption over the face or outside the safe zone.

## Caption styles

A catalogue of caption types, when each one fits, and the numbers that keep them readable. "Overdone when" is opinion unless a source is linked. "Our working default" marks a studio habit, not a published figure. Checked 2026-11-22.

### Pick a style in one minute

- **16:9 talking head, or anything over about a minute:** phrase captions.
- **Short vertical reel with fast speech:** word-by-word, or a karaoke highlight if you want people to read ahead.
- **One line that carries the point:** add emphasis to one word, by colour or weight.
- **The hook, a chapter title or a stat:** a big hero word, used rarely.
- **Name and role of a speaker or source:** a name strap, low inside the safe zone (its bottom edge no lower than y 1,248 on a 1080x1920 frame).
- **Accessibility:** always also upload a proper caption file (SRT) in sentence case with punctuation, not upper-case single words. Burned-in style captions do not replace it ([WCAG 1.2.2](https://www.w3.org/WAI/WCAG22/Understanding/captions-prerecorded.html)).

### Catalogue

| Type | What it does | Use it when | Overdone when | How |
|---|---|---|---|---|
| Phrase captions | A short phrase, 1 or 2 lines, timed to speech | Default for 16:9 and anything long; easiest to keep inside reading-speed rules | Lines over 42 characters or over 20 characters per second ([Netflix](https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide)); breaks in the middle of a phrase ([BBC](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/)) | ffmpeg with libass: `-vf "subtitles=cap.srt:force_style='FontName=Inter,Fontsize=22,Outline=2'"`; without libass, `scripts/captions.py` draws PNG overlays |
| Word-by-word | 1 to 3 words at a time | Short vertical reels, fast speech | Every word popping with scale and colour; long stretches become tiring | Remotion: `createTikTokStyleCaptions({captions, combineTokensWithinMilliseconds: 0})` gives one word per page ([Remotion](https://www.remotion.dev/docs/captions/create-tiktok-style-captions)); `scripts/captions.py` word mode |
| Karaoke highlight | Whole phrase on screen, the current word changes colour | Reels where viewers read ahead but still track the voice | A highlight colour that fails contrast ([WCAG 1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html)); rainbow cycling | Remotion: pages from `createTikTokStyleCaptions` (the doc example uses 1200 ms), then colour the token whose start and end contain the current time; ffmpeg: ASS `\k` karaoke tags with `subtitles=` |
| Emphasis by colour or weight | One key word in an accent colour or heavier weight | One idea per line that carries the point | More than one emphasised word per line, so nothing stands out | Style the token if it is in an emphasis list |
| Emphasis by scale | The key word grows slightly | Numbers, names, the punchline | Bouncy overshoot; scaling from 0 ([Emil Kowalski](https://emilkowal.ski/ui/7-practical-animation-tips) says start at 0.9 or higher) | Remotion: `spring({frame, fps, config: {damping: 200}})` mapped to scale 1.0 to 1.1 ([spring](https://www.remotion.dev/docs/spring)) |
| Big hero words | One or two very large words, often behind or beside the speaker | The hook, chapter titles, a stat | Every sentence gets one, so none of them mean anything | Absolute-positioned text with ease-out opacity and y over 9 to 15 frames ([Material 3](https://m3.material.io/styles/motion/easing-and-duration/applying-easing-and-duration) durations at 30 fps) |
| Kinetic type | Words move, build and rearrange with the speech | A short explainer beat with no b-roll | Constant motion on every line; motion for its own sake ([Apple HIG](https://developer.apple.com/design/human-interface-guidelines/motion)) | Per-word `interpolate` with `Easing.bezier(0, 0, 0.2, 1)` and a short stagger ([Remotion Easing](https://www.remotion.dev/docs/easing)) |
| Emoji captions | Emoji next to or instead of a word | Casual, entertainment content | Founder or business films; emoji as decoration; screen readers read them aloud | An emoji font in the caption span |
| Name strap (a "lower third" on TV) | Name and role, low on screen but inside the safe zone: on 9:16 its bottom edge no lower than y 1,248 of 1,920, which is above the frame's true lower third | First appearance of a speaker or a source | Placed in the real lower third of a vertical frame, under the app's caption and buttons; left on screen too long | About 3 to 4 s, ease-out in and a shorter ease-in out ([NN/g](https://www.nngroup.com/articles/animation-duration/)); ffmpeg with drawtext: `enable='between(t,2,6)'` |

Notes:
- The ffmpeg `subtitles=` and `drawtext` filters only work if your ffmpeg was built with libass and drawtext. Many builds are not. `scripts/check_setup.py` tells you; `scripts/captions.py` falls back to drawing PNG overlays.
- Remotion's [@remotion/captions](https://www.remotion.dev/docs/captions/create-tiktok-style-captions) helper turns a Whisper transcript into word-by-word pages, which saves hand-rolled timing. [@bonsaixbt](https://x.com/bonsaixbt/status/2118711268475392443) recommends it for exactly this.
- Mixed case reads better than all caps for running captions ([DCMP](https://dcmp.org/learn/captioningkey/601)). All-caps works for one hero word at a time.

### Readability numbers

| Rule | Figure | Source |
|---|---|---|
| Reading speed | 160 to 180 words per minute, about 0.33 to 0.375 s per word | [BBC](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/) |
| Reading speed, stricter | Upper level not above 160 wpm; middle level not above 140 wpm | [DCMP](https://dcmp.org/learn/captioningkey/601) |
| Characters per second | Adults up to 20 | [Netflix](https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide) |
| Line length | 42 characters per line, two lines max | [Netflix](https://partnerhelp.netflixstudios.com/hc/en-us/articles/217350977-English-USA-Timed-Text-Style-Guide) |
| Lines on screen | 2 max on 16:9, 3 max on 9:16 | [BBC](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/) |
| Width | 68% of a 16:9 frame; 90% of a 9:16 frame, about 25 characters | [BBC](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/) |
| Line breaks | At natural points, ideally punctuation | [BBC](https://www.bbc.co.uk/accessibility/forproducts/guides/subtitles/) |
| Contrast | At least 4.5:1; 3:1 for large text (18 pt, or 14 pt bold) | [WCAG 1.4.3](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html) |
| Smallest readable text on a phone | About 20 px of ink at 1080 wide | our working default |
| Shortest time on screen | Each word at least 3 frames at full opacity; 4 when words replace each other | our working default |
| Longest hold | A word with nothing after it stays at most 0.55 s | our working default |
| Sync | Every caption within 2 frames of its word; no caption over silence | our working default |

The standards differ: DCMP is the slowest, Netflix counts characters, not words. A sensible check for talking heads is the BBC range in words per minute plus the Netflix limit in characters per second.

Legibility over footage: white on a plain dark background passes contrast easily. Over moving footage, add an outline or shadow, or put the word on a soft dark pill. In the studio's footage, white text on a white shirt measured 1.3:1, which fails (our measurement). Grow a pill with the words; a full-width empty pill reads as a bar (our working default).

Do not fade a replacing word in from zero opacity: in the studio's test most word changes had a near-empty first frame and read as flicker. Hard-cut word to word, or ease scale only (our working default).

### Placement rules from practitioners

- Low in the safe zone (on 9:16 the block sits about 60% down, above the app's bottom UI), never over the face, one idea per caption, never split a brand name across two captions (after [@ladprofit](https://x.com/ladprofit/status/2115450836398882941), who says "lower third"; on a vertical frame the lower third is under the app's UI, so we keep the rest of the rule and move the words up).
- Check every caption at phone size, and check your face stays in frame ([@notmissing_](https://x.com/notmissing_/status/2116456809993257132)).
- Re-check timing on the rendered file, where the voice actually goes quiet ([@PrajwalTomar_](https://x.com/PrajwalTomar_/status/2114696125295051005)).
- Captions drawn at a fixed height must move with a zoom, or they hit the chin (our working default).

### Safe zones

These figures come from **secondary guides** that measured each platform's template files. Meta's own safe-zone page gives no pixel figures (it says Reels ads with a disclaimer should keep the bottom 40% clear); TikTok's says the zone varies with caption length. Treat them as guides and check them against the current app before you rely on them.

| Platform (1080x1920 unless noted) | Top | Bottom | Sides | Source |
|---|---|---|---|---|
| Instagram and Facebook Reels | 14% (269 px) | 35% (672 px) | 6% (65 px) each | [AdsUploader](https://adsuploader.com/blog/meta-ads-safe-zones), secondary; Meta's [own page](https://www.facebook.com/business/help/980593475366490) gives no pixel figures |
| Instagram and Facebook Stories | 14% (269 px) | 20% (380 px) | 6% each | [Lucid Media](https://www.lucidmedia.co.nz/blog/instagram-facebook-ad-safe-zones-2026/) (secondary); Lucid says Meta unified the Stories and Reels zone in March 2026, so use the Reels row when unsure |
| TikTok in-feed | 240 px | 660 px | 120 px, plus a 180 px button column on the right | [PixFit](https://pixfit.ai/ad-sizes), secondary; TikTok says the zone depends on dimension, caption length and format ([TikTok](https://ads.tiktok.com/resources/help/article/tiktok-auction-in-feed-ads)) |
| YouTube Shorts | 288 px | 672 px | left 48 px, right 192 px | [Clear Cortex](https://clear-cortex.com/insights/tiktok-safe-zones), secondary, from Google's diagram ([Google Ads](https://support.google.com/google-ads/answer/13547298?hl=en)) |
| 16:9 (1920x1080), broadcast graphics-safe area | 5% (54 px) | 5% (54 px) | 5% (96 px) | [EBU R 95](https://tech.ebu.ch/docs/r/r095.pdf) (official, broadcast; YouTube publishes no figure); action safe is 3.5% |

One layout for all three vertical apps: keep text inside x 120 to 780 px and y 288 to 1,248 px on a 1080x1920 frame ([Clear Cortex](https://clear-cortex.com/insights/tiktok-safe-zones), secondary). Above 840 px down you can widen to x 888. These are ad-placement numbers; organic posts are similar.