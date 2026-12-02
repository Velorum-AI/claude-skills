# 03. The cut list

Contents: The format; Step 1: find the pauses from the audio; Step 2: draft the list; Several clips and pickups; Step 3: the editor's pass (Claude); Step 4: render once; Step 5: check the joins; Common problems.

The cut list (an EDL, edit decision list) says which stretches of the recording to keep. Everything else is cut. Build it as data, show it as text, render it once.

## The format

`edl.json`, with every time in **seconds of the source file**:

```json
{
  "source": "clip_proxy.mp4",
  "fps": 30,
  "pieces": [
    {"start": 0.58, "end": 14.381, "text": "what this piece says"},
    {"start": 19.611, "end": 24.21, "text": "the next kept piece"}
  ],
  "words": "clip_16k_words.json",
  "cuts_applied": [{"start": 14.381, "end": 19.611, "reason": "flag 2: retake"}],
  "flags": [{"id": 1, "type": "repeat", "start": 7.44, "end": 8.22, "cut": [7.39, 8.01], "confidence": "check"}],
  "flags_done": [{"id": 2, "type": "retake", "applied": true}],
  "generated": "1e5cb3f5a172"
}
```

A full example is in [templates/edl.json](../templates/edl.json). Rules:
- Times stay in source seconds. Never re-time the list to the cut; `cut.py` does the mapping.
- `source` and `words` are relative to the EDL file, so the folder can move. A piece can carry its own `source` and `words`; that is how one EDL cuts several clips (below).
- `flags` holds the open flags; `flags_done` the applied ones and the ones inside an applied cut.
- `generated` is a fingerprint of the pieces the script wrote. If you edit the pieces by hand, the next `suggest_edl.py` run sees it and refuses to overwrite the file unless you pass `--force`; copy the file first if you want to keep your edits. Editing by hand is fine; just do it last, or pass `--out` to a new name.
- The `text` of each piece is what the viewer will hear. Read the pieces top to bottom: that is the script of the cut.

## Step 1: find the pauses from the audio

```bash
python3 scripts/silences.py edit/clip_16k.wav
```

It measures loudness in 10 ms steps and calls a stretch silent when it is 22 dB below the speech level (the 90th percentile of the envelope), but never lower than the noise floor plus 6 dB and never above -20 dBFS. Pauses shorter than 0.12 s are ignored. These are our working defaults for one person talking to camera. At 30 dB below speech we found almost no pauses in a continuous talker.

Tuning:
- Too few pauses found: `--below 18`.
- Breaths or room noise counted as speech: check `noise_floor_db` in the output. A noisy room needs a cleaner recording or a gentle denoise first (04-audio.md).
- Clicks splitting a pause: raise `--bridge` (default 0.03 s).

Why not use word times: whisper's word ends are rough. A cut placed at a word end clips the last consonant or leaves a breath. A cut placed inside measured silence does not.

## Step 2: draft the list

```bash
python3 scripts/suggest_edl.py --words edit/clip_16k_words.json \
    --pauses edit/clip_16k_pauses.json --source edit/clip_proxy.mp4 --preset reel
```

What it does on its own (all listed in `cuts_applied`, all reversible):
- trims the dead air before the first word and after the last, keeping a short lead and tail;
- shortens each long pause to a target by type;
- drops an isolated "um", "uh" or "erm" when there is silence on both sides.

Pause targets (our working defaults):

| Pause type | After | `reel` | `talking-head` |
|---|---|---|---|
| phrase | a word mid-sentence | 0.18 s | 0.30 s |
| beat | a comma, colon, or a list word ("first", "then") | 0.30 s | 0.40 s |
| sentence | a full stop or question mark | 0.22 s | 0.50 s |
| lead before the first word | | 0.08 s | 0.12 s |
| tail after the last word | | 0.15 s | 0.25 s |

A pause is only touched when it is longer than its target by more than 0.06 s. Of the silence that stays, 55% sits after the previous word, so the tail of a word is never clipped. Sentence pauses on reels are short on purpose: a reel moves from line to line; a calm talking-head film lets a sentence land.

What it only **flags** (never cuts without a yes):
- **Retakes:** the same three to six words said again within 12 s. The suggestion keeps the last take, because people usually restart to fix something. Read both. Sometimes the first is better.
- **Repeated words:** "I I", "the the".
- **Hesitations:** a long pause right after a function word ("of", "the", "to"). It is left alone, because cutting it makes a jump in the middle of a phrase.
- **Soft fillers:** "basically", "actually", "kind of", "you know". Often they carry the speaker's voice. Ask.
- **Edges it could not place in silence:** marked "check by ear".

Apply the approved flags:

```bash
python3 scripts/suggest_edl.py ... --apply 2,5
```

Run it with the same `--words`, `--pauses` and `--source` as the draft. It checks every id (an unknown id is an error, not a silent skip), merges cuts that touch or overlap into one with both reasons, moves flags that now sit inside a cut to `flags_done`, and lists what is still open. The summary line gives the new length.

Other switches: `--keep-fillers`, `--keep-pauses` (only trim head and tail), `--window 20` for retakes further apart.

## Several clips and pickups

When the speaker recorded more than one file (a second take, a pickup line recorded later), keep each clip's work separate until the join:

1. Proxy, transcribe and review each clip (02-transcribe.md).
2. Build and approve an EDL per clip, each with its own name:
   ```bash
   python3 scripts/suggest_edl.py --words edit/main_16k_words.json --pauses edit/main_16k_pauses.json \
       --source edit/main_proxy.mp4 --preset reel --out edit/edl_main.json
   python3 scripts/suggest_edl.py --words edit/pickup_16k_words.json --pauses edit/pickup_16k_pauses.json \
       --source edit/pickup_proxy.mp4 --preset reel --out edit/edl_pickup.json
   ```
3. Join them in playing order. Every piece keeps its own source and words file:
   ```bash
   python3 scripts/suggest_edl.py --join edit/edl_main.json edit/edl_pickup.json --out edit/edl.json
   ```
4. Cut once: `python3 scripts/cut.py edit/edl.json`. `cut_words.json` covers every clip.

To put a pickup in the middle (it replaces a flubbed line), cut the flubbed line out of the main EDL (apply its flag, or end a piece before it), join, then move the pickup piece in the joined `edl.json` by hand to where the line was. Pieces play in the order they are listed. Re-joining later would undo that move, so the guard above stops it unless you pass `--force`.

Rules for mixing clips:
- They must share a frame rate; `cut.py` stops if they do not. Make the proxies with the same `--fps`.
- A clip of a different size is scaled and padded to the first clip's size; check the stills.
- Match the voice: the same mic and room, or the pickup will sound different. Run `loudness.py` on the joined cut, never on the parts.
- Ask before using a pickup that changes what the main take said.

In our test, a 25.3 s main clip with 2 of 3 flags applied (18.4 s) plus a 2.4 s piece of a 4.6 s pickup joined into 3 pieces and 20.76 s, cut in one pass with the frame count matching the plan.

## Step 3: the editor's pass (Claude)

The script finds candidates. Judgement is yours:

1. **Meaning first.** Read the words on both sides of every cut. A cut must not change what the speaker meant, join two half-sentences into a new claim, or drop a "not".
2. **Pick clean takes.** For each retake, compare the takes for stumbles, energy and completeness. When in doubt, ask.
3. **False starts.** A sentence that starts, stops and restarts: cut from the first word of the false start to the first word of the restart, inside pauses.
4. **Claims.** Flag every number, name and superlative ("first", "best", "only", "most"). Ask whether it is checked. Cut a line that is not true rather than offer it.
5. **Length goal.** If the clean cut is still too long, propose whole sentences to drop, in order of least loss. Never speed up the voice.
6. **Show the list.** Present the pieces as text with timestamps, the cuts with reasons and seconds saved, and the length before and after. Wait for a yes.

## Step 4: render once

```bash
python3 scripts/cut.py edit/edl.json
```

The words file comes from the EDL (`words`, or each piece's own). `--words` overrides it for a single-clip EDL.

How it renders without pops or drift:
- **One pass.** Every kept piece is a trim and atrim pair in a single ffmpeg filtergraph, joined with the concat filter. Cutting pieces into separate files and joining them with the concat demuxer drifted the picture one to three frames behind the voice over a few joins in our tests, and every AAC piece adds its own priming silence.
- **Frame snapping.** Each boundary snaps once to the nearest source frame. Audio is cut at the same snapped times, so sound and picture stay locked.
- **Merging.** Pieces that touch after snapping are merged, so there is no fade notch inside a word.
- **Fades.** 12 ms fade in and 15 ms fade out at every join (our working default). Long enough to stop clicks, too short to hear.

Outputs: `cut.mp4`, `cut.json` (each piece with snapped source and output times and frame numbers) and `cut_words.json` (the words remapped into cut seconds, for captions). The script checks the rendered frame count against the plan and stops if they differ.

Useful options: `--dry-run` writes the filtergraph, `cut.json` and `cut_words.json` without rendering (use it after a word fix), `--source original.mov` renders a single-clip list from the full-quality original, `--crf 16` for a higher-quality master.

## Step 5: check the joins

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

Also make a frame strip across a join (08-qc.md) to catch a jump in head position. A jump cut on a locked-off talking head is normal; a flash frame is not.

Gate 1b: the user watches the cut with sound before graphics or captions go on.

## Common problems

| Problem | Fix |
|---|---|
| Last consonant clipped ("tes" for "test") | the cut is at a word end, not in silence; re-run `silences.py`, or extend the piece end by 0.05 s |
| A breath right after a cut | the kept silence is all after the cut; lower the pause target or cut a little later |
| Click at a join | the fades are missing (render with `cut.py`, not by hand) or a cut sits inside speech |
| Rhythm feels rushed | switch to `--preset talking-head`, or add 0.1 s to sentence pauses by hand |
| Picture drifts from the voice | the source is VFR; cut the proxy, not the original, or make a CFR proxy first |
