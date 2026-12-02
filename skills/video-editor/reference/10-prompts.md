# 10 Prompts: copy, fill the [BRACKETS], paste

One prompt per stage, in the order the skill works: setup, transcribe and review, cut list and cut, motion, captions, loudness, export, then QC and your own watch. Each prompt asks for something you can check before the next step. Run them in order in Claude Code, with the `video-editor` skill installed. Replace every [BRACKET] with your own value and delete any line that does not apply.

Why they are written this way: Claude works best when you give it the reason, say what to do rather than what to avoid, and state numbers instead of adjectives ([Anthropic, prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices); [@0xclayo](https://x.com/0xclayo/status/2111079749342675440)). Ask for a plan first and review it ([@Shpigford](https://x.com/Shpigford/status/2015250030815584647)).

## Contents

0. Project brief
1. Setup
2. Transcribe and review the transcript
3. Cut list (EDL) before any render
4. Render the cut, check the joins, watch it
5. Motion: five directions first
6. Motion: scene spec with enter, hold, exit
7. Captions, burned last
8. Loudness
9. Export
10. QC, review and your own watch
11. Learn a reference style

---

## 0. Project brief (paste once at the start)

```
I am editing a [talking-head / tutorial / product demo] video.
Footage: [path to the folder or file]. Do not modify or delete anything in that folder; write all outputs to an edit/ folder next to it.
Platform: [Instagram Reels / TikTok / YouTube Shorts / YouTube 16:9]. Aspect: [9:16 at 1080x1920 / 16:9 at 1920x1080]. Frame rate: same as the footage.
Target length: [about N seconds / as short as the content allows].
Audience: [who watches]. The one thing they should remember: [one sentence].
Style: [phrase captions / word-by-word captions / no captions]. Graphics: [none / a few / a motion-heavy explainer].
Audio: voice only. [Do not add music. / I will add music myself. / Add music from [file] at least 8 dB under every word.]
My taste file is [path to taste.md]; read it first and follow it over anything in this brief.
Names and terms that Whisper will need: [Name One, Product Two, Term Three].
Before doing anything, tell me what you understood and what you still need from me.
```

## 1. Setup

```
Run scripts/check_setup.py and show me the result.
For anything missing, give me the exact install command for my system ([macOS / Windows / Linux]) and wait for me to run it.
Install Python packages in a virtual environment (python3 -m venv .venv && . .venv/bin/activate, then pip).
Tell me whether my ffmpeg can burn captions (libass or drawtext) and which caption method you will use if it cannot.
```

## 2. Transcribe and review the transcript

```
Make an editing proxy and a 16 kHz mono WAV for [file] with scripts/proxy.py.
Transcribe the whole WAV with word-level timestamps using scripts/transcribe.py, with these names as the --prompt: [Name One, Product Two].
Then run scripts/review_transcript.py on the words file[, with --other on a second transcript from another model or engine].
Show me:
1. the full transcript as plain text with a timestamp every sentence,
2. every word the review lists, with its time and the words around it,
3. any names, numbers or phrases that look misheard or do not make sense in context.
I will read the whole transcript myself as well.
Do not cut anything yet.
```

Read the whole transcript against what you said, not only the names. Common phrases get misheard too, and nothing may flag a misheard phrase. Then fix every error before anything else uses the words:

```
Fix these words in the transcript with scripts/transcribe.py --fix: [heard words=right words, heard words=right words].
Keep the fixes in a fix table in edit/ so the same fixes apply to the cut, the captions and the .srt.
Then show me the corrected transcript again so I can confirm it.
```

## 3. Cut list (EDL) before any render

```
Make a cut list for a clean cut: remove long pauses, false starts, repeated lines (keep the last good take), and bad takes.
Use scripts/silences.py (threshold from my own voice level) and scripts/suggest_edl.py with the [reel / talking-head] preset. The reel preset also covers TikTok and Shorts.
suggest_edl.py only flags retakes that repeat words, so also read the transcript yourself for restarts and false starts.
Rules:
- Cut in measured silence, never on Whisper word edges.
- No shot under 1.2 s. Never speed up my voice.
- List fillers, hesitations and flagged repeats with timestamps and a suggested tighter line, but do not apply them until I say yes.
Show me the cut list as a table: piece number, source start and end, the words in it, and the reason for every cut between pieces.
Do not render until I approve the list.
```

## 4. Render the cut, check the joins, watch it

```
I approve the cut list [with these changes: ...].
Render it with scripts/cut.py: one pass, frame-exact, short fades at real joins only. It writes edit/cut.mp4, edit/cut.json and edit/cut_words.json.
Then run the join check below on every join and report each join by its time in the cut.
Show me the frames 5 before and 5 after every join, numbered by frame.
Tell me the new length. I will watch the cut with sound before we go on; list every join as "not listened yet" until I confirm.
```

The join check Claude runs, as written in `reference/03-cut-list.md`:

### The join check

Run it on every join of `edit/cut.mp4`, after `cut.py` and before the user watches the cut. Claude cannot listen, so it re-reads each join instead.

1. Find the joins: each piece's `out_end` in `edit/cut.json`, except the last, is the time J of a join in the cut.
2. Cut a 3-second slice centred on the join (1.5 s each side) and transcribe it on its own:
   ```bash
   J=13.8
   ffmpeg -v error -ss $(python3 -c "print(max(0, $J - 1.5))") -t 3 -i edit/cut.mp4 -vn -ac 1 -ar 16000 edit/join_check.wav
   python3 scripts/transcribe.py edit/join_check.wav --out edit/join_check_words.json
   ```
3. Compare `edit/join_check_words.txt` with the words of `edit/cut_words.json` that start between J - 1.5 and J + 1.5 s. Read the words either side of J most closely.
4. Pass: the same words in the same order. Ignore the first and last word of the slice: a word cut in half by the slice edge is often dropped, guessed ("And" for a breath) or marked `(?)`. Ignore spelling and contractions ("I'll" for "I will").
5. A word missing, doubled or merged next to J is a suspect. Tell a whisper artefact from a real fault by transcribing a wider slice, 4 s each side (`-ss` J - 4, `-t 8`). If the wider slice reads right, it was an artefact of the short slice. If the same word is still missing or doubled at J, the join is wrong: move the cut point into the pause (`silences.py`), render again, and check again.
6. Report every join to the user by its time in the cut, with the result, and keep them listed as "not listened yet" until the user has watched the cut with sound (gate 1b). The check finds dropped and doubled words; only a person hears a click, a breath cut in half or a change in tone.

In our test, the join at 13.8 s read "...learn how to do this, comment editor and I'll send you a." against the cut's "...learn how to do this, Comment editor and I will send you a": a pass (an extra "And" at the slice start, a contraction, and the last word cut by the slice edge).

## 5. Motion: five directions first

Graphics go onto the approved cut, before captions.

```
I want a graphic at [time in the cut, or the words where it should land]: [what it should show, using real data from [source]].
Before building anything, design five genuinely different directions: different layouts and different ideas of what moves, not one design in five colours.
Render each as one still of its landed state, at final size, on my real footage frame at that moment, leaving room for the captions that go on last.
Use only the values in [motion-tokens.json]; if you need a new value, ask me.
Put the five stills side by side, numbered 1 to 5, and tell me in one line what each one is.
```

## 6. Motion: scene spec with enter, hold, exit

After you pick a still, use this structure for the motion. It follows [@rryssf](https://x.com/rryssf/status/2109336862099911149): exact on-screen text, then enter, hold and exit in seconds, one animation system.

```
Build direction [number] as a standalone clip in [HyperFrames / Remotion].
(If you set up HyperFrames from a script, use npx hyperframes init --non-interactive --skip-skills. Render reviews with npx hyperframes render --quality draft, finals with npx hyperframes render --output [file].mp4, overlays with --format webm. For Remotion: npx remotion render [entry-point] [composition-id] [output-location].)
Canvas: [1080x1920 / 1920x1080] at [30] fps, [transparent / on black].
On-screen text, exactly: "[line one]" / "[line two]".
Timing, in seconds from the start of the clip:
- Enter: [0.0] to [0.4]. [What moves, from where to where, in px.] Ease: [enter token].
- Hold: [0.4] to [2.6]. [Any small movement during the hold, for example a 15 px drift.]
- Exit: [2.6] to [2.85]. [What leaves and how.] Ease: [exit token]. Exit shorter than the enter.
The graphic must land on the word "[word]" at [time] in the cut, 0 to 3 frames before it, never after.
Animation system: [Remotion: only useCurrentFrame, interpolate and spring, no CSS transitions / HyperFrames: one paused GSAP timeline registered on window.__timelines under the composition id].
Every frame must be a pure function of time; no per-frame state.
Springs: damping ratio at least 1, no overshoot.
Add a frame counter in the top-left corner for review; I will ask you to remove it before export.
Render it, then open frames [0, 12, 24, 48] and the last frame and describe what you see before I watch it.
When I approve the clip, lay it onto the cut with the tested overlay command in SKILL.md (an overlay with alpha, or a full-frame insert), and show me stills before and after it.
```

## 7. Captions, burned last

```
Make captions for the cut with graphics, using scripts/captions.py and edit/cut_words.json.
Style: [--style phrase, 1 to 2 lines, mixed case / --style word, one word at a time]. Platform: [--platform reel / youtube].
Font: [font file], [size] px, [colour] on [plain / --box, a soft dark pill when the background is light].
Rules:
- Keep all text inside the safe zone. On 9:16 that is x 120 to 780 px and y 288 to 1,248 px on 1080x1920, and the script's default places the block low in it, about 60% down.
- Never over my face. One idea per caption. Never split a name across two captions.
- Reading speed at or under 180 words per minute and 20 characters per second.
- Every word visible at least 3 frames; a word with nothing after it holds at most 0.55 s.
- Use the corrected transcript. If it has not been read and fixed yet, stop and ask me first.
First write preview stills with --preview at these seconds: [the first caption, the longest caption, a caption over the lightest background, three more], with --label [v1] so versions do not overwrite. I will check my face and the captions at phone size. Do not burn the full video until I approve the stills.
Also write the .srt file for upload.
```

## 8. Loudness

```
Run scripts/loudness.py --target social on the captioned file: -14 LUFS integrated, true peak at or below -1 dBTP.
It measures the encoded file and falls back to gain plus a limiter if two-pass linear mode will not hold; tell me if that happened.
Do not add music, sound effects, noise reduction or compression unless I ask.
Report the measured loudness, true peak and LRA before and after.
```

## 9. Export

```
Export with scripts/export.py --preset [reel / youtube] (reel is 1080x1920 and covers Instagram, TikTok and Shorts; youtube is 1920x1080).
If my footage is a different shape from the preset, ask me whether to use --fit cover or --fit contain.
Then make a phone copy with --preset phone --max-mb [25].
```

## 10. QC, review and your own watch

```
Run scripts/qc.py on both files and show me each <video>.qc.json and the contact sheet.
Check that both files have the same duration and frame count, and that every approved graphic is still there at its approved length.
List what you could not check by machine, and remind me to watch both files start to finish with sound, once on a phone.
```

For a separate review, run this in a fresh session or a subagent that did not make the work.

```
You are reviewing a video you did not make. Be skeptical; the maker's notes are not evidence.
File: [edit/final.mp4]. Cut list: [edit/edl.json]. Words: [edit/cut_words.json]. Taste file: [taste.md].
Measure first, then look. Re-run every check in your own folder.
Criteria:
1. Cut: no clipped, doubled or restarted words at any join. Run the join check from reference/03-cut-list.md on every join.
2. Captions: every word right, within 2 frames of the voice, at least 3 frames each, inside the safe zone, readable at phone size, off the face in every still.
3. Motion: follows the token file, lands on the word, no text through text, no dead holds over about 18 frames (except reading time after a payoff), no bounce.
4. Taste: every rule in the taste file.
5. Delivery: scripts/qc.py passes.
Before trusting any detector, run it on [a known-bad earlier version] and confirm it finds the fault.
Export every frame from 10 before to 10 after each cut and transition, numbered by frame, and look at them at full size.
Run ffmpeg freezedetect with d=0.5 on the graphic stretches.
Write the result as: verdict (PASS / FIX with the number of blockers / FAIL); each blocker with seconds, frame, measurement, what the viewer sees, and the exact fix with a target value; then "Not checked" and "Not listened".
This is pass [1 / 2]. On pass 2, report only.
```

Giving notes yourself:

```
Notes on [file], by frame:
- Frame [84]: [the punch peaks late]. Move it [2] frames earlier.
- Frames [210 to 240]: [the caption covers my chin]. Move captions up [40] px during this zoom.
- [Second 12.4]: [I hear a click]. Check the join and fade it.
Add each note that is a general rule to my taste file, dated today, with what to do instead.
```

## 11. Learn a reference style

```
Here is a reference video I like: [file or link]. I want to learn from its [captions / pacing / transitions / type].
1. Run scene detection and list the cut times and the shot lengths.
2. Make 3x3 frame grids of the opening 3 seconds and of [the moment I like at mm:ss].
3. Break down the principles: type (size, weight, case, position), timing in frames, easing, transitions, how often something changes.
4. Write them as numbered rules with numbers, not adjectives.
Do not copy it into my video yet. I will choose which rules go into my taste file.
```
