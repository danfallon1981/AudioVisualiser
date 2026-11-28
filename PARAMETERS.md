# Parameter Reference

Quick-lookup companion to the inline comments in `parameters.py`
(previously `visualiser.py`, before the project was split into
modules — see `README.md` for the current file structure). Grouped
by what part of the visual/behaviour they control, with the current
value and, where relevant, the range that's been explored.

Every table also lists a **safe range** (freely adjustable, low risk)
and an **experimental / danger zone** (known crash risks, visual
blowout, or performance cliffs) — see the dedicated section at the
bottom for the full reasoning behind each one.

## File locations

| Param | Current | Notes |
|---|---|---|
| `input_dir` | `"input"` | Folder your audio file lives in. Not auto-created — a missing input folder means `soundfile.read()` fails with a clear error. |
| `output_dir` | `"output"` | Folder the rendered video (and the temp silent-video file) lands in. Auto-created via `os.makedirs(..., exist_ok=True)` in `renderer.py` if it doesn't exist. |
| `audio_path` | `f"{input_dir}/test-audio.wav"` | Update the filename if your source file is named differently. |
| `out_path` | `f"{output_dir}/rendered_track.mp4"` | Final muxed output. |
| `temp` | `f"{output_dir}/_waveform_silent.mp4"` | Silent intermediate render, deleted automatically after the ffmpeg mux step. |

## Audio sampling

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `window` | 0.055 | 0.02–0.08 | Audio duration represented per frame (seconds). Smaller = snappier. |
| `smoothing` | 85 | 5–100 | Post-resample gaussian sigma. Higher flattens detail. |
| `points` | 400 | 200–800 | Waveform resolution (points drawn per line). |
| `test_frame_limit` | 300 | — | Caps `n_frames` for quick test renders. Set to `None` to render the full track at its natural length. |

## Geometry

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `depth` | 0.853 | 0.3–1.5 | Max waveform travel into the square (fraction of size), applied radially. |
| `scale` | 1 | 0.6–1.0 | Overall square size multiplier, applied *after* the width/height-safe cap. **Do not exceed 1.0** — see the dedicated note below. |
| `num_lines` | 5 | 1–8 | Number of waveform lines arranged evenly around the square's centre point. Angle 0 = bottom, increasing clockwise. `num_lines = 4` reproduces the original TRBL layout exactly. |
| `mirror_lines` | True | True/False | Adds a second set of `num_lines` lines using the time-reversed waveform at the same angles. |
| `margin`, `gap` | derived (in `renderer.py`) | — | No longer fixed values — see **Render settings** below, both now scale with `res_scale`. |

**On `scale`**: its default of `1.0` is already "no effect" — `S` is
first calculated as the largest size that safely fits the canvas
(`min(base_square, max_width_per_square)`), and `scale` multiplies
*after* that. Values below `1.0` shrink the squares intentionally
(more breathing room, same margin/gap). **Values above `1.0` are not
safe** — they deliberately push `S` past the already-calculated safe
maximum, which is the exact overflow bug (`left_x` going negative,
squares running off-canvas) the safe-max calculation exists to
prevent. If you want to try scaling up, add a re-clamp after the
multiply (`S = min(S, int(min(base_square, max_width_per_square)))`)
rather than relying on `scale` alone.

**On `depth` with `num_lines`**: each line's rest position (silence,
wave = 0) sits at distance `size/2 - 0.5 * depth * size` from the
square's centre, along its own angle. This means:
- `depth = 1` → rest position is exactly the centre point. All lines
  pass through the centre — at higher `num_lines` this reads as an
  asterisk. At the current `depth = 0.853`, rest position sits just
  short of centre.
- `depth < 1` → each line sits offset from centre by an equal amount,
  at equal angles, which traces a regular polygon (e.g. a hexagon at
  `num_lines = 6`, `depth = 0.7`).
- `depth > 2` → the rest position itself starts to push past the
  square's original boundary. Individual waveform peaks can already
  overshoot the square at lower depth values, same as before.

Tested and confirmed at `num_lines` = 1, 4, 6, 7 (both mirrored and
unmirrored).

## Line / glow

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `line` | 2 | 1–4 | Crisp line thickness. Must stay ≥1. |
| `glow` | 0.707 | 0.3–1.2 | Blend strength. Code internally applies `glow * 1.8`, so effective strength is higher than the raw value — 0.707 here is already ~1.27 effective. |
| `glow_width` | 8 | 2–10 | Base width before blur; internally scaled by `res_scale` (`scaled_glow_width`, computed in `renderer.py`) so it stays proportionally correct across `output_resolution`/`supersample`. |
| `glow_downscale` | 3 | 2–5 | Renders the local glow crop (source lines + blur) at `1/N` resolution before scaling back up. Blur cost scales with both area and sigma, and both grow together during sustained quiet passages via `ambient_glow_boost` — this is what keeps render time from creeping up specifically toward quiet sections/outros. `1` = off. |

Glow renders **once per square per frame**, cropped to a local region
around that square rather than the full canvas — all paths (however
many `num_lines`/`mirror_lines` produce) drawn to one small layer,
blurred once at `1/glow_downscale` size, scaled back up, blended once
onto that square's own layer. Do not restructure this to blur the
full canvas, and don't blend against the whole accumulated frame
(`img`) instead of the square's own layer — both were real bugs that
either tanked render time or doubled brightness silently. See
`CHANGELOG.md` for the details.

`glow_width_active` (the effective width after ambient boost) is
clamped with `max(1, ...)` before being passed to `GaussianBlur` —
this guards against a real crash that surfaced once
`ambient_glow_ceiling` let `quietness` genuinely reach `0` at low
`output_resolution`. Don't remove this clamp.

## Hit brightness (fast reaction)

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `hit_boost` | 2.828 | 1.5–3.5 | Multiplier at full intensity. Colours clamp at 255, so no crash risk, just diminishing returns past ~5. |
| `brightness_curve` | 2 | 1–3 | Power curve on intensity before applying boost. |
| `intensity_smoothing` | 2 | 1–8 | **Must never be 0** — `decay = 1 - 1/intensity_smoothing` divides by zero. |

## Ambient / sustained quiet

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `ambient_smoothing` | 90 | 30–180 | **Must never be 0** — same division-by-zero pattern as `intensity_smoothing`. Frames for the slow ambient average to settle (~3s at 30fps at 90). |
| `ambient_glow_boost` | 5 | 2–6 | How much wider the per-line glow gets during sustained quiet. |
| `ambient_glow_brightness_boost` | 1.5 | 1.0–2.5 | How much brighter glow (not the crisp line) gets during sustained quiet, independent multiplier on top of `hit_boost`/`transient_boost`. Above ~3.5: risk of blowing to pure white. |
| `ambient_glow_ceiling` | 0.18 | 0.10–0.30 | `ambient_level` at/above which the boost above eases fully off, back to 1x. Without this, boost barely ever eases off — see the CHANGELOG entry on why this was added. Tune against your own track's measured `ambient_level` range (see **Diagnostics** below). |

**Why `ambient_glow_ceiling` exists**: `ambient_level` is relative to
a track's single loudest RMS moment, and real tracks rarely have a
*sustained* passage that loud — measured ranges on real material have
topped out around 0.5. Without the ceiling, the boost formula divides
by `1.0` and stays maxed out almost the entire track. Dividing by
`ambient_glow_ceiling` instead makes "full boost eased off" trigger at
a level the track actually reaches.

## Wave-shape gate (amplitude, not opacity)

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `gate_ceiling` | 0.35 | 0.15–0.5 | Intensity at which drawn wave amplitude reaches 100%. |
| `gate_curve` | 0.45 | 0.3–1.0 | `<1` lifts quiet/mid content disproportionately. |

Real measured reference points from one track (starting point for
similarly-mixed material — re-measure per track if mix density/
mastering differs significantly):

- True silence: intensity ≈ 0.0007–0.0014
- Quiet pad section: intensity ≈ 0.007–0.09
- Loud drum section: intensity ≈ 0.31–1.0
- Full-track `ambient_level` (slow average, not per-frame intensity):
  measured as low as 0.0003, peaking around 0.50–0.53 on one full
  track — this is the number `ambient_glow_ceiling` should be tuned
  against, not the per-frame intensity numbers above.

## Visibility fade (opacity, separate from the gate above)

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `fade_floor` | 0.003 | 0.001–0.01 | Below this: fully invisible. Should stay near the measured true-silence noise floor. |
| `fade_ceiling` | 0.28 | 0.10–0.4 | **Must stay strictly greater than `fade_floor`** — opacity ramp divides by `(fade_ceiling - fade_floor)`. |

## Ambient / hit / transient — diagnostics

| Param | Current | Notes |
|---|---|---|
| `DIAGNOSTICS_ENABLE` | False | Prints a line whenever one of seven tracked params crosses its activation threshold — state CHANGES only, not every frame it's active. Set `False` to fully disable with zero effect on rendering. Lives in `engine.py`, reads thresholds from `parameters.py`. |
| `diag_hit_boost_threshold` | 0.05 | `hit_boost`'s brightness contribution is continuous, so "activated" here means "contributing at least this much extra brightness." |
| `diag_ambient_glow_threshold` | 0.10 | Same idea for `ambient_glow_boost` — "activated" means glow width is at least this much wider than unboosted. |

Also prints a **full-render min/max range of `ambient_level`** per
channel at the end of the run — the most useful single number for
tuning `ambient_glow_ceiling` and `wash_glow_min_ambient` against a
specific track, since both are meaningless without knowing what range
`ambient_level` actually reaches on that material.

**Known trap**: `_diag_check()` (in `engine.py`) keeps its own copy
of the `ambient_glow_boost` quietness formula rather than reading it
from `effects.draw_square`. If that formula changes again in future,
both copies need updating or the diagnostic will silently report
stale behaviour — this already happened once with the
`ambient_glow_ceiling` addition.

**Diagnostic values use different signals depending on the param**:
`gate_ceiling`/`transient_sensitivity` check raw per-frame
`intensity`/`onset`; `fade_floor`/`fade_ceiling`/`hit_boost`/
`ambient_glow` check the smoothed values. This matches exactly how
the real render reads each param.

## Transient / snare detection

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `transient_sensitivity` | 0.0707 | 0.03–0.15 | Minimum onset (jump above rolling baseline) to fire. |
| `transient_boost` | 2.828 | 1.5–4 | Extra brightness on fire. Above ~6, stacked with `hit_boost` on a simultaneous hit: real risk of hard clipping to white. |
| `transient_decay` | 0.707 | 0.5–0.9 | Per-frame decay of the flash after firing. |
| `rolling_decay` | 0.95 | 0.85–0.98 | How fast the rolling baseline itself adapts. |

Behaves as designed on sparse material. On dense/rising material it
will legitimately stay active for extended stretches — that's real
sustained onset in the input, not a bug.

## Motion / trail

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `persistence` | 0.81 | 0.5–0.9 | **Do not set to exactly 1.0** — the frame stops updating entirely and visually freezes. |
| `trail_boost` | 1.06 | 1.0–1.3 | Applied to the **display frame only**, never fed back into `previous_frame`. No runaway-compounding risk by design. |
| `hue_shift_rate` | 10 | 10–90 | Degrees/second, whole-frame rotation. Also display-only. |

## Colour

| Param | Current | Notes |
|---|---|---|
| `colour_line` | (120, 120, 255) | BGR. |
| `colour_glow` | (45, 255, 90) | BGR. |
| `wash_glow_color` | (60, 180, 140) | BGR base colour for the wash — see **Ambient wash glow** below, this is now only the *starting* colour, since the wash drifts its own hue independently. |

## Ambient wash glow

The wash pivots on the square's **centre point**, same as the lines
(no positional drift), pulses **unevenly per direction**
(top/right/bottom/left, not as a uniform circle) with the divergence
between directions deliberately exaggerated so it reads as real
elongation rather than breathing, and is composited as its **own
layer** after the whole-frame hue shift, so its colour is fully
decoupled from `hue_shift_rate`. It also now reacts to per-frame
intensity (size) and transient spikes (brightness flash), not just
the slow ambient average — see `CHANGELOG.md` for the full reasoning
on each of these.

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `wash_glow_enable` | True | — | |
| `wash_glow_max_strength` | 0.383 | 0.15–0.6 | Peak opacity during sustained quiet. Above 0.8: can dominate over the lines. |
| `wash_glow_min_ambient` | 0.25 | 0.1–0.4 | `ambient_level` below which the wash starts appearing at all. Tune against your track's measured range (see Diagnostics). |
| `wash_glow_base_radius` | 150 | 80–250 | Base blob size in px before pulsing. **Keep comfortably below `wash_glow_max_radius`** — if base ≥ max, the pulse clamps flat and stops breathing (silent, not a crash). |
| `wash_glow_max_radius` | 350 | 150–400 | Hard cap on blob size, scaled by `res_scale` (`scaled_wash_glow_max_radius`, in `renderer.py`), with an absolute non-scaling ceiling of `500` on top — see CHANGELOG. |
| `wash_glow_max_sigma` | 40 | 20–60 | Hard cap on blur softness, scaled by `res_scale`, absolute ceiling of `60` on top. This is the value that compounds hardest with `supersample` — the one to watch for render-time cost at high resolution. |
| `wash_glow_downscale` | 6 | 2–6 | Renders the wash blob's fill + blur at `1/N` resolution before scaling back up. Blur cost scales with area, so this is the single biggest lever on wash render time. Above ~8 on a small blob, a blocky edge can start to show. |
| `wash_glow_pulse_amount` | 0.707 | 0.3–0.8 | How much each direction shrinks/expands from base size, before `wash_glow_stretch_boost` exaggerates the divergence further. Above 1.0: can swing negative, floor-clamped at 0.15, producing flat stuck-at-minimum stretches. |
| `wash_glow_pulse_speed` | 0.02 | 0.02–0.15 | Cycles/sec of each direction's shrink/expand pulse. |
| `wash_glow_stretch_boost` | 1.8 | 1.0–3.0 | Exaggerates each direction's radius away from the shared mean across all four directions, so growth reads as elongation/skew rather than uniform circular breathing. `1.0` = no change (raw radii, closer to a circle). |
| `wash_glow_lobe_sharpness` | 2.2 | 1.0–4.0 | Raises each direction's angular blend weight to this power. `1.0` = original smooth blend toward a circle. Higher = each direction's influence stays closer to its own axis, sharper lobes. |
| `wash_glow_intensity_scale` | 0.25 | 0–0.4 | Fractional size bump on the whole blob, scaling with per-frame `smoothed_intensity` (the same signal driving `hit_boost` on the lines). `0` = off. Values much above 0.4 risk the blob visibly popping in size on every loud moment rather than reading as a subtle reactive swell. |
| `wash_glow_transient_brightness_boost` | 2.6 | 1.0–3.0 | Brightness flash on the wash during a transient spike, on top of its normal ambient-driven opacity. Uses the same `transient_pulse` signal (and decay curve) as `transient_boost` on the lines. `1.0` = no extra boost. |
| `wash_glow_phase_offset_l` / `_r` | 0.0 / 3.7 | — | Starting offset (seconds) so L/R don't begin their pulse cycle in sync. |
| `wash_glow_speed_mult_l` / `_r` | 1.5 / 0.35 | 0.3–2.5 | Per-channel pulse cycle **speed**, not just starting phase — L and R drift in and out of sync continuously rather than staying locked at a fixed relationship. |
| `wash_glow_hue_shift_rate` | 5 | 5–30 | Degrees/second the wash's own base colour drifts, fully independent of `hue_shift_rate`. `0` = fixed colour. |
| `wash_glow_hue_shift_mult_l` / `_r` | 1.0 / 1.6 | 0.5–3 | Per-channel hue drift **rate** multiplier, same speed-not-just-phase reasoning as `speed_mult` above, applied to colour instead of shape. |

## Rendering / output resolution

| Param | Current | Notes |
|---|---|---|
| `fps` | 30 | |
| `output_resolution` | 1080 | One of `480`, `720`, `1080`, `1440` (2K), `2160` (4K). Final output size — width derived automatically to preserve 16:9. |
| `supersample` | 2 | Render internally at this multiple of `output_resolution`, downscale (`cv2.INTER_AREA`) to final size before writing. `1` = off. Higher = cleaner antialiasing, meaningfully slower. |

`res_scale = H / 1080` derives from the *internal* render height
(after the `supersample` multiply), computed in `renderer.py`, and is
what keeps `margin`, `gap`, `glow_width`, and all three wash glow size
params proportionally correct across every resolution/supersample
combination. This is the pattern to follow for any new pixel-based
param added in future.

**Not yet scaled**: `overview_margin`, `overview_inset` — still raw
1080p-tuned pixel values, untested at high supersample.

## Encoding (ffmpeg mux)

| Param | Current | Notes |
|---|---|---|
| `video_codec` | `libx264` | |
| `video_preset` | `ultrafast` | x264 speed/size tradeoff — slowest to fastest: `veryslow, slower, slow, medium, fast, faster, veryfast, superfast, ultrafast`. Slower = smaller file at equal quality. |
| `video_crf` | `20` | Lower = better quality/larger file. 18–23 is a common visually-lossless range. |
| `pixel_format` | `yuv420p` | Keep this — what most players/platforms expect. |
| `audio_codec` | `aac` | |
| `audio_bitrate` | `192k` | |

Run by `renderer.mux_audio()`.

## Overlay reference waveform

| Param | Current | Safe range | Notes |
|---|---|---|---|
| `show_overview` | False | — | Toggle. |
| `overview_size_pct` | 0.15 | 0.08–0.3 | Relative to the square size `S`, not the canvas. |
| `overview_margin` | 15 | 5–40 (at 1080p) | Inset from the *parent square's* edges. **Not scaled by `res_scale`** — untested at high supersample. |
| `overview_bg_opacity` | 0.05 | 0.0–0.3 | |
| `overview_inset` | 10 | 5–25 (at 1080p) | Padding between the background box edge and the waveform line. Also unscaled. |
| `overview_temporal_smooth` | 0.6 | 0.2–0.8 | **Do not set to exactly 1.0** — same freeze risk as `persistence`, the reference line locks to its first value and never updates. |

---

## Traps to avoid when changing parameters

- Don't feed a `trail_boost`- or `shift_hue`-transformed frame back
  into `previous_frame` (lines) or `previous_wash_frame` (wash). Both
  must always hold the untransformed frame.
- Don't remove the hard caps on `wash_glow_max_radius` /
  `wash_glow_max_sigma`, scaled or absolute — an uncapped wash glow
  radius on a large canvas has caused 20+ minute renders in the past.
- Don't remove or bypass `glow_downscale` / `wash_glow_downscale`, or
  widen their crop padding back toward a full-canvas or overly
  generous region — both target the same cost driver (`GaussianBlur`
  scaling with area and sigma together), and both are what keeps
  render time from creeping up during sustained quiet passages.
- Don't set `scale` above `1.0` without adding a re-clamp — it
  bypasses the safe-size calculation it's meant to build on top of.
- Never set `intensity_smoothing`, `ambient_smoothing` to `0` — both
  divide by the param directly.
- Never let `fade_ceiling` drop to or below `fade_floor` — the
  opacity ramp divides by their difference.
- Never set `persistence` or `overview_temporal_smooth` to exactly
  `1.0` — both freeze their respective frame permanently.
- If duplicating the left-channel block to adjust the right (or vice
  versa), check every index (`[0]`/`[1]`) and every `left_`/`right_`
  reference.
- Re-save and **restart the script** — Python reads each `.py` file
  once at launch, same as before the module split, just across more
  files now.
- Any new fixed-pixel param should get a `res_scale`-multiplied copy
  before assuming it looks consistent across `output_resolution`/
  `supersample` — `glow_width`, and all three wash glow size params,
  needed this treatment after the fact.
- If a param's logic is duplicated in `_diag_check()` (currently true
  for `ambient_glow_boost`'s quietness formula), any future change to
  that logic needs to be made in both places.
- If adding a new file to the project, watch for short module-alias
  names (`p`, `r`, `a`, `fx`) colliding with local variable names
  inside a function you move or write — this already happened once
  with `renderer as r` and a local `r` inside `shift_color_hue()`.
- If a render seems to be slowing down over time and none of the
  above explains it, check disk free space and swap usage before
  assuming it's a parameter or code issue — both can produce a
  creeping slowdown that looks identical to a real render-logic
  problem from the outside.
