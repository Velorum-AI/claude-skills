# 04. Audio

For a talking-head video the voice is the product. Three jobs: keep it clean, make the joins silent, and ship it at the right loudness. No music unless the user asks and supplies it.

## Order of work

1. Clean up the voice, if it needs it, before the cut list (pauses are easier to find in clean audio).
2. Cut (`cut.py` adds the join fades). The user watches the cut with sound.
3. Lay graphics and motion onto the cut, if any.
4. Burn the captions last, on top of everything.
5. Normalise loudness on the finished mix (`loudness.py --target social`).
6. Export, then measure again on the exported file (`qc.py`).

Loudness measured on a WAV before a later re-encode is not the loudness that ships. Always QC the file you will upload.

## Clean-up with free tools

Start by listening, or ask the user to. Most phone and lavalier recordings in a quiet room need nothing. Treat only what you can name: rumble, hiss, hum, clicks.

A gentle ffmpeg chain (our working default, tested on a phone recording):

```bash
ffmpeg -i edit/clip_proxy.mp4 -map 0:a:0 \
  -af "highpass=f=80,afftdn=nr=10:nf=-40:tn=1,adeclick" \
  -ar 48000 -c:a pcm_s16le edit/voice_clean.wav
```

- `highpass=f=80`: removes rumble and handling noise below the voice.
- `afftdn=nr=10:nf=-40:tn=1`: light broadband noise reduction that tracks the noise floor. Raise `nr` in small steps only if hiss is still audible; too much makes the voice watery.
- `adeclick`: removes small clicks.
- For mains hum, add a notch at 50 Hz (Europe, most of Asia and Africa) or 60 Hz (the Americas): `bandreject=f=50:w=4`.

Filter details are in the [ffmpeg filters documentation](https://ffmpeg.org/ffmpeg-filters.html). Put the clean voice back under the picture:

```bash
ffmpeg -i edit/clip_proxy.mp4 -i edit/voice_clean.wav -map 0:v -map 1:a \
  -c:v copy -c:a aac -b:a 192k -shortest edit/clip_clean.mp4
```

Then run `proxy.py --audio-only` on the clean file for a matching 16 kHz WAV.

Lessons that hold for any chain:
- Do one clean-up pass. Stacking denoise, then compression, then more processing raises room echo and breath noise.
- Do not low-pass a voice to hide hiss. It sounds muffled.
- Compare before and after on the same 10 seconds, on headphones and a phone speaker. If you cannot hear a clear win, keep the original.
- Paid clean-up services exist; they are optional. Nothing in this kit needs them.

## Joins without pops

`cut.py` fades every join in 12 ms and out 15 ms and cuts audio at the same frame-snapped times as the picture (our working defaults; see 03-cut-list.md). If you join audio any other way, add the fades yourself. A cut with no fade clicks whenever the waveform is not at zero.

## Loudness

```bash
python3 scripts/loudness.py edit/cut_captioned.mp4 --target social
```

Writes `cut_captioned_loud.mp4` (video stream copied, audio re-encoded) and `cut_captioned_loud.loudness.json` with before and after.

### Targets

| `--target` | Integrated | True peak | Source |
|---|---|---|---|
| `social` (default) | -14 LUFS | -1 dBTP | [Spotify loudness normalisation](https://support.spotify.com/us/artists/article/loudness-normalization/): "We adjust tracks to -14 dB LUFS" |
| `podcast` | -16 LUFS | -1 dBTP | [Apple Podcasts audio requirements](https://podcasters.apple.com/support/893-audio-requirements): about -16 LKFS, plus or minus 1 dB |
| `speech-stream` | -18 LUFS | -1 dBTP | [AES TD1008](https://aes.org/wp-content/uploads/2026/10/20210924_TD1008_v3.13.pdf), speech streaming |
| `broadcast` | -23 LUFS | -1 dBTP | [EBU R 128](https://tech.ebu.ch/docs/r/r128.pdf) |

Honest sourcing: YouTube, Instagram and TikTok do not publish a loudness target in any official page we found. A practitioner who measured YouTube in 2018 reports it only turns loud videos down, never quiet ones up ([Admiral Bumblebee](https://www.admiralbumblebee.com/mastering/2018/11/30/fast-cheap-easy-youtube)); this may have changed since. If it still holds, a quiet mix stays quiet. We use -14 LUFS and -1 dBTP for social video because it is the level Spotify normalises to, and in our tests it leaves voice clear on a phone speaker. Treat it as our working default, not a platform rule. Set your own with `--lufs` and `--tp`.

### How the script does it

1. **Measure** with ffmpeg `loudnorm` (pass 1).
2. **Apply** with the measured values, in linear mode (pass 2). Linear mode applies one gain to the whole file, so the dynamics of the voice do not change. The [ffmpeg docs](https://ffmpeg.org/ffmpeg-filters.html#loudnorm) note that loudnorm falls back to dynamic mode when linear gain would break the true-peak target, and its defaults are I -24, LRA 7, TP -2, so targets are always set explicitly.
3. **If ffmpeg falls back to dynamic mode**, the script switches to a plain gain plus a true-peak limiter instead, and repeats until the target is met within 0.5 LU and the true peak of the encoded file is under the ceiling (our working defaults).
4. **Measure again** on the encoded output and report before and after.

If it says it took more than 6 dB off the peaks, the source had sharp peaks (plosives, a laugh, a bumped mic). Listen to those moments for pumping or distortion.

It also compares the loudness range (LRA) before and after and warns when it dropped by more than 2 LU (our working default). In our test the limiter took about 6 dB off the peaks and LRA fell from 4.2 to 1.9 LU. A big drop means the limiter is squashing the voice: listen to the loudest moments on headphones. If they sound flat or pumpy, fix the peaks at the source (a gentler take, a de-plosive pass, or a lower `--lufs` such as -16) rather than limiting harder. The drop is saved as `lra_drop_lu` in the `.loudness.json`.

### Measure any file

```bash
ffmpeg -i final.mp4 -map 0:a:0 -af ebur128=peak=true -f null - 2>&1 | tail -12
```

Read `I:` (integrated, LUFS), `LRA:` and `Peak:` (true peak, dBFS). `qc.py` does this for you.

## Music and sound effects

Default: none. Music is optional; voice-only videos let the user add music in the app they post from, where licensed tracks are available. If they ask for music in the edit:
- they supply the track, and confirm they hold the rights;
- keep it at least 8 dB under every word, as [@ladprofit](https://x.com/ladprofit/status/2115450836398882941) does, and lower if the voice still fights it on a phone speaker;
- normalise the final mix, not the parts.
