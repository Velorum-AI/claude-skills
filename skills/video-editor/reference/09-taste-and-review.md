# 09 Taste and review: guiding Claude on visual work

How to get work that looks like yours instead of like everyone else's, and how to check it before a person sees it. Read this before any visual choice and before calling a video done. "Our working default" marks a studio habit, not a published figure.

## Contents

- Why this matters
1. Numbers, not adjectives
2. A token file for motion values
3. References broken into frames
4. Five different versions
5. Stills before motion
6. Numbered frame review
7. Dead holds and frozen frames
8. A separate reviewer with written criteria
9. A taste file
10. A human watch with sound
11. Keep state on disk

## Why this matters

Anthropic's prompting guide says that without guidance, models can fall back to generic patterns that users call the "AI slop" look ([prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)). [@0xCarnagee](https://x.com/0xCarnagee/status/2104586920361590907) says the same about video: a vague prompt gets the video everyone else got. Anthropic's frontend design write-up gives the method in one line: find the defaults the model falls back to, give concrete alternatives, and package them as a skill ([Anthropic](https://claude.com/resources/articles/improving-frontend-design-through-skills)). This file is that method for video.

## 1. Numbers, not adjectives

Adjectives are where the defaults live ([@0xclayo](https://x.com/0xclayo/status/2111079749342675440)). Every visual instruction to Claude states a number, a curve or a named reference.

| Instead of | Write |
|---|---|
| smooth | ease-out `cubic-bezier(0, 0, 0.2, 1)` over 12 frames at 30 fps |
| fast exit | 7 frames, ease-in `cubic-bezier(0.4, 0, 1, 1)` |
| no bounce | spring damping ratio at least 1 (Remotion: `damping: 200`) |
| subtle zoom | scale 1.00 to 1.06 over 90 frames, ease-in-out |
| big caption | 108 px Inter Tight 800, centre y 760 on 1080x1920 |
| staggered words | words 3 frames apart |
| clean layout | all text inside x 120 to 780 px and y 288 to 1,248 px on 1080x1920 |

The values are examples. Motion numbers with sources are in `reference/06-motion.md`.

Also from Anthropic's guide ([prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)):
- **Give the reason.** Claude generalises from the reason behind a rule. "Exits are shorter because the viewer has already read the card" teaches more than "exits 7 frames".
- **Say what to do.** "Ease out over 18 frames" beats "no bouncy motion".
- **Show an example.** Examples steer style more reliably than descriptions.

## 2. A token file for motion values

Keep every motion and type value in one file and tell Claude to use only those names. [@flxrnc](https://x.com/flxrnc/status/2105311836190978392) hands over the file with one line: use only these tokens, no inline numbers.

Example `motion-tokens.json` (values are a starting point; the sources are in `06-motion.md`):

```json
{
  "fps": 30,
  "ease": {
    "enter": [0, 0, 0.2, 1],
    "exit": [0.4, 0, 1, 1],
    "move": [0.4, 0, 0.2, 1]
  },
  "duration_frames": {
    "ui_enter": 9,
    "ui_exit": 6,
    "hero_enter": 21,
    "hero_exit": 12,
    "caption_fade": 2
  },
  "stagger_frames": { "letters": 1, "words": 3 },
  "spring": { "damping": 200, "stiffness": 100, "mass": 1 },
  "scale_from": 0.94,
  "safe_9x16_px": { "x_min": 120, "x_max": 780, "y_min": 288, "y_max": 1248 }
}
```

Tell Claude: "Use only the values in motion-tokens.json. If you need a value that is not there, ask me and add it to the file."

## 3. References broken into frames

A reference is a spec, not a mood. For each one, name what to copy: the type, the cut timing, the transition, the pacing.

- **Send stills, not GIFs.** Claude uses only the first frame of an animated image ([vision docs](https://platform.claude.com/docs/en/build-with-claude/vision)). Anthropic notes Claude can analyse video once it is broken into frames ([prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)).
- **Make a frame grid.** [@0xMovez](https://x.com/0xMovez/status/2118736658006769893) cuts every reference into a 3x3 grid. For a clip of D seconds, sample 9 frames evenly into one image:

  ```
  ffmpeg -i ref.mp4 -vf "fps=9/D,scale=480:-2,tile=3x3" -frames:v 1 ref_grid.png
  ```

  Replace D with the clip length in seconds. For a single transition, take every frame instead: `-vf "trim=start_frame=N:end_frame=N+9,scale=480:-2,tile=3x3"`.
- **Find the cuts.** [@PrajwalTomar_](https://x.com/PrajwalTomar_/status/2114696125295051005) ran scene detection on his editor's reels and had Claude write down what the editor does. With ffmpeg:

  ```
  ffmpeg -i ref.mp4 -vf "select='gt(scene,0.3)',showinfo" -f null - 2>&1 | grep pts_time
  ```

  The times between cuts are the reference's pacing.
- **Breakdown before rebuild.** [@motion_conquest](https://x.com/motion_conquest/status/2104337344136695906) sends videos he likes and asks Claude to break down the principles before recreating them, to move the model off what it was trained on and toward what you like.
- **Keep images readable.** At most 3,000 px on the longest side when you send more than 20 images; crops smaller than 200 px are where Claude makes mistakes ([vision docs](https://platform.claude.com/docs/en/build-with-claude/vision)).

## 4. Five different versions

One draft is one guess. For every new visual moment (a title, a stat, a UI beat, a transition), ask for five versions before building any of them (our working default).

- The five must differ in idea: layout, shape, what moves. Not one design with five colour finishes.
- Quick test: overlay the five stills (or their alpha masks). If two share most of their shape, replace one.
- You pick one, or say "none of these" with a suggestion. "None of these" means five fresh directions built from your suggestion, not tweaks of the rejected ones.
- Anthropic's design harness ran 5 to 15 rounds, and each pushed the work toward something more distinctive ([harness design](https://www.anthropic.com/research/harness-design-long-running-apps)).

## 5. Stills before motion

Three gates, each approved by a person (our working default):

1. **Stills.** Five stills per moment, at final size, on your real footage, with captions and layout as they will appear, showing the landed state, not a mid-transition frame. A graphic on an empty background is not a frame of your video.
2. **Motion.** The picked still is built as a short standalone clip and approved on its own.
3. **Stitch.** Only approved clips go into the film, and they play exactly as approved. If anything approved gets shorter or drops out, say so with the seconds and the reason.

A rejected still costs seconds. A rejected render costs minutes. And stills are what Claude can actually review.

## 6. Numbered frame review

- **Look before changing.** Make Claude render, open named frames and describe what it sees before it edits code. [@flxrnc](https://x.com/flxrnc/status/2105311836190978392) uses frames 0, 24 and 48 as the example.
- **Notes by frame number.** "The punch at frame 84 peaks late, move it 2 frames earlier" ([@flxrnc](https://x.com/flxrnc/status/2105311836190978392)). Build a frame counter in a corner of the preview and a pause key so you can name frames; remove the counter before export.
- **Frames around every event.** Export every frame from 10 before to 10 after each cut, slide or transition, numbered by their real frame index (our working default):

  ```
  ffmpeg -i cut.mp4 -vf "trim=start_frame=N-10:end_frame=N+11,setpts=PTS-STARTPTS" -fps_mode passthrough -start_number N-10 strip_%05d.png
  ```

  Replace N-10 and N+11 with numbers. Check: text through text, a black frame, a card snapping out in 2 or 3 frames while the rest eases, a graphic arriving before the slide lands.
- **Crop the problem at full size.** Giving Claude a zoomed region improves image judgements ([prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)). Crop the caption, or the face at a cut, at 1:1.
- **Phone size.** Look at stills at phone size: is every word readable and does your face stay in frame ([@notmissing_](https://x.com/notmissing_/status/2116456809993257132))?
- **Opus 5.5** is better at layouts where meaning depends on position and at spotting what changed between two versions of a picture ([prompting Opus 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5)). Send before and after stills side by side and ask what changed.

## 7. Dead holds and frozen frames

ffmpeg's `freezedetect` prints `freeze_start` and `freeze_end` for every stretch where nothing changes ([@flxrnc](https://x.com/flxrnc/status/2120207374250049675) uses 0.5 s):

```
ffmpeg -i final.mp4 -vf freezedetect=d=0.5 -map 0:v:0 -f null - 2>&1 | grep freeze_
```

A talking head is rarely frozen, so look at the graphic stretches. Our working default: a graphic with almost no change for more than about 18 frames is dead, except 0.8 to 0.9 s of reading time right after a payoff lands. `scripts/qc.py` runs black and freeze detection for you.

## 8. A separate reviewer with written criteria

Agents reliably skew positive when grading their own work, and separating the maker from the judge is a strong lever ([Anthropic, harness design](https://www.anthropic.com/research/harness-design-long-running-apps)).

- **Use a fresh session or subagent** that did not make the work.
- **Write the criteria first.** "Is it beautiful" cannot be graded; "does it follow our principles" can ([harness design](https://www.anthropic.com/research/harness-design-long-running-apps)). Four or five named criteria, given to both maker and reviewer. Anthropic used design quality, originality, craft and functionality. For video, a good set is:
  1. Cut: no clipped words, no doubled words, no restarts, joins clean.
  2. Captions: every word right, within 2 frames of the voice, at least 3 frames each, inside the safe zone, readable at phone size.
  3. Motion: follows the token file, lands on the word, no text through text, no dead holds, no bounce unless asked.
  4. Taste: follows every rule in the taste file.
  5. Delivery: `qc.py` passes.
- **Calibrate with examples.** Anthropic calibrated its evaluator with few-shot examples and detailed score breakdowns. Show the reviewer one past render you approved and one you rejected, with why.
- **Measure first, then look.** The reviewer re-runs the checks in its own folder and never trusts the maker's notes (our working default).
- **Test the detector.** Run each check on a known-bad version first. If it finds nothing there, the check is broken (our working default).
- **Cap it.** Two passes per version: pass 1 the maker fixes everything, pass 2 report only. Then it goes to the person with the list of what is still wrong and what was not checked (our working default).
- **Report format.** Verdict (PASS, FIX with the number of blockers, or FAIL). For each blocker: where (seconds and frame), the measurement, what the viewer sees, and the exact fix with a target value. Then "Not checked" and "Not listened" lists.

## 9. A taste file

One file of what you love and hate, in your own words, dated. Claude reads it at the start of every session. A template is in `templates/taste.md`.

- Red lines at the top: the few rules never to break.
- Each entry is dated. The newest note wins where two conflict.
- Every "never" comes with an "instead": "Never cover my face with text. Instead: captions low in the safe zone, below my chin."
- Write the note the moment you give it, not at the end of the session.
- Every note becomes a rule; [@ladprofit](https://x.com/ladprofit/status/2115450836398882941) calls this a loop that teaches the agent your taste one note at a time.
- Write only rules you mean. Delete rules you no longer believe.

Taste itself is learnable ([Paul Graham](https://paulgraham.com/taste.html)). Collect people whose work you respect, ask why something feels good instead of stopping at "I like it", and get feedback while you practise ([Emil Kowalski, developing taste](https://emilkowal.ski/ui/developing-taste)). Early on your taste will be ahead of your skill; the way through is volume ([Ira Glass, via James Clear](https://jamesclear.com/ira-glass-failure)).

## 10. A human watch with sound

Claude reviews stills, not playback. When [@PrajwalTomar_](https://x.com/PrajwalTomar_/status/2114696125295051005) asked, it told him it had only checked still frames and he should watch the reel with sound.

No agent signs off a check done by ear (our working default). Before calling a video done, ask the person to watch it start to finish:
- once on a laptop with headphones, once on a phone speaker;
- listening for doubled words, chopped first words, clicks at joins, hiss, level jumps, and any sound effect louder than the voice;
- watching that lips match the voice and captions match the words.

List the by-ear items as "not listened" until the person confirms them.

## 11. Keep state on disk

Long edits outlive one session. Keep a short progress file and a checklist Claude updates ([prompting Opus 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5)), work on one piece at a time ([Anthropic, long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)), and commit to git so a bad change can be rolled back ([prompting best practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)).
