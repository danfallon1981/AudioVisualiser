# Audio Waveform Visualiser

Generates a kaleidoscope-style waveform video from a stereo audio file.
Two squares (left channel / right channel), each drawn from a
configurable set of mirrored waveform lines, with reactive glow, an
ambient "liquid" wash for quiet passages that also reacts to hits and
transients, transient/hit detection, and a colour-cycling trail.

## Requirements

- Python 3.9+
- `ffmpeg` installed and on your PATH
- See `requirements.txt` for Python packages

## Setup

```bash
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Folder structure

```
your-project/
├── main.py
├── parameters.py
├── audio.py
├── renderer.py
├── effects.py
├── engine.py
├── input/
│   └── test-audio.wav
└── output/
    └── rendered_track.mp4      (created automatically)
```

- Place your audio file in `input/`, and set `audio_path` in
  `parameters.py` if the filename isn't `test-audio.wav`.
- `output/` is created automatically on first run if it doesn't
  exist — nothing to set up there.
- `input/` is **not** created automatically. If it's missing, your
  audio file can't be in it either, so you'll get a clear
  "file not found" error rather than a silent no-op.

## Usage

Run from the project folder:

```bash
python3 main.py
```

A live progress line (`Rendering: XX.X%  (frame XX/XX)`) prints to
the terminal while it runs. Output video lands in `output/`.

## How it's structured

The project is split into six files, each with one job:

1. **`parameters.py`** — every tunable value, each with a comment
   explaining what it does and roughly what range makes sense. This
   is the file you'll edit most — nothing in it does any work, it's
   pure configuration.
2. **`audio.py`** — loads the audio file, normalises it, builds the
   smoothed waveform array, and finds the track's loudest RMS moment
   (used to scale intensity 0–1). Exposes `get_wave(channel, frame)`,
   called once per channel per frame by the render loop.
3. **`renderer.py`** — resolves `output_resolution`/`supersample`
   into actual pixel dimensions, derives every resolution-scaled
   value (`margin`, `gap`, `scaled_glow_width`, the wash glow size
   caps), works out where the two squares sit on the canvas, and owns
   the video writer, the ffmpeg audio mux step, and the output
   summary print. Also creates the `output/` folder if it's missing.
4. **`effects.py`** — the actual drawing functions: `draw_square`
   (crisp lines + local-cropped line glow), `draw_wash_glow` (the
   ambient liquid bloom), `draw_overview` (the small plain reference
   waveform, off by default), and the two hue-shift helpers. These
   are stateless — given the same inputs, they draw the same output,
   every time. No frame-to-frame memory lives here.
5. **`engine.py`** — the part that actually runs things. Owns all the
   per-frame state (persistence accumulators, smoothed/ambient/
   rolling intensity trackers, transient pulses, diagnostics), and
   the main render loop that calls into `audio`, `effects`, and
   `renderer` every frame.
6. **`main.py`** — the entry point. Creates the video writer, runs the
   engine, muxes the audio back in, prints the summary. Run this file,
   not any of the others directly.

See `PARAMETERS.md` for the full parameter reference, and
`CHANGELOG.md` for what's been fixed/added and why, which is worth
reading before changing anything — several of the fixes address subtle
bugs that are easy to accidentally reintroduce (see the "Traps to
avoid" section in `PARAMETERS.md`).

## A note on this project's history

This started as a single `visualiser.py` file, reconstructed from a
long iterative debugging session covering signal processing fixes,
rendering performance, and visual effects layered on top of each
other over several sessions. It's since been split into the module
structure above, and been through several rounds of performance
work (local-cropped, downscaled glow rendering instead of full-canvas
blurs) and wash glow behaviour changes (directional stretch/lobe
shape, reacting to per-frame intensity and transients, not just the
slow ambient average). `CHANGELOG.md` has the full history if you
want the reasoning behind any specific value or fix.

## Known open items

- **Near-peak rotation** was discussed but deliberately not implemented
  — see `CHANGELOG.md` for the reasoning. Worth revisiting as a subtle
  scale-pulse or a slow continuous drift instead of a discrete rotation.
- **`overview_margin` / `overview_inset`** are still raw pixel values,
  not scaled by `res_scale` like everything else — untested at high
  `output_resolution`/`supersample` combinations. Only matters if
  `show_overview` is enabled.
