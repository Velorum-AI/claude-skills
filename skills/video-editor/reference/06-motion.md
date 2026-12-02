# 06 Motion: framework choice, principles in numbers, effects, render recipes

Read this before building any graphic, caption animation or transition. Every number links to its source. "Our working default" marks a studio habit, not a published figure. Facts checked 2026-11-22.

Where this sits in the edit: graphics go onto the finished cut, after you have watched the cut with sound, and before captions, which are burned last on top of everything.

## Contents

1. Decision tree
2. Licences you must know
3. Install and first render (HyperFrames, Remotion, three.js, Manim, ffmpeg only)
4. The render pattern: every frame is a pure function of time
5. Motion principles in numbers
6. Effects catalogue
7. Render recipes per path

## 1. Decision tree

Answer the questions in order. Stop at the first yes.

1. **Is the edit only cuts, reframes, a fixed caption style, a logo PNG, or audio work?**
   Use **ffmpeg only**. No browser, no Node, deterministic and fast. Licence: [LGPL 2.1+, GPL 2+ if built with --enable-gpl](https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md). Note that some ffmpeg builds have no libass and no drawtext; `scripts/check_setup.py` tells you, and `scripts/captions.py` falls back to PNG overlays.
2. **Does the video explain maths, equations or graphs?**
   Use **Manim** (Community Edition, MIT). `manim -pql main.py CreateCircle` renders an MP4 ([Manim quickstart](https://docs.manim.community/en/stable/tutorials/quickstart.html)). Not for captions over a talking head.
3. **Is the shot a 3D object: a product hero, a logo reveal, a camera move through depth?**
   Use **three.js** inside a frame-driven renderer: Remotion with [@remotion/three](https://www.remotion.dev/docs/three) and `<ThreeCanvas>`, or a HyperFrames 3D block from its registry ([HyperFrames README](https://github.com/heygen-com/hyperframes)). three.js and React Three Fiber are MIT, but Remotion's licence applies when you render through Remotion. Budget extra rounds: lighting, scale and 3D camera moves are where agents most often fail ([@motion_conquest](https://x.com/motion_conquest/status/2104337344136695906)).
4. **Do you or your team already write React, or do you want the older, larger ecosystem (captions helper, transitions, charts, Lottie, 3D)?**
   Use **Remotion**, after you check the licence (section 2).
5. **Everything else** (word captions, kinetic type, titles, overlays, charts, rebuilt UI, and anything that already exists as a web page):
   Use **HyperFrames**. Apache 2.0 "with no per-render fees or commercial-use thresholds" ([README](https://github.com/heygen-com/hyperframes)). Plain HTML, CSS and JavaScript, so you do not need React.

You can mix paths. ffmpeg does the cut and audio in every path. The motion framework renders only the graphics, which ffmpeg then lays over or between the footage.

**Skip for most creators:** Motion Canvas (editor-centric rendering, last release 2024-12-14) and Revideo (small community, no agent tooling found). Both are MIT. See [Motion Canvas](https://motioncanvas.io/) and [Revideo](https://github.com/midrender/revideo) if you need them.

## 2. Licences you must know

| Tool | Licence | Cost |
|---|---|---|
| ffmpeg | [LGPL 2.1+ (GPL optional)](https://github.com/FFmpeg/FFmpeg/blob/master/LICENSE.md) | Free |
| HyperFrames | [Apache 2.0](https://github.com/heygen-com/hyperframes) | Free, no per-render fees or headcount threshold. The Studio app's Pro plan is $25 a month and HeyGen media generation is paid ([README](https://github.com/heygen-com/hyperframes), checked 2026-11-22) |
| Remotion | [Remotion License](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md), source-available | Free if you are an individual, a for-profit organisation with up to 3 employees, a non-profit, or evaluating it without commercial use. Otherwise a Company License is required: Creators $25/mo per seat, Automators $0.01 per render with a $100/mo minimum, Enterprise from $500/mo ([pricing](https://www.remotion.dev/pricing)). Edge cases such as contractors and agencies: read the [licence FAQ](https://www.remotion.dev/docs/license/faq) |
| three.js, React Three Fiber | MIT | Free |
| GSAP | [Webflow standard licence](https://gsap.com/licensing/) | Free, including commercial use and the former members-only plugins. Check the Prohibited Uses list before you ship a tool that competes with Webflow |
| Manim, Motion Canvas, Revideo | MIT | Free |

Remotion's official [Agent Skills](https://github.com/remotion-dev/skills) repo has no licence file. Link to it; do not copy from it.

## 3. Install and first render

Commands below are the ones the vendors publish. Check each tool's `--help` for flags, because both projects move fast (HyperFrames is pre-1.0 and released v0.9.81 on 2026-11-22).

### HyperFrames

Requirements: Node.js 22 or newer, and FFmpeg ([README](https://github.com/heygen-com/hyperframes)). On Linux, distro Node packages can be older; install Node 22 from NodeSource or with nvm. Check with `node --version`.

```
npx hyperframes init                                  # create a project (asks questions)
npx hyperframes init --non-interactive --skip-skills  # same, when Claude runs it from a script
npx hyperframes preview                               # live preview in the browser
npx hyperframes lint                                  # check the composition before rendering
npx hyperframes render --output final.mp4             # headless render to MP4
npx hyperframes render --quality draft --output review.mp4   # faster review render
npx hyperframes render --format webm --output overlay.webm   # transparent overlay
```

Without `--output`, the render goes under `renders/`. Other formats: `--format mov` for a ProRes 4444 editing file, `--format png-sequence` for RGBA frames. The frame rate comes from the composition's `data-fps`, else 30; override with `--fps` ([rendering guide](https://hyperframes.heygen.com/guides/rendering.md)). Use `--skip-skills` only when you install the skills separately, as below.

Give Claude the official skills, either way:

```
npx skills add heygen-com/hyperframes
claude plugin install hyperframes@hyperframes
```

The skills include `/hyperframes`, `/hyperframes-cli`, `/hyperframes-registry` (about 450 ready-made blocks installed as editable source) and others ([README](https://github.com/heygen-com/hyperframes)). An MCP connector is listed in Claude's connector directory. The docs index for LLMs is at [hyperframes.heygen.com/llms.txt](https://hyperframes.heygen.com/llms.txt). Renders run locally, with `hyperframes cloud render`, or on your own AWS Lambda.

How it renders: "The renderer seeks each frame in headless Chrome and encodes the result with FFmpeg, so the same input produces the same video" ([README](https://github.com/heygen-com/hyperframes)). You do not write a seek function yourself. A composition is an HTML page whose root carries `data-composition-id`, `data-duration`, `data-width` and `data-height`; you build a GSAP timeline with `{ paused: true }` and register it on `window.__timelines` under the composition id, and the framework seeks that timeline frame by frame ([GSAP guide](https://hyperframes.heygen.com/guides/gsap-animation)). Never play media from your own scripts, and do not nest sub-timelines into the root by hand; the framework owns playback. CSS, WAAPI, Lottie and three.js animation are also supported. [@liu8in](https://x.com/liu8in/status/2044827628700684463), who leads the project, lists CSS animations, GSAP timelines, Lottie, three.js, D3 and Google Fonts. For GSAP, add the official [GSAP AI skills](https://github.com/greensock/gsap-skills) (MIT).

### Remotion

From Remotion's page for coding agents ([remotion.dev/docs/ai/coding-agents](https://www.remotion.dev/docs/ai/coding-agents)):

```
npx create-video --yes --blank my-video
cd my-video
npx remotion skills add
```

Then start Claude Code inside that folder. There is also a Claude Code plugin: run `claude plugin marketplace add remotion-dev/claude-code-plugin`, then `claude plugin install remotion@remotion` ([Remotion's plugin page](https://www.remotion.dev/docs/ai/claude-code-plugin)). The skills can also be added with `npx skills add remotion-dev/skills` ([skills repo](https://github.com/remotion-dev/skills)).

Render from the CLI ([remotion render](https://www.remotion.dev/docs/cli/render)):

```
npx remotion render <entry-point> <composition-id> <output-location>
```

For example `npx remotion render src/index.ts Title out/title.mp4`, where `Title` is the `id` of a `<Composition>`. The entry point can be left out if your project uses the default. Rendering runs frame by frame in headless Chromium, so long 4K renders are slow on a laptop.

Our working defaults for Remotion renders that ship:
- Render at concurrency 1, then scan every frame. Concurrency 2 dropped single frames at random in our tests (our measurement).
- For overlays with transparency, render PNG frames with alpha. ProRes 4444 lost the alpha in the studio's tests.
- Then pack the frames into one WebM with alpha for the overlay command in `SKILL.md`: `ffmpeg -framerate 30 -i out/frame-%04d.png -c:v libvpx-vp9 -pix_fmt yuva420p -auto-alt-ref 0 edit/graphic.webm` (set `-framerate` to your composition's fps and the pattern to your frame names).
- Pass a fixed bundle output folder, or each render leaves about 40 MB in temp.
- For WebGL and three.js, set the GL renderer to `angle` ([Remotion three.js docs](https://www.remotion.dev/docs/three)).
- Test time ranges on integer frames, not on `frame / fps` floats.

### three.js inside Remotion

Add the `@remotion/three` package and wrap the scene in `<ThreeCanvas>`; Remotion hooks then drive it frame by frame ([docs](https://www.remotion.dev/docs/three)). There is also `<ThreeWebGPUCanvas>`. "Three.JS does not render with the default OpenGL renderer - we recommend to set it to angle" ([docs](https://www.remotion.dev/docs/three)). Screen-recording a live three.js page is quick but not frame-accurate.

### Manim

```
manim -pql main.py CreateCircle
```

Renders an MP4 at low quality for a fast check ([quickstart](https://docs.manim.community/en/stable/tutorials/quickstart.html)). It needs ffmpeg; equations also need LaTeX. Community skills: [manim_skill](https://github.com/adithya-s-k/manim_skill) (MIT).

### ffmpeg only

No install beyond ffmpeg. See `reference/03-cut-list.md`, `04-audio.md`, `05-captions.md` and `07-export.md` for the commands.

## 4. The render pattern: every frame is a pure function of time

This is the one rule every path shares.

- **Compute every value from the frame number or the time.** Position, opacity, scale, the visible word: all `f(t)`. [@0xCarnagee](https://x.com/0xCarnagee/status/2104586920361590907) states it as the rule. Each path exposes time differently:
  - **Remotion:** read the frame with `useCurrentFrame()` and derive everything from it with `interpolate` and `spring`.
  - **HyperFrames:** build one paused GSAP timeline per composition and register it on `window.__timelines`; the renderer seeks it ([GSAP guide](https://hyperframes.heygen.com/guides/gsap-animation)). You do not write `seek(t)`.
  - **Your own HTML capture, without a framework:** [@0xclayo](https://x.com/0xclayo/status/2111079749342675440) describes the usual shape: one HTML file with a `seek(t)` function that paints the exact frame for time t, a headless browser screenshot per frame, and ffmpeg to stitch.
- **Never keep per-frame state.** A spring that adds velocity every frame lands differently when the renderer jumps straight to frame 300, as [@flxrnc](https://x.com/flxrnc/status/2120207374250049675) points out. Renderers seek, and some render frames out of order or in parallel.
- **One animation system per scene.** In Remotion use only `useCurrentFrame`, `interpolate` and `spring`, and no CSS transitions. In HTML use one GSAP timeline ([@rryssf](https://x.com/rryssf/status/2109336862099911149)). CSS transitions and timers run on the wall clock, not on the render clock.
- **Anchor to words.** Cue times come from the transcript, in cut seconds; nothing hardcoded. [@notmissing_](https://x.com/notmissing_/status/2116456809993257132) times edits from the transcript the same way.
- **Map played clips with integer frame indices.** Never `round()` a scaled float time and never use a fractional playback rate (our working default).
- **Await fonts.** Wait for `document.fonts.load` before the first frame, and never name a font family after a CSS generic such as "Serif" (our working default).

A minimal HyperFrames composition (adapted from the [GSAP guide](https://hyperframes.heygen.com/guides/gsap-animation)):

```html
<div id="root" data-composition-id="title" data-start="0" data-duration="3"
     data-width="1080" data-height="1920">
  <h1 id="headline" class="clip" data-start="0" data-duration="3" data-track-index="0">
    Five rules for calm motion
  </h1>
</div>
<script src="https://cdn.jsdelivr.net/npm/gsap@3/dist/gsap.min.js"></script>
<script>
  const tl = gsap.timeline({ paused: true });          // the framework controls playback
  tl.fromTo("#headline", { opacity: 0, y: 24 },
            { opacity: 1, y: 0, duration: 0.4, ease: "power3.out" }, 0.2);
  window.__timelines = window.__timelines || {};
  window.__timelines.title = tl;                       // key = data-composition-id
</script>
```

A minimal seekable scene in plain HTML, for your own capture script without a framework:

```html
<div id="title">Five rules for calm motion</div>
<script>
  const easeOut = t => 1 - Math.pow(1 - t, 3);        // ease-out cubic
  const clamp = x => Math.min(1, Math.max(0, x));
  window.seek = function (t) {                         // t in seconds
    const p = easeOut(clamp((t - 0.2) / 0.4));         // enter at 0.2 s over 0.4 s
    const el = document.getElementById('title');
    el.style.opacity = p;
    el.style.transform = `translateY(${(1 - p) * 24}px) scale(${0.96 + 0.04 * p})`;
  };
</script>
```

Your capture script calls `seek(n / fps)` for frame n, screenshots, and moves on. The same frame number always gives the same picture. HyperFrames and Remotion do this loop for you.

## 5. Motion principles in numbers

### Easing

| Use | Curve | Source |
|---|---|---|
| Entering | Ease-out, for example `cubic-bezier(0, 0, 0.2, 1)` | [Material 2](https://m2.material.io/design/motion/speed.html), [NN/g](https://www.nngroup.com/articles/animation-duration/) |
| Leaving | Ease-in, for example `cubic-bezier(0.4, 0, 1, 1)`, or the stronger `cubic-bezier(0.7, 0, 0.84, 0)` | [Material 2](https://m2.material.io/design/motion/speed.html); [@flxrnc](https://x.com/flxrnc/status/2120207374250049675) (practitioner) |
| Starts and ends on screen (camera move, slide across) | Ease-in-out, for example `cubic-bezier(0.4, 0, 0.2, 1)` | [Material 3](https://m3.material.io/styles/motion/easing-and-duration/applying-easing-and-duration) |
| Calm, premium ease-out | `cubic-bezier(0.16, 1, 0.3, 1)` | our working default |
| Calm ease-in-out | `cubic-bezier(0.645, 0.045, 0.355, 1)` | our working default |

In Remotion: `interpolate(frame, [0, 12], [0, 1], {easing: Easing.bezier(0, 0, 0.2, 1), extrapolateRight: 'clamp'})`. Without an easing, `interpolate` is linear ([interpolate](https://www.remotion.dev/docs/interpolate), [Easing](https://www.remotion.dev/docs/easing)).

### Durations

| Source | Numbers |
|---|---|
| [NN/g](https://www.nngroup.com/articles/animation-duration/) | Most animations 100 to 500 ms; feedback about 100 ms; enter about 300 ms, exit 200 to 250 ms |
| [Material 3](https://m3.material.io/styles/motion/easing-and-duration/applying-easing-and-duration) | Emphasized 500, emphasized decelerate 400, emphasized accelerate 200, standard 300, standard decelerate 250, standard accelerate 200 ms |
| [Material 2](https://m2.material.io/design/motion/speed.html) | Drawer 250 ms open, 200 ms close; card 300 open, 250 close; switch 100 ms |
| [Emil Kowalski](https://emilkowal.ski/ui/great-animations) | Interface animations usually under 300 ms |
| [@flxrnc](https://x.com/flxrnc/status/2105311836190978392) (practitioner, video) | UI moves 200 to 500 ms; hero reveals 600 to 900 ms |

- These guides were written for interfaces a person waits on. In video, type and camera moves can sit toward the long end and feel unhurried.
- Exits shorter than entrances ([Material 3](https://m3.material.io/styles/motion/easing-and-duration/applying-easing-and-duration), [NN/g](https://www.nngroup.com/articles/animation-duration/)); [@flxrnc](https://x.com/flxrnc/status/2120207374250049675) uses 40 to 50% shorter.
- Never animate scale from 0; start at 0.9 or higher ([Emil Kowalski](https://emilkowal.ski/ui/7-practical-animation-tips)).

Frame table (arithmetic):

| ms | 30 fps | 60 fps |
|---|---|---|
| 100 | 3 | 6 |
| 200 | 6 | 12 |
| 300 | 9 | 18 |
| 400 | 12 | 24 |
| 500 | 15 | 30 |
| 900 | 27 | 54 |

### Springs without bounce

- Remotion's `spring()` defaults are mass 1, damping 10, stiffness 100, and they bounce. "To disable the default bounce, increase the damping parameter" ([spring](https://www.remotion.dev/docs/spring)). `overshootClamping: true` stops the value at the target.
- Remotion's own transition example uses `springTiming({config: {damping: 200}})` ([TransitionSeries](https://www.remotion.dev/docs/transitions/transitionseries)).
- Use `durationInFrames` on `spring()` to force an exact length so it lines up with a cut ([spring](https://www.remotion.dev/docs/spring)).
- Describe springs by damping ratio, not "bouncy" ([@flxrnc](https://x.com/flxrnc/status/2120207374250049675)). Arithmetic: ratio = damping / (2 x sqrt(stiffness x mass)). Defaults give 0.5 and overshoot. A ratio of 1 or more does not overshoot; with stiffness 100 and mass 1 that is damping 20 or more.

### Stagger (honestly labelled)

No standards body publishes a stagger number. The principle is overlapping action, parts moving at different rates ([twelve principles](https://en.wikipedia.org/wiki/Twelve_basic_principles_of_animation)). Practitioner starting values: letters 1 frame apart, words 60 to 120 ms apart ([@flxrnc](https://x.com/flxrnc/status/2105311836190978392)). Keep the whole group landing inside the durations above (our inference).

### Motion blur, frame rate and flashes

- 180 degree shutter is the film norm ([rotary disc shutter](https://en.wikipedia.org/wiki/Rotary_disc_shutter)). Remotion: `shutterAngle={180}` plus `samples`; at 30 fps that is 1/60 s exposure ([motion blur](https://www.remotion.dev/docs/motion-blur)). More samples are smoother and slower to render.
- Render graphics at the footage frame rate ([YouTube encoding](https://support.google.com/youtube/answer/1722171?hl=en)).
- Nothing flashes more than three times in one second ([WCAG 2.3.1](https://www.w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold.html)).

### Composition rules (our working defaults unless linked)

- Motion needs a purpose ([Apple HIG](https://developer.apple.com/design/human-interface-guidelines/motion)). One moving thing at a time ([staging](https://en.wikipedia.org/wiki/Twelve_basic_principles_of_animation)).
- The picture lands on the word: 0 to 3 frames before it, never late.
- Never text through text: old content out by frame 4 of a dissolve, new text from frame 5.
- Keep the background layer continuous between scenes; do not fade to black and back up.
- A card entering over another rises from behind a mask at full opacity, not with a fast opacity ramp.
- Every element of a card animates in. No empty shell held more than about 0.5 s.
- No dead holds: a graphic with almost no frame-to-frame change for more than about 18 frames looks frozen, except 0.8 to 0.9 s of reading time after a payoff.
- Graphics sit in their own layer, not floating over the face.
- Reset a zoom on the first frame of a new piece after a jump cut.

## 6. Effects catalogue

"Overdone when" is opinion unless a source is linked. Recipes are one-liners to adapt; check the times and sizes for your footage.

| Effect | What it does | Use it when | Overdone when | ffmpeg | Remotion |
|---|---|---|---|---|---|
| [Jump cut](https://en.wikipedia.org/wiki/Jump_cut) | Removes a piece of a continuous shot | Pauses, false starts, repeats in a single-camera talking head | Mid-breath or mid-word; a zoom on every cut | `trim`/`atrim` per kept piece, then `concat=n=N:v=1:a=1` (see `scripts/cut.py`) | One `<OffthreadVideo startFrom>` per piece in a `<Series>` |
| Punch-in zoom | Crops in on the same take | Alternating framings to hide a jump cut | Every cut; zooming soft 1080p | `scale=iw*1.15:-2,crop=iw/1.15:ih/1.15` (scales up 15%, then crops the centre back to the original size; works for any frame size) | `transform: scale(1.15)` on the piece |
| [J cut](https://en.wikipedia.org/wiki/Split_edit) | Next shot's audio starts before its picture | Leading into b-roll or a new section | Mismatched room tone | Offset audio with `adelay`, or trim picture later | Start the next `<Audio>` a few frames before its video |
| [L cut](https://en.wikipedia.org/wiki/Split_edit) | Previous audio continues over the next picture | Covering b-roll while the speaker finishes | Same as J cut | Extend the audio piece past the picture cut | End the `<Audio>` after the video Sequence |
| [Whip or blur](https://en.wikipedia.org/wiki/Whip_pan) | Fast blur into the next shot | Energetic topic change | Calm films; every transition | `xfade=transition=hblur:duration=0.3:offset=T` ([xfade](https://trac.ffmpeg.org/wiki/Xfade)) | `TransitionSeries` with slide plus blur ([docs](https://www.remotion.dev/docs/transitions/transitionseries)) |
| [Match cut](https://en.wikipedia.org/wiki/Match_cut) | Cut between shots whose composition matches | Linking two ideas, such as a real screen to a rebuilt UI in the same place | A match that needs explaining | Plan in the edit | Same x, y and scale on outgoing and incoming layers |
| Crossfade | Blends two shots | Time passing, soft section change | Hiding every bad cut | `xfade=transition=fade:duration=1:offset=4` ([xfade](https://trac.ffmpeg.org/wiki/Xfade)) | `fade()` presentation; note both scenes overlap, so total length shortens ([docs](https://www.remotion.dev/docs/transitions/transitionseries)) |
| Screen-recording zoom | Scales and pans a capture to the area discussed | Demos, code, dashboards | Constant drift; zooming into blur | `zoompan=z='min(zoom+0.0015,1.5)':d=1:s=<W>x<H>:fps=<rate>`, with your own frame size and rate (for example `s=1080x1920:fps=30` on a reel) | Interpolate scale and translate with ease-in-out |
| Split screen | Two sources side by side | Before and after; speaker plus demo | Two moving things competing | `hstack` or `xstack` | Two `AbsoluteFill` halves |
| B-roll or cutaway | Replaces the speaker's picture | Proof, examples, hiding cuts | Stock footage that only illustrates a word | `overlay=enable='between(t,A,B)'` | `<Sequence from durationInFrames>` above the speaker |
| Kinetic type | Animated words as the main visual | Lists, definitions, one-line ideas | Constant motion on every line ([Apple HIG](https://developer.apple.com/design/human-interface-guidelines/motion)) | Not practical | Per-word `interpolate` with `Easing.bezier(0, 0, 0.2, 1)` and a stagger |
| Highlight or underline | A marker sweeps across a phrase | Quoting a real document | Highlighting everything | Not practical | Interpolate width 0 to 100% with ease-out over 9 to 15 frames |
| Counter | Counts up to a value | A sourced number | An unsourced number; a long count that delays the point | Not practical | `Math.round(interpolate(frame, [0, 20], [0, value], {easing: Easing.bezier(0, 0, 0.2, 1), extrapolateRight: 'clamp'}))` |
| Progress bar | Shows how far through a list | Listicles, step-by-step | On a short reel, only signalling length | `overlay` of a thin `color` source moving with t | Width = `frame / durationInFrames` |
| Sound hit | Short whoosh, click or knock under a visual event | Marking a transition or UI click | On every caption; louder than the voice | `adelay` then `amix=inputs=2:normalize=0` | `<Sequence from><Audio src/></Sequence>` |

Rules across the catalogue:
- TikTok's ad guide recommends "jump cuts, zooms, or text animations" to avoid a static talking head ([TikTok for Business](https://ads.tiktok.com/business/en-US/guides/video-advertising-guide)). No credible source gives an "effects per minute" figure.
- Sound hits land on the picture event or up to 1 frame after, never before, and need a 150 to 600 Hz layer to be heard on phones (our working default).
- Real screen captures are never upscaled past their own pixels; rebuild a detail as type from the real value if it must be big (our working default).

## 7. Render recipes per path

| Path | Recipe |
|---|---|
| ffmpeg only | Cut with `scripts/cut.py`, lay graphics onto the cut with the tested overlay command in `SKILL.md` (motion stage), burn captions last with `scripts/captions.py`, then `scripts/loudness.py --target social` and `scripts/export.py` |
| HyperFrames | Build each graphic as its own composition, approve stills (`--quality draft` renders for review), then `npx hyperframes render --output graphic.mp4`, or `--format webm` for a transparent overlay; lay it onto the cut with the tested overlay command in `SKILL.md` (an overlay with alpha, or a full-frame insert); then captions, loudness, export and QC as above |
| Remotion | Build each graphic as its own composition, approve stills, render with `npx remotion render <entry-point> <composition-id> <output-location>`: opaque ones to h264, overlays to PNG frames with alpha, packed into a WebM with alpha (command above); lay them onto the cut with the tested overlay command in `SKILL.md`; then captions, loudness, export and QC as above |
| Your own HTML with `seek(t)` | Headless browser seeks each frame, screenshot with a transparent background, pipe frames to ffmpeg |
| three.js | Inside Remotion with `@remotion/three` and `gl: 'angle'`, or a HyperFrames 3D block; never a live screen capture for the final |
| Manim | `manim` CLI to MP4, then insert it into the cut as a full-frame insert before captions |

Standalone first: each graphic is rendered and approved on its own before it goes into the film. After stitching, run `scripts/qc.py` and check every approved moment is still there at its approved length.
