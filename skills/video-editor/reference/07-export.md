# 07. Export

One encode per destination, from the finished, loudness-corrected file. Every preset writes h264, yuv420p, constant frame rate, BT.709 colour tags and faststart, which every platform and phone plays.

```bash
python3 scripts/export.py edit/cut_captioned_loud.mp4 --preset reel --out edit/final_reel.mp4
python3 scripts/export.py edit/final_reel.mp4 --preset phone --max-mb 25 --out edit/final_phone.mp4
```

Without `--out`, the file is named `<input stem>_<preset>.mp4` beside the input.

## Presets

| Preset | Size | Video | Audio | Use for |
|---|---|---|---|---|
| `reel` | 1080x1920 (9:16) | h264 High, CRF 18 | copied if AAC 48 kHz, else AAC 192k | Reels, TikTok and Shorts (there is no separate TikTok preset; all three take 1080x1920) |
| `youtube` | 1920x1080 (16:9) | h264 High, CRF 18 | as above | YouTube, LinkedIn, websites |
| `square` | 1080x1080 (1:1) | h264 High, CRF 18 | as above | feeds that crop to square |
| `phone` | the input's size | two-pass h264 to a size cap | AAC 128k | sending over chat apps, quick review |

CRF 18 and the 25 MB phone cap are our working defaults: CRF 18 looks clean on talking heads at a sensible size, and 25 MB passes most chat apps. Raise the cap with `--max-mb` if your app allows more.

The picture is encoded more than once on the way: the proxy, `cut.py`, `captions.py` (and a graphics composite) each write h264 (the proxy at CRF 20, the others at CRF 18), and only the final export uses `-preset slow`. That is fine for social video. For a higher-quality master, pass `--crf 14 --preset slow` to `cut.py` and `captions.py` as well as `--crf 14` to `export.py`, so the intermediate encodes do not soften the picture.

The equivalent ffmpeg command for the reel preset, if you want to run it by hand:

```bash
ffmpeg -i in.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,format=yuv420p" \
  -c:v libx264 -profile:v high -crf 18 -preset slow -fps_mode cfr \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart out_reel.mp4
```

## Frame rate

Export keeps the source frame rate. [YouTube's upload guidance](https://support.google.com/youtube/answer/1722171?hl=en) says content "should be encoded and uploaded in the same frame rate it was recorded" and lists 24, 25, 30, 48, 50 and 60 fps, with 48 kHz audio. Only change it with `--fps` when you have a reason, such as matching another clip.

## When the aspect does not match

A 16:9 recording exported as a reel, or the reverse, needs a choice, and `export.py` will not make it for you: when the input shape differs from the preset by more than 1% and no `--fit` is given, it stops with an error that names both options. Ask the user, then pass one.

- `--fit cover`: scale to fill the frame and crop the rest. A 9:16 cut covered into 16:9 keeps only the middle third of the height, usually the face from the eyebrows to the chin. Move the crop window with `--crop-x` and `--crop-y` (0 is left or top, 1 is right or bottom, 0.5 centre). Make a still first and check the face is inside the frame and inside the safe zone.
- `--fit contain`: scale to fit and pad with black. Nothing is lost; the bars show.

Never export a captioned file into the other shape: a crop cuts the captions off, bars shrink them, and the safe zones differ. Go back to the clean cut and caption it again for the new shape.

### Worked recipe: a 9:16 reel to a 16:9 YouTube copy

Tested on a 20.8 s vertical cut (1080x1920, 30 fps). Start from `cut.mp4` (or `cut_gfx.mp4` if graphics went on) and `cut_words.json`, not from the captioned reel:

```bash
# 1. reframe the clean cut; contain = the full vertical frame with bars at the sides
python3 scripts/export.py edit/cut.mp4 --preset youtube --fit contain --out edit/wide.mp4
# 2. caption for 16:9: phrase style, up to 42 characters a line, the broadcast safe area
python3 scripts/captions.py edit/cut_words.json --video edit/wide.mp4 --style phrase
# 3. loudness on the captioned wide file
python3 scripts/loudness.py edit/wide_captioned.mp4 --target social
# 4. final encode and QC
python3 scripts/export.py edit/wide_captioned_loud.mp4 --preset youtube --out edit/final_youtube.mp4
python3 scripts/qc.py edit/final_youtube.mp4 --preset youtube
```

`cut_words.json` stays valid because reframing does not change any time. In our run the phrase captions kept every line within 40 characters and two lines, the last caption ended at the end of the video, and QC passed with no failures. Expect notes along the way on other footage: in a second test the captions step said 5 of 7 phrases read faster than 20 characters per second, and loudness warned about 6 dB of limiting and a loudness range falling from 4.2 to 1.6 LU. Those are notes to act on (shorter lines, a listen to the loudest moments), not failures. Use `--fit cover --crop-y 0.35` instead of `contain` only if the user wants a full-width picture and accepts the crop; make a still first.

## The phone copy

```bash
python3 scripts/export.py edit/final_reel.mp4 --preset phone --max-mb 25
```

It works out the video bitrate as the cap in MB x 8192 / seconds, minus 128 kbps of audio and 40 kbps of container margin, at most 9,000 kbps, runs a two-pass encode, and checks the size afterwards. It never asks for more than the input's own video bitrate: a short final already under the cap is copied at about its own bitrate, so the phone copy is never bigger than the master (in our test the 14.2 MB reel gave a 13.6 MB phone copy, capped at 5,404 kbps). A very long video under a small cap will look soft; the script stops when the video bitrate would fall under 300 kbps. Make the phone copy from the final, not from an earlier stage.

## Audio

If the input audio is already AAC at 48 kHz, export copies it, so the loudness and true peak you measured do not move. Anything else is re-encoded to AAC 192k at 48 kHz. Either way, run `qc.py` on the exported file: that measurement is the one that counts.

## Names and versions

Keep every export in `edit/` with a clear name (`final_reel.mp4`, `final_youtube.mp4`, `final_phone.mp4`). When the user asks for changes after a final, write `final_reel_v2.mp4` rather than overwrite, so they can compare.
