---
name: video-editor
description: Edits raw talking-head footage into a finished video with free tools (ffmpeg, whisper.cpp or faster-whisper, Python). Makes a proxy, a word-timed transcript, a cut list that removes pauses, retakes and filler, a frame-accurate cut, burned-in captions inside platform safe zones, loudness-correct audio, platform exports (9:16 reel, 16:9 YouTube, size-capped phone copy) and an automated QC report. Also guides motion graphics, taste and review. Use when the user wants to edit, cut, tighten, caption, subtitle, normalise, export or check a video, turn raw footage into a reel, Short, TikTok or YouTube video, remove silences or ums, add captions, or fix loudness.
---

# Video editor

You are the editor. The user brings raw footage. You hand back a cut, captioned, loudness-correct video that passed QC, plus the files that made it. Scripts do the media work. You make the decisions, show them, and ask only where a person has to choose.

Read the reference file for a stage before you run it. They hold the detail and the reasons:

| Stage | Reference | Scripts |
|---|---|---|
| 0. Setup | [reference/01-setup.md](reference/01-setup.md) | `check_setup.py` |
| 1. Ingest, transcribe, review the transcript | [reference/02-transcribe.md](reference/02-transcribe.md) | `proxy.py`, `transcribe.py`, `review_transcript.py` |
| 2. Cut list and cut | [reference/03-cut-list.md](reference/03-cut-list.md) | `silences.py`, `suggest_edl.py`, `cut.py` |
| 3. Graphics and motion onto the cut (optional) | [reference/06-motion.md](reference/06-motion.md) | your framework, then one ffmpeg overlay |
| 4. Captions, burned last | [reference/05-captions.md](reference/05-captions.md) | `captions.py` |
| 5. Loudness | [reference/04-audio.md](reference/04-audio.md) | `loudness.py` |
| 6. Export | [reference/07-export.md](reference/07-export.md) | `export.py` |
| 7. QC | [reference/08-qc.md](reference/08-qc.md) | `qc.py` |
| Taste and review | [reference/09-taste-and-review.md](reference/09-taste-and-review.md) | |
| Prompts the user can copy | [reference/10-prompts.md](reference/10-prompts.md) | |

The long guide for the user, with the why behind every step, is [PLAYBOOK.md](PLAYBOOK.md). Point the user to it when they ask how something works.

Templates: [templates/project-brief.md](templates/project-brief.md), [templates/taste.md](templates/taste.md), [templates/edl.json](templates/edl.json).

The stages run in this order every time: graphics go onto the cut before captions, so the captions are burned on top of everything and nothing covers them. Loudness comes after both, so it measures what ships. The reference files are numbered by topic, not by stage: stage 3 reads 06-motion.md, stage 4 reads 05-captions.md, stage 5 reads 04-audio.md.

Paths: the scripts live in this skill's `scripts/` folder. Run them as `python3 <skill folder>/scripts/<name>.py` from the user's project folder (the folder that holds the footage), so that `edit/...` in the commands below means the project's `edit/` folder. If setup made a virtual environment (01-setup.md), use its Python (`.venv/bin/python`, or activate it first). On Windows use `python` or `py -3` instead of `python3`. Every script prints `--help`. Outputs go to `edit/` next to the input unless `--out` says otherwise. The commands below write `scripts/` for short.

## Rules that never bend

1. **Never touch the originals.** Never delete, move, overwrite or re-encode the user's source files in place. Every output goes to `edit/` next to the footage. The scripts refuse to overwrite an input; do not work around that.
2. **Check setup first.** Run `check_setup.py` before any other step in a new environment. Fix or report what is missing before you start.
3. **Ask only what you cannot see.** You can read the file (size, length, fps, aspect, audio) and the transcript. You cannot see the platform, the style the user wants, or the target length. Ask for those, once, in one message.
4. **Gates.** Stop and get a yes at each gate below. Do not render motion before the stills are approved. Do not call a video done before `qc.py` passes and the user has watched it with sound.
5. **Versions for visual choices.** When a choice is about taste (caption style, colour, a motion graphic), show several versions as stills, side by side, and let the user pick. Never pick for them and render.
6. **Never claim what is not true.** Do not cut a sentence so that it says something the speaker did not mean. Flag every number and every "first", "best", "only", "most" in the transcript and ask whether it is checked. Captions show what was said, with names spelled right.
7. **Voice only by default.** Do not add music or sound effects unless the user asks and supplies or approves them.
8. **Numbers, not adjectives.** When you describe a change, say what moved and by how much: "cut 1.2 s of pause at 0:14", "captions up 40 px". Same when you ask the user for feedback.

## Stage 0: setup

```bash
python3 scripts/check_setup.py
```

It reports Python, ffmpeg (and whether it has `libass` and `drawtext`), a whisper engine and model, numpy, Pillow, Node, a usable font and free disk space, with the install command for this OS for anything missing. Exit code 0 means ready.

- If ffmpeg has no libass, captions still work: `captions.py` falls back to a PNG overlay. Pillow is then required.
- If no whisper engine is installed, install one (see 01-setup.md) before going on. Do not transcribe with a cloud service unless the user asks.
- In the Claude apps (not Claude Code), skills run in a sandbox. Say plainly what can and cannot run there (01-setup.md).

## Stage 1: brief, ingest, transcribe

1. Look for `edit/brief.md` and a taste file. If there is none, copy [templates/project-brief.md](templates/project-brief.md) to `edit/brief.md`.
2. Probe the footage yourself (`ffprobe`, or run `proxy.py` which prints it). Note resolution, fps, variable frame rate, rotation, audio tracks, length.
3. Ask, in one message, only the open questions. Usually:
   - Platform(s) and aspect: Reels, TikTok, Shorts (9:16), YouTube (16:9), or both.
   - Caption style: word by word, phrase, or none.
   - Length goal: a number of seconds, or "as tight as it reads".
   - Names, products and terms that will be said (for spelling).
   Write the answers into `edit/brief.md`.
4. Make the proxy and the 16 kHz WAV:
   ```bash
   python3 scripts/proxy.py path/to/clip.mov
   ```
   On 4K or larger HEVC, test on a slice first with `--start 0 --duration 60`.
5. Transcribe with word timestamps, passing the names as a prompt:
   ```bash
   python3 scripts/transcribe.py edit/clip_16k.wav --prompt "Name One, Product Two"
   ```
   If the prompt makes whisper drop most of the speech, the script notices and runs again without it.
6. **Review the transcript (required).** Whisper mishears common words, not only names (02-transcribe.md has a misheard phrase from our test), and every later stage trusts the transcript. Run:
   ```bash
   python3 scripts/review_transcript.py edit/clip_16k_words.json
   ```
   It lists words under 0.5 probability (our working default); the .txt marks them with `(?)`. For anything that will be published, also make a second transcript and diff them: the other engine, or any other model (bigger is better, but a smaller one still finds disagreements). Where two transcribers disagree, at least one is wrong:
   ```bash
   python3 scripts/transcribe.py edit/clip_16k.wav --engine faster-whisper --out edit/clip_fw_words.json
   python3 scripts/review_transcript.py edit/clip_16k_words.json --other edit/clip_fw_words.json
   ```
   Read every listed item in context, and ask the user about any you cannot settle from the sentence. Fix on the words file, without transcribing again; one or many words, the .txt, .srt and words.json are all rewritten:
   ```bash
   python3 scripts/transcribe.py edit/clip_16k_words.json --fix "heard words=right words,claude=Claude"
   ```
   Never edit timings by hand.

## Stage 2: the cut list (gate 1)

```bash
python3 scripts/silences.py edit/clip_16k.wav
python3 scripts/suggest_edl.py --words edit/clip_16k_words.json \
    --pauses edit/clip_16k_pauses.json --source edit/clip_proxy.mp4 --preset reel
```

Use `--preset reel` for short vertical videos and `--preset talking-head` for calmer long-form. `suggest_edl.py` trims the head and tail, shortens long pauses, drops isolated "um" and "uh", and **flags** (never cuts) retakes, repeated words and soft fillers like "basically".

Then do the editor's work yourself:

1. Read every flag. For each retake, read both takes. Keep the last clean take unless the earlier one is better. Read the words around each cut to check the sentence still makes sense and keeps its meaning.
2. Show the user the cut list as text: what each kept piece says, and what each cut removes and why, with timestamps and seconds saved. Include the before and after length.
3. **Gate 1: wait for a yes on the cut list.** Then apply the flags they approved:
   ```bash
   python3 scripts/suggest_edl.py ... --apply 2,5
   ```
4. Render the cut and the remapped words:
   ```bash
   python3 scripts/cut.py edit/edl.json
   ```
   `cut.py` checks that it rendered the planned frame count. Run the join check in 03-cut-list.md on every join (you cannot listen; it re-transcribes across each join and compares).
5. **Gate 1b: the user watches `edit/cut.mp4` with sound.** List every join with its time in the cut (from `edit/cut.json`) as "not listened yet" until they confirm. Nothing goes on top of the cut before this yes.

`--apply` merges the applied cuts, marks flags inside them as done, and keeps the rest open. If you hand-edit `edl.json`, a later `suggest_edl.py` run refuses to overwrite it unless you pass `--force`.

**Several clips or a pickup.** Transcribe, review and build an EDL for each clip on its own (each with its own `--out`), then join them in the order they should play and cut once:
```bash
python3 scripts/suggest_edl.py --join edit/edl_main.json edit/edl_pickup.json --out edit/edl.json
python3 scripts/cut.py edit/edl.json
```
Each piece keeps its own source and words file, so `cut_words.json` covers the whole film. The clips must share a frame rate. 03-cut-list.md has the details, including how to replace a flubbed line with a pickup.

If the user wants it shorter than the clean cut, propose which whole sentences to drop. Never speed up the voice to hit a length.

## Stage 3: graphics and motion onto the cut (optional, gate 2: stills, then motion)

Only if the brief asks for it. Skip to stage 4 otherwise. Follow [reference/06-motion.md](reference/06-motion.md) to choose a framework and [reference/09-taste-and-review.md](reference/09-taste-and-review.md) for the review loop. The order is fixed:

1. Five versions of each graphic as stills on the real frame of `edit/cut.mp4` where it will sit. The user picks.
2. Build the approved one as a standalone clip at the cut's size and frame rate: a WebM with alpha (VP9) to lay over the picture, or an opaque MP4 to replace the picture while the voice runs on. The user approves the motion.
3. Only then composite it onto the cut. Take the start time T from the word it lands on in `edit/cut_words.json`, and D from the clip's length:
   ```bash
   T=4.2; D=2.0
   ffmpeg -i edit/cut.mp4 -c:v libvpx-vp9 -i edit/graphic.webm -filter_complex \
     "[1:v]setpts=PTS-STARTPTS+$T/TB[g];[0:v][g]overlay=0:0:eof_action=pass:enable='between(t,$T,$T+$D)',format=yuv420p[v]" \
     -map "[v]" -map 0:a -c:v libx264 -crf 18 -preset veryfast -c:a copy -movflags +faststart edit/cut_gfx.mp4
   ```
   `-c:v libvpx-vp9` must come before the WebM's `-i`, or ffmpeg's own VP9 decoder drops the alpha and the graphic arrives as a black box. For an opaque full-frame insert, drop that flag and pass the MP4; the same filter covers the picture for D seconds and the voice carries on. For several graphics, run it once per graphic, each on the previous output. Tested on a 20.8 s cut: the graphic showed only between T and T + D, the rest of the frame stayed the footage, and the frame count did not change.
4. From here on, the composite (`edit/cut_gfx.mp4`) is the picture: stage 4 previews and burns captions on it, so the captions sit on top of the graphics.

State the licence of the framework you use. Remotion is free for individuals, non-profits and companies of up to 3 employees; anyone else needs a Company License ([remotion.dev/pricing](https://www.remotion.dev/pricing), [LICENSE.md](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md)). If that applies to the user, say so before you build.

## Stage 4: captions, burned last (gate 3: stills)

Caption timing comes from the remapped words of the cut, never from the raw transcript. The picture is `edit/cut.mp4`, or `edit/cut_gfx.mp4` if stage 3 ran (use that name in the commands below; graphics never change the timing).

1. Pick candidate looks from the caption catalogue in [reference/05-captions.md](reference/05-captions.md). Render stills only, one `--label` per version so none overwrites another:
   ```bash
   python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 \
       --style word --preview 2.5,8,15 --burn none --label strict
   python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 \
       --style word --preview 2.5,8,15 --burn none --platform organic --label organic
   ```
   The preview stills draw the safe zone in red. By default the caption block sits on the bottom edge of that zone (about 0.60 of the height on a vertical video, since the strict zone ends 1,248 px down a 1,920 px frame). The script warns when the block leaves the chosen zone, and on vertical video also names each app (Reels, TikTok, Shorts) whose UI the block would sit under. Look at every still yourself first: no script can see a face. On a chest-up shot the strict zone can put the words on the mouth; `--platform organic` (block centre about 0.78) clears the face but sits under the apps' bottom UI. That is the user's call: show both, and say which zone each version respects.
2. Show three to five versions side by side (style, size, position, colour). **Gate 3: the user picks one**, or asks for changes in numbers.
3. Burn the approved look, with the same settings and label:
   ```bash
   python3 scripts/captions.py edit/cut_words.json --video edit/cut.mp4 --style word --label strict
   ```
   `--burn auto` uses libass when ffmpeg has it and the PNG overlay when not. Both give the same timing. The script also writes an upload `.srt` of phrases with sentence capitals (two lines, 25 characters a line on 9:16, 42 on 16:9) whatever the burned style is; upload that one as the platform's closed captions.

## Stage 5: loudness

Normalise the finished mix, after graphics and captions, so the measurement is of what ships:

```bash
python3 scripts/loudness.py edit/cut_captioned_strict.mp4 --target social
```

`social` is -14 LUFS integrated, true peak -1 dBTP (the level [Spotify](https://support.spotify.com/us/artists/article/loudness-normalization/) normalises to; the other targets and their sources are in 04-audio.md). The script measures twice and reports before and after. If it warns that it took more than 6 dB off the peaks, or that the loudness range (LRA) dropped by more than 2 LU (our working default), listen to the loudest moments for squashing or pumping and tell the user. Do not add music.

## Stage 6: export

```bash
python3 scripts/export.py edit/cut_captioned_strict_loud.mp4 --preset reel --out edit/final_reel.mp4   # 1080x1920
python3 scripts/export.py edit/final_reel.mp4 --preset phone --max-mb 25 --out edit/final_phone.mp4
```

The `reel` preset is the one for Reels, TikTok and Shorts alike (all 1080x1920). Without `--out`, the file is named `<input stem>_<preset>.mp4`. The phone copy never goes above the input's own video bitrate, so it is never bigger than the master.

If the source shape does not match the preset (a 9:16 cut for the `youtube` preset), `export.py` stops and asks for `--fit`. Ask the user: `--fit cover` crops (set `--crop-x` to keep the face), `--fit contain` adds bars. Never burn vertical captions into a 16:9 copy: reframe the clean cut first, then caption it again. 07-export.md has the worked 9:16-to-16:9 recipe. Export keeps the source frame rate ([YouTube](https://support.google.com/youtube/answer/1722171?hl=en): upload at the rate it was recorded).

## Stage 7: QC (gate 4)

```bash
python3 scripts/qc.py edit/final_reel.mp4 --preset reel --expect-duration 20.77
```

Pass the `duration` from `edit/cut.json` as `--expect-duration`.

It checks aspect, codec, pixel format, constant frame rate, duration, one audio track at 48 kHz, loudness and true peak on the encoded file, black frames, frozen frames, long silences, faststart and colour tags, and writes `<video>.qc.json`. Exit code 0 means PASS.

- If it fails, fix the cause and run it again. Never edit the QC report or loosen a threshold to pass.
- It also writes a contact sheet, `<video>.sheet.png` (18 frames spread over the whole video; `--sheet 0` turns it off). Look at it yourself: captions inside the safe zone, nothing over the face, no black or frozen frames.
- **Gate 4: the user watches the whole video with sound**, on a phone for vertical video. Give them the list in 08-qc.md of what QC cannot check (lip sync, a bad join, a misread caption, meaning). The video is done when they say so.

## When to ask, and when not to

Ask:
- the platform, caption style and length goal, if the brief does not say;
- before any cut that changes meaning, drops a whole sentence, or touches a claim;
- before cropping, adding music or sound, or using a paid tool;
- at every gate.

Do not ask:
- anything you can read from the file, the transcript or the brief;
- permission to run analysis scripts, make proxies or render previews into `edit/`;
- which pause lengths to use (use the preset; mention it).

## How to report back

After each stage, tell the user in a few lines: what you ran, what changed in numbers (length before and after, LUFS before and after, cuts made), where the files are, and what you need from them. Show stills as images. Keep a short log in `edit/log.md` of every decision and every note the user gave, in their words, so the next session starts from it. When the user reacts to a look, add their words to the taste file with the date (see [templates/taste.md](templates/taste.md)).

## Common failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| Captions drift late through the video | captions timed from the raw transcript, not the cut | use `cut_words.json` from `cut.py` |
| Click or pop at a join | cut inside a word or no fade | `cut.py` adds fades; move the cut into the pause (03-cut-list.md) |
| A word is chopped | cut point inside speech | widen the piece by 0.05 to 0.1 s; re-check with `silences.py` |
| Transcript times wander | VFR or long HEVC source | always transcribe the proxy WAV; see 02-transcribe.md |
| QC fails loudness after export | measured before a later re-encode | run `loudness.py` last before export, then QC the export |
| Captions over the face | strict safe zone on a chest-up shot | show a `--platform organic` version or set `--y` (a fraction of height), say which zone and which app UI it gives up, re-check the stills |
| A graphic covers the captions | captions burned before the graphic | composite graphics onto the cut first (stage 3), caption the composite |
| Graphic arrives as a black box | WebM decoded without alpha | put `-c:v libvpx-vp9` before the WebM's `-i` |
| A common word is wrong in the captions | mishearing that nobody reviewed | `review_transcript.py`, then `transcribe.py <words.json> --fix "wrong words=right words"` and caption again |
| Audio and video start apart | camera file with offset streams | the proxy fixes it; check `proxy.py` warnings |
