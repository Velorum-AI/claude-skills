# 02. Ingest and transcribe

The transcript is the spine of the edit. Every cut, caption and check is placed by word times. Get it right once and the rest follows.

## Make a proxy first

```bash
python3 scripts/proxy.py path/to/clip.mov
```

Writes, into `edit/` next to the clip:
- `clip_proxy.mp4`: h264, long side 1920 px, constant frame rate at the nearest standard rate, AAC 48 kHz, streams starting at zero, faststart.
- `clip_16k.wav`: 16 kHz mono PCM, the format whisper reads.

Why a proxy:
- **Speed.** 4K and 8K HEVC from phones and cameras decode slowly. Every later step reads the proxy instead.
- **Constant frame rate.** Phones often record variable frame rate. Cuts placed in seconds land on the wrong frame on VFR files. The proxy is forced to CFR and the script tells you when the source was VFR.
- **Aligned streams.** Camera files can start audio and video at different times. The proxy starts both at zero. A gap of about 21 ms after encoding is normal AAC priming that players hide; the script only warns above 0.05 s (our working default).
- **Rotation.** Phone files store rotation as metadata. The proxy bakes it in, so width and height are what you see.

Options: `--long-side 1280` for a lighter proxy, `--fps 30` to force a rate, `--start 0 --duration 60` for a test slice, `--audio-only` to make only the WAV.

The final render can come from the proxy (fine for social video) or from the original: `cut.py --source path/to/original.mov` applies the same cut list to the full-quality file.

## Transcribe with word timestamps

```bash
python3 scripts/transcribe.py edit/clip_16k.wav --prompt "Ada Lovelace, Postgres, Kubernetes"
```

Writes `clip_16k_words.json` (one entry per word with start and end in seconds, and the engine's probability `p`), `clip_16k_words.srt` and `clip_16k_words.txt` (readable, with a time at the start of each line, and `(?)` after every word under 0.5 probability; our working default).

Engines, picked automatically or with `--engine`:
- **whisper.cpp** (`whisper-cli`): local, free. Run as one normal pass with full JSON output and DTW token timestamps. Tokens are joined into words.
- **faster-whisper**: a Python package. Run with word timestamps and voice activity detection on. Default model `small.en` (`--model medium.en` for more accuracy, slower).

### What the script does about known whisper problems

These are lessons from editing real footage, kept as rules:

1. **Do not use whisper.cpp word mode (`-ml 1`).** In our tests it dropped speech and invented lines such as "Thanks for watching". One normal pass, then split tokens into words, was both more accurate and better timed.
2. **Do not split long audio into chunks for transcription.** Chunk edges cut words and the times clamp to the chunk. Transcribe the whole WAV.
3. **DTW times run late.** whisper.cpp's DTW stamps a word about 0.16 to 0.19 s after the voice starts (our measurement on talking-head footage). The script subtracts 0.16 s. Flash attention must be off (`-nfa`) or DTW times come back empty.
4. **Word ends are not cut points.** Whisper's word end times are rough. Cut inside measured silence (`silences.py`), never at a word end.
5. **Names come out wrong.** Pass the names, products and jargon the speaker uses with `--prompt "Name, Name, Term"`. Then read the transcript and fix what is still wrong. A long prompt can make whisper skip most of the speech; if the result has fewer than 0.6 words per second of audio (our working default), the script says so and runs again without the prompt.
6. **Common words come out wrong too, and confidently.** In our test a common three-word phrase came out as "turn extra output" from whisper.cpp and "10-inch up" from faster-whisper. Nothing later catches it: the wrong words go straight into the captions. So the review below is a required step.

## Review the transcript (required)

```bash
python3 scripts/review_transcript.py edit/clip_16k_words.json
```

Writes `clip_16k_words_review.txt` and `.json`: every word under `--threshold` (default 0.5, our working default) with its time and the words around it.

Low probability catches only some mishearings; whisper is often sure of a wrong word. For anything that will be published, make a second transcript and diff them: the other engine, or another model. A bigger model is best; if you only have a smaller one, diff against it anyway, since it is the disagreements you want, not a better transcript. Where two transcribers disagree, at least one is wrong:

```bash
python3 scripts/transcribe.py edit/clip_16k.wav --engine faster-whisper --out edit/clip_fw_words.json
python3 scripts/review_transcript.py edit/clip_16k_words.json --other edit/clip_fw_words.json
```

In our test the diff listed 9 places, including the misheard phrase above, where the two engines heard different words. Settle each item from the sentence; ask the user about any you cannot settle (they can listen at the listed time). The second transcript is only for comparison: keep the first one as the timing source.

### Fixing words

Never edit times by hand. Fix text with `--fix` on the words file. It does not transcribe again; it rewrites the `.json`, `.srt` and `.txt` in place:

```bash
python3 scripts/transcribe.py edit/clip_16k_words.json --fix "wrong phrase=right phrase,kubernetties=Kubernetes"
```

A fix can be one word or a run of words, on either side: the first pair above replaces two heard words with two new ones, and the new words share the old words' time span, split by length. Add `@` and a time to fix one occurrence only: `"post@12.3=Postgres"`. For many fixes, put them in a JSON file and pass its path:

```json
{"kubernetties": "Kubernetes", "post@12.3": "Postgres", "pipe line": "pipeline"}
```

The script says how many places it changed; zero means the pattern did not match (check spelling and punctuation in the `.txt`). Fixed words are marked so the review does not list them again. You can also pass `--fix` on the first run with the WAV.

## Long files

- Make the proxy once; transcribe the 16 kHz WAV, which is small even for an hour of speech.
- For a recording longer than about 30 minutes, transcribe in the background and read the `.txt` while it finishes (our working default).
- If the speaker recorded in several files (a main take and pickups), transcribe and review each one with its own `--out`, then build one EDL per clip and join them (03-cut-list.md, "Several clips and pickups").

## After the cut: words for captions

Caption times must follow the cut, not the raw recording. `cut.py` writes `cut_words.json` with every kept word moved to its time in the cut, using the words file each EDL piece names. For short reels this is all you need. If you fix words after cutting, run `cut.py edit/edl.json --dry-run` so `cut_words.json` picks up the fix without rendering the video again.

On a long cut, if captions drift by more than a frame or two, transcribe each kept piece on its own:

```bash
python3 scripts/transcribe.py edit/cut.mp4 --pieces edit/cut.json --out edit/cut_words.json
```

Each piece is padded with 0.4 s of silence (our working default), transcribed alone, and its offset added back.

## Checking a join without ears

A bad join can drop or double a word. The one method is "The join check" in 03-cut-list.md (a 3-second slice centred on each join, transcribed alone and compared with `cut_words.json`, with a wider 8-second slice to tell a whisper artefact from a real fault).
