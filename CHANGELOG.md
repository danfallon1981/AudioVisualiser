# Changelog

Informal log of what changed and why, from the first working version
through today's session. Newest at top.

## Session — render performance, wash glow shape/reactivity, module split, input/output folders

- **Fixed — major performance bug**: the line glow in `draw_square`
  was blurring the *entire canvas* with `cv2.GaussianBlur`, once per
  square, every frame — even though the glow only ever appears in a
  small region around that square. At `supersample = 2`/1080p that's
  a 3840×2160 canvas blurred twice per frame for a glow occupying a
  fraction of the frame. Same bottleneck class the wash glow already
  had before it was cropped (see the ambient wash glow rebuild
  session below) — this was the same fix never applied to the line
  glow. Fixed by cropping to a local region around each square before
  drawing/blurring, same as the wash glow's crop.
- **Fixed — real bug, found while fixing the above**: the old glow
  block did `cv2.addWeighted(glow_layer, glow * 1.8, img, 1.0, 0,
  layer)` — blending glow against `img` (the whole accumulated frame,
  other square included) and writing the result into `layer`, instead
  of blending onto `layer` itself (which starts as zeros). `layer`
  ended up holding a full copy of the frame-so-far plus glow, which
  then got composited onto `img` a *second* time at the end of the
  function. This doubled up brightness every square, every frame —
  silent, no crash, just a slow accumulating brightness/ghosting
  bug. Fixed as a side effect of cropping glow to its own region and
  blending onto that region of `layer` directly.
- **Added**: `glow_downscale` — after the crop fix above, render time
  still crept up specifically toward quiet/sustained sections (e.g.
  outros). Root cause: `glow_width_active` and the glow's crop
  padding both grow with `ambient_glow_boost` during sustained quiet
  passages, and `GaussianBlur` cost scales with both area and sigma
  together, so quiet sections got both bigger *and* blurrier at
  exactly the moment render time mattered most. Fixed with the same
  pattern used for the wash glow: render the local glow crop (source
  lines + blur) at `1/glow_downscale` resolution, then scale back up
  before compositing.
- **Fixed — wash glow render cost**: crop padding around the wash
  blob was `max_r * 2`, far more area than the blur actually needed
  (a blur with sigma S only spreads a few sigma past the shape's
  edge, not another full radius). Tightened to `max_r + sigma * 3`.
- **Added**: `wash_glow_downscale` — same downscale-render-then-
  upscale pattern as `glow_downscale` above, applied to the wash
  blob's fill + blur. Blur cost scales with area, so this is the
  single biggest lever on wash glow render time.
- **Rebuilt — wash glow shape**: the directional pulse system from
  the previous rebuild session still read as mostly-circular in
  practice, because the four directional radii didn't diverge much,
  and the angular blend between them was smooth/linear, which
  averages sharp asymmetry away. Fixed with two new params:
  - `wash_glow_stretch_boost` — exaggerates each direction's radius
    away from the shared mean, so growth reads as elongation/skew
    rather than uniform breathing.
  - `wash_glow_lobe_sharpness` — raises each direction's angular
    blend weight to a power, keeping each direction's influence
    closer to its own axis instead of smoothing evenly toward a
    circle, giving sharper lobes.
- **Added — wash glow reactivity to hits/transients**: previously the
  wash only tracked the slow `ambient_level` average, and was
  effectively deaf to individual hits — the one part of the system
  that didn't react to anything fast. Two new params, deliberately
  paired with the *opposite* effect of what the crisp lines already
  do for the same signal, so each signal drives something distinct:
  - `wash_glow_intensity_scale` — per-frame intensity now drives a
    fractional **size** bump on the whole wash blob (paired with
    `smoothed_intensity`, the same signal driving `hit_boost` on the
    lines, which already handles brightness for that signal).
  - `wash_glow_transient_brightness_boost` — a transient spike now
    drives a **brightness flash** on the wash (paired with
    `transient_pulse`, mirroring `transient_boost` on the lines).
  - Both signals are passed into `draw_wash_glow` at both call sites
    (`smoothed_intensity[ch]`, `transient_pulse[ch]`), which are
    already computed earlier in the frame loop before the wash glow
    section runs — order in the loop matters here, moving the wash
    glow block earlier would read stale values from the previous
    frame.
- **Diagnosed — not a code bug**: a slowdown that crept from ~7-8s to
  ~20s per 30-frame test batch turned out to be disk space, not
  render logic. The drive had ~10GB free out of 470GB (under 3%).
  Below roughly 10-15GB free, macOS write throughput degrades and
  swap becomes more likely, which can produce exactly this pattern —
  fine at the start of a render, degrading as a large temp video file
  grows and free space shrinks further. Freeing ~80GB resolved it;
  timing came back consistent across a full test render (aside from
  a one-time first-batch cost, see below). Worth checking free disk
  space before assuming a timing regression is a parameter or code
  issue — it looks identical to a real slowdown from the outside.
- **Confirmed — not a bug**: the first 30-frame batch of any render
  is consistently slower than the rest. This is expected one-time
  setup cost (audio file load, `gaussian_filter1d` over the whole
  track, the `max_rms` probe scanning RMS windows across the entire
  file, plus first-call overhead for `VideoWriter`/`GaussianBlur`),
  none of which repeats per frame.
- **Restructured — split into modules**: the single `visualiser.py`
  file is now six files:
  - `main.py` — entry point, wires everything together.
  - `parameters.py` — every tunable value, no logic.
  - `audio.py` — loads/normalises audio, exposes `get_wave()`.
  - `renderer.py` — resolution/canvas geometry, video writer, ffmpeg
    mux, output summary.
  - `effects.py` — the drawing functions (`draw_square`,
    `draw_wash_glow`, `draw_overview`, `shift_hue`, `shift_color_hue`).
  - `engine.py` — per-frame state + the main render loop.
  - Each module does `import parameters as p` (and `renderer as r`
    where geometry is needed) rather than relying on shared
    module-level globals the way the single-file version did.
  - **Trap found during the split**: `effects.py` imports `renderer`
    as `r`. The existing `shift_color_hue()` function unpacked its
    input as `b, g, r = [...]`, which would have silently shadowed
    the `renderer` module inside that function. Renamed the local to
    `r_`. Worth remembering for any future function moved into a
    module that also imports something short-named at the top —
    single-letter locals (`r`, `w`, `p`) are exactly the kind of name
    a module alias is likely to collide with.
- **Added**: `test_frame_limit` in `parameters.py`, replacing the old
  `n_frames = min(n_frames, 300)  # TEMPORARY` line that had to be
  commented/uncommented by hand. `None` renders the full track;
  any integer caps `n_frames` for quick test renders.
- **Added — input/output folders**: `input_dir` / `output_dir` in
  `parameters.py` (defaults `"input"` / `"output"`), with
  `audio_path`, `out_path`, and `temp` all derived from them.
  `renderer.py` calls `os.makedirs(output_dir, exist_ok=True)` once
  at import time so the output folder is guaranteed to exist before
  anything tries to write into it. The input folder is deliberately
  **not** auto-created — a missing input folder means the audio file
  can't be there either, so `soundfile.read()` raises a clear
  "file not found" error instead of the render silently doing
  nothing useful with an empty input folder.

## Session — ambient wash glow rebuild (centred, directional, decoupled colour)

- **Fixed — design issue, not a bug**: the wash glow's drift moved it
  around independently of the square's centre point, while every
  other effect (lines, glow, hue rotation) pivots on that same centre.
  This made the wash read as a separate layer floating on top rather
  than part of the same system. Fixed by anchoring the wash
  permanently on the square's centre — no positional drift at all
  now, only shape change.
- **Rebuilt**: the wash blob no longer pulses as a uniform circle.
  Each of four cardinal directions (top/right/bottom/left) now has
  its own independent growth cycle, phase-shifted from the others, so
  the blob bulges unevenly — reads as "skewed TRBL" rather than
  breathing in/out uniformly. Built by sampling points around a
  circle and blending the four directional radii by angular
  closeness (`draw_wash_glow`'s `dir_phases`/`dir_radius` logic).
- **Added**: `wash_glow_speed_mult_l` / `_r` — L and R now cycle at
  different *speeds*, not just a different starting phase offset. A
  fixed phase offset alone keeps both channels locked in the same
  relationship forever, just time-shifted; different speeds mean they
  drift in and out of sync continuously, sometimes growing together,
  sometimes not.
- **Removed**: `wash_glow_drift_speed`, `wash_glow_morph_amount`,
  `wash_glow_morph_speed`, `wash_glow_radius_pct` (the last of these
  was already dead code, never read by `draw_wash_glow`). All
  superseded by the directional-pulse approach above.
- **Added**: `wash_glow_hue_shift_rate` — the wash's own base colour
  now slowly drifts through hue independently, via a new
  `shift_color_hue()` helper (uses stdlib `colorsys`, not an
  image-wide OpenCV conversion, since it's rotating a single colour
  value not a frame).
- **Added**: `wash_glow_hue_shift_mult_l` / `_r` — same reasoning as
  `speed_mult` above, applied to colour: L and R drift through hue at
  different *rates*, not just different starting points, so their
  colours continuously fall in and out of sync rather than staying a
  fixed offset apart forever.
- **Fixed — architecture**: the wash was being drawn directly into the
  same buffer as the lines, before persistence/trail_boost/hue_shift.
  That meant its colour was always subject to the whole-frame
  `hue_shift_rate` on top of its own drift — two rotations stacked,
  not independent. Fixed by giving the wash its own layer
  (`wash_layer`), own persistence accumulator (`previous_wash_frame`,
  parallel to `previous_frame`), and compositing it via `cv2.add`
  *after* `shift_hue` has already run on the line frame. The wash's
  colour is now driven only by `wash_glow_hue_shift_rate`, fully
  decoupled from the frame-wide rotation.
- **Fixed — scaling**: `wash_glow_base_radius`, `wash_glow_max_radius`,
  and `wash_glow_max_sigma` were fixed pixel values, same class of bug
  `glow_width` had before it was scaled. At high `output_resolution`/
  `supersample`, the wash stayed pinned to its 1080p-equivalent size
  while the canvas around it grew, so it read as too small. Fixed
  with `scaled_wash_glow_base_radius` / `_max_radius` / `_max_sigma`,
  each multiplied by `res_scale`, same pattern as `scaled_glow_width`.
  - Added a **second, non-scaling hard ceiling** on top of the scaled
    values (`min(..., 500)` for radius, `min(..., 60)` for sigma).
    Reasoning: `res_scale` compounds with `wash_glow_max_sigma` at
    high supersample — without an absolute ceiling, a high enough
    resolution/supersample combination could regress the wash into a
    near-full-frame, large-sigma blur, the exact performance problem
    the original caps were built to prevent (see the ambient wash
    glow entry further down this file). The scaled caps handle
    normal range; the absolute ceiling is a safety net for extreme
    combinations.

## Session — ambient glow ceiling + diagnostics-driven fix

- **Added**: frame-by-frame diagnostic logger (`DIAGNOSTICS_ENABLE`),
  edge-triggered (prints only on state CHANGE, not every active
  frame) for seven params: `hit_boost`, `ambient_glow_boost`,
  `gate_ceiling`, `fade_floor`, `fade_ceiling`, `transient_sensitivity`,
  `wash_glow_min_ambient`. Also tracks and prints the full-render
  min/max range of `ambient_level` per channel, used below.
  - `hit_boost` and `ambient_glow` are continuous effects, not
    on/off switches, so their diagnostic "ON" state depends on
    tunable thresholds (`diag_hit_boost_threshold`,
    `diag_ambient_glow_threshold`), separate from the actual render
    math. Worth remembering these are diagnostic sensitivity knobs,
    not render parameters — raising/lowering them changes what gets
    logged, not what the video looks like.
  - **Trap discovered**: `diag_check()` keeps its own independent
    copy of the `quietness`/`glow_mult` formula rather than reading
    whatever `draw_square` actually computed. When
    `ambient_glow_ceiling` was added to the real formula (below), the
    diagnostic's copy was missed and kept running the old pre-ceiling
    math — it kept reporting `ambient_glow` as permanently ON even
    after the real render was correctly cycling on/off. Any future
    change to a formula that's duplicated in `diag_check` needs to be
    made in both places, or the diagnostic silently goes stale.
- **Fixed — real bug, found via diagnostics**: `ambient_glow_boost`'s
  width multiplier was `1 + (ambient_glow_boost - 1) * quietness`,
  where `quietness = 1 - min(ambient_level, 1.0)`. Since
  `ambient_level` is relative to the track's single loudest RMS
  moment, real tracks rarely get anywhere near `1.0` even in loud
  passages (confirmed via the diagnostic range printout: one full
  track measured `ambient_level` peaking at just 0.50–0.53). Result:
  the boost was pinned at maximum for essentially the entire runtime
  of every track tested, never truly "activating" only during quiet
  passages as intended.
  - **Fixed** with `ambient_glow_ceiling` — same shape as the existing
    `wash_glow_min_ambient` fix: `quietness = 1 - min(ambient_level /
    ambient_glow_ceiling, 1.0)`. This makes "full boost" trigger once
    `ambient_level` crosses a track-relevant threshold instead of an
    almost-unreachable `1.0`. Verified against a full-track render:
    `ambient_glow` now genuinely cycles on/off in sync with real
    loud/quiet sections (confirmed off through the loud body of a
    393s track, on through quiet intro/outro).
- **Fixed — crash, surfaced by the ceiling fix above**: once
  `quietness` could genuinely reach `0.0` (which the old formula
  almost never did), `glow_width_active =
  int(scaled_glow_width * (1 + (ambient_glow_boost - 1) *
  quietness))` could round down to exactly `0` at low
  `output_resolution` (where `scaled_glow_width < 1`). Passing
  `sigmaX=0` to `cv2.GaussianBlur` throws
  `error: (-215:Assertion failed) ksize.width > 0 ...`. Fixed with
  `max(1, int(...))`, mirroring the existing `source_thickness =
  max(2, int(glow_width_active / 3))` clamp just below it, which
  already guarded against this same failure mode for the same
  reason. This crash was rare under the old formula (quietness rarely
  hit 0) and became common the moment the ceiling fix made "off" a
  real, frequently-reached state — a good example of a latent bug
  only surfacing once a different fix changed how often that code
  path actually runs.
- **Added**: `ambient_glow_brightness_boost` — glow (not the crisp
  line) now also gets brighter during sustained quiet, on top of the
  existing width boost. Independent multiplier, applies only to
  `glow_color`, `line_color` is untouched so crisp lines keep their
  original hit/transient-only brightness behaviour. No feedback risk
  — recalculated fresh from `intensity`/`ambient_level` every frame,
  never touches `previous_frame`.

## Session — render settings (resolution, supersampling, encoding)

- **Added**: `output_resolution` (480/720/1080/1440/2160) replacing
  the hardcoded `W = 1920, H = 1080`. Width is derived automatically
  per resolution to preserve 16:9 via a lookup table
  (`_RESOLUTIONS`).
- **Wired up**: `supersample`, previously present in the file but
  inert (README flagged it as "untested against the full effect
  stack"). Internal render canvas is now
  `W, H = out_W * supersample, out_H * supersample` — all geometry
  and effects run at this larger size, then `cv2.resize(...,
  interpolation=cv2.INTER_AREA)` downscales each frame to the final
  output size immediately before `writer.write()`. `VideoWriter` is
  initialised at the final `(out_W, out_H)`, not the render size.
- **Added**: `res_scale = H / 1080` — since `margin`/`gap` were tuned
  by eye at 1080p, fixed pixel values would eat a disproportionate
  share of the frame at 480p and look too small at 4K. Both are now
  derived from `res_scale` so layout proportions hold across every
  resolution/supersample combination.
  - **This scaling pattern was reused twice more this session**: once
    for `glow_width` → `scaled_glow_width` (see the ambient glow
    ceiling session above — this is what exposed the zero-sigma
    crash), and once for the three wash glow size params (see the
    wash glow rebuild session above). Any future fixed-pixel param
    that's meant to look visually consistent across resolutions
    should follow this same `res_scale` multiplication pattern.
  - **Not yet scaled**: `overview_margin`, `overview_inset` — still
    raw pixel values. Untested at high supersample; likely need the
    same treatment if the overlay waveform is used at high
    `output_resolution`/`supersample`.
- **Added**: encoding params (`video_codec`, `video_preset`,
  `video_crf`, `pixel_format`, `audio_codec`, `audio_bitrate`),
  replacing hardcoded values in the final `ffmpeg` `subprocess.run`
  call. Purely a refactor — same defaults as before
  (`libx264`/`ultrafast`/`20`/`yuv420p`/`aac`/`192k`), just exposed as
  variables instead of inline literals.

## Session — configurable line count

- **Added**: `num_lines` (1-8) and `mirror_lines` (bool) params.
  Replaced the hardcoded 4-line primary/secondary blocks in
  `draw_square` with a generic radial line generator — angle 0 =
  bottom, evenly spaced clockwise around the square's centre point.
  At `num_lines=4`, `mirror_lines=True` this is mathematically
  identical to the old TRBL layout (verified against prior output —
  same 8 paths, same pixels).
  - The old hardcoded "PRIMARY FOUR LINES" / "COMPLEMENTARY FOUR
    LINES" blocks are gone. Any earlier changelog notes referring to
    those blocks by name describe code that no longer exists — the
    behaviour they fixed still holds, but the fix now lives inside
    `make_lines()` instead.
- **Confirmed**: `depth` still works exactly as before, just applied
  radially instead of per-edge.
  - `depth = 1` pivots every line through the shared centre point —
    at high `num_lines` this reads as an asterisk.
  - `depth < 1` offsets each line outward from centre by a fixed
    amount, in its own angle's direction — equal offsets at equal
    angles produce a regular polygon (a hexagon at `num_lines = 6`,
    depth 0.7).
  - `depth > 2` pushes a line's *rest* position past the far side of
    the square; individual waveform peaks can already overshoot the
    square at lower depth values, same as the original TRBL behaviour.
  - This all falls out of the existing `depth_amount` formula
    automatically — no special-casing needed per line count.
- **Tested**: `num_lines` at 1, 4, 6, 7 (mirrored and unmirrored) —
  all matched expected geometry, including the 7-line case, which has
  no axis alignment to fall back on and is the strongest confirmation
  the angle math is correct.
- Everything downstream of path generation (glow, crisp lines,
  opacity blend, wash glow, persistence, hue shift) is unchanged —
  none of it depends on how many paths exist or where they point, it
  just consumes whatever `paths` contains.

## Session — visual/behavioural additions

- **Added**: transient/snare detection (`transient_sensitivity`,
  `transient_boost`, `transient_decay`, `rolling_intensity`). Reacts to
  a sudden jump in intensity relative to a short rolling baseline,
  independent of absolute loudness — catches sharp hits that don't
  register as loud enough to trigger `hit_boost` on their own.
  - Bug found & fixed: the right-channel block was copy-pasted from
    the left and still referenced index `[0]` / `get_wave(0, ...)`
    throughout, and its final `draw_square()` call was still drawing
    the *left* square. The right square hadn't been reading real
    right-channel audio at all until this was caught.
  - Tuned `transient_sensitivity` from 0.04 (fired almost constantly
    during busy/rising sections) to 0.07 (real gaps during quiet
    sections, still catches genuine jumps).
- **Added**: ambient wash glow (`draw_wash_glow`) — a soft, drifting,
  pulsing/morphing blob that appears during sustained quiet passages.
  Uses a slow `ambient_level` average (not the fast per-frame
  `intensity`) so it only responds to genuinely sustained loudness/quiet,
  not individual hits.
  - Performance bug: uncapped radius/sigma produced a >300px blur
    sigma applied near-full-frame, taking render time from seconds to
    20+ minutes. Fixed with `wash_glow_max_radius` and
    `wash_glow_max_sigma` hard caps, plus cropping the blur to a local
    region instead of the full canvas.
  - Given independent left/right drift via `wash_glow_phase_offset_l/r`
    — previously both channels used identical sine/cosine phase and
    moved in perfect lockstep.
  - Given genuine shape morphing (not just uniform scale) via
    independent width/height pulses phase-shifted 90° apart.
    **Superseded** by the directional-pulse rebuild — see the wash
    glow rebuild session above.
- **Added**: dual overview waveform (`draw_overview`) — small, plain,
  undecorated reference line per channel, positioned in that channel's
  own square corner. Uses `wave_raw` (pre-gate) so it's unaffected by
  the amplitude suppression applied to the main visual.
  - Positioning bug (looked like an uneven margin) was actually a
    canvas-overflow bug: `S` was sized purely from height, and at a
    16:9 aspect ratio two squares that size didn't fit side by side,
    producing a negative `left_x`. Fixed by capping `S` against both
    available height and available width.
- **Added**: progress reporting (`% done`, elapsed, ETA) in the render loop.
- **Considered, not implemented**: near-peak rotation (rotate the
  rendered square ~1° at very high intensity). Decided against it —
  at 1° it's likely imperceptible against everything else already
  moving on screen (hue shift, persistence trail, wash glow drift),
  and rotating a layer whose primary/secondary lines are calculated
  to align precisely with the box edges risks visible seams/gaps at
  the corners for very little visual payoff. If revisited, a small
  continuous scale-pulse or a slow ongoing drift (same idea as the
  wash glow) is probably a better fit than a rare, tiny, discrete
  rotation.

## Session — brightness / dynamics

- **Added**: per-hit brightness boost (`hit_boost`, `brightness_curve`,
  `intensity_smoothing`) — baseline colour stays normal, hits push
  brightness above it (not below, as an earlier version did).
- **Added**: amplitude gate (`gate_ceiling`, `gate_curve`) replacing a
  flat `intensity * N` multiplier — a power curve lifts quiet/mid
  content faster than linear without dragging the true noise floor
  back up the way a bigger flat multiplier would.
- **Added**: visibility fade (`fade_floor`, `fade_ceiling`, opacity
  blend in `draw_square`) so near-silent moments fade the waveform
  toward invisible smoothly, rather than an abrupt on/off.
- **Fixed — major**: intensity was being computed from `smoothed`, the
  heavily lowpass-filtered audio array (`pre_sigma ≈ 79` samples),
  which strips most mid/high-frequency content before intensity is
  ever measured. Pad/ambient material that's genuinely audible at
  -20 to -30dB was reading as near-zero intensity because the filter
  had already deleted the frequency content carrying that material's
  energy. Fixed by measuring intensity from the raw `audio` array
  instead (both per-frame and in the `max_rms` reference scan).
  This was the single highest-impact fix of the session.
- **Fixed**: silence normalisation bug. Peak-normalising a genuinely
  near-silent file stretches its noise floor to fill the full -1..1
  range, since `np.max(np.abs(audio))` on a silent file just finds
  the loudest noise sample. A 20-second silent test file was producing
  visible waveform motion because of this. Fixed with `silence_floor`
  — only normalise if the file's peak exceeds a sane minimum.
- **Fixed**: same bug, one layer down, in `max_rms` — RMS of a silent
  window divided by the RMS of another near-silent window produces an
  inflated, essentially random ratio. Fixed with a floor on `max_rms`.

## Session — glow

- **Fixed — major**: the original glow block had `for path in paths:`
  outside the `if glow > 0:` guard, and the blur+blend running once
  *per path* instead of once total. This meant glow ran unconditionally
  (crashing when `glow == 0`, since `glow_layer` was never created) and
  compounded ~8 blur+blend passes per square per frame. It accidentally
  looked "strong" for the wrong reason. Fixed to run once per square:
  draw all paths onto `glow_layer`, blur once, blend once — with the
  blend strength (`glow` multiplier) increased to compensate for the
  lost accidental stacking.
- **Fixed**: glow at large `glow_width` was getting *fainter*, not
  stronger — Gaussian blur conserves total energy but spreads it
  thinner as radius grows, so a thin 2px source line blurred wide
  collapses to near-nothing. Fixed by scaling source line thickness
  (`source_thickness`) together with blur width, so there's enough
  "mass" for the blur to spread without diluting to invisible.

## Session — motion / colour

- **Added**: colour-shifting hue rotation over time (`hue_shift_rate`,
  `shift_hue`).
- **Fixed — recurring pattern**: both the persistence trail and the hue
  shift had the same class of bug — the *display-only* transformed
  frame (boosted via `trail_boost`, or hue-rotated via `shift_hue`) was
  being fed back into `previous_frame`, which is what the next frame's
  persistence blend reads from. This compounds every frame: hue rotates
  on top of an already-rotated trail, or brightness multiplies on top
  of an already-boosted trail, and within seconds either greys out
  (mismatched hues averaging toward grey) or blows out to solid white.
  Fixed both by keeping `previous_frame` in its original, untransformed
  state, and only applying `trail_boost`/`shift_hue` to the frame
  actually written to video.
- **Added**: persistence trail (`persistence`, `previous_frame`).

## Earlier — core shape

- **Fixed**: only 2 of the intended 4 waveform lines per pair were
  visible — the "secondary/complementary" lines were mathematically
  identical to the primary lines (vertically inverting depth twice
  cancels out). Fixed by mirroring the wave *in time*
  (`wave[::-1]`) for the secondary set, not just inverting depth again.
- Initial version: single square, primary lines only, no glow, no
  persistence, no colour shift, no dynamics.

## Traps worth remembering

A few bug classes have recurred more than once across sessions —
worth having in mind for future changes:

1. **Feeding a display-transformed frame back into an accumulator.**
   Anything computed for *this frame's display only* (hue shift, trail
   boost, rotation) must never be written into a value that persists
   to the next frame (`previous_frame`, `previous_wash_frame`). If it
   needs to carry forward, keep the *pre-transform* version. Note
   there are now two separate accumulators following this rule — the
   line frame's `previous_frame` and the wash's own
   `previous_wash_frame` — since the wash was decoupled into its own
   compositing layer.
2. **A function defined or edited in the wrong indentation scope.**
   Several times a fix looked correct in isolation but silently did
   nothing because it was nested inside another function (dead after
   a `return`, or scoped to a function that runs multiple times per
   frame) instead of being a top-level function. Since the module
   split, the equivalent trap is placing a function or edit in the
   wrong *file* — e.g. a drawing function ending up in `engine.py`
   instead of `effects.py` would still run, but would break the
   "engine holds state, effects are stateless" separation and make
   the next change harder to reason about.
3. **Editing the file while the old process is still running.** Python
   reads a `.py` file once, at launch. Edits made after that point
   don't affect the already-running process — always stop (Ctrl+C)
   and relaunch after saving changes, especially when a change doesn't
   seem to be taking effect.
4. **Unbounded blur radius/sigma, or unbounded blur *area*.**
   `cv2.GaussianBlur` cost scales roughly with sigma squared *and*
   with the pixel area it's applied to. Any effect whose radius or
   crop region derives from canvas or square size should have a hard
   cap on radius/sigma, AND should render/blur at a reduced
   resolution before scaling back up if it's meant to stay soft
   anyway (see `glow_downscale`, `wash_glow_downscale`). A generous
   crop with no downscale can still be slow even with correct radius
   caps — the wash glow's original `max_r * 2` crop padding
   demonstrated this even after the radius/sigma caps were already
   in place.
5. **Copy-pasted per-channel blocks.** The left/right channel blocks in
   the main loop are structurally identical except for their index
   (`0` vs `1`) and position (`left_x` vs `right_x`). When duplicating
   one to create the other, every `0`/`1` and `left`/`right` reference
   needs checking — a single leftover reference produces plausible
   output (no crash) while silently reading/drawing the wrong channel.
6. **A formula duplicated in two places will drift.** `diag_check()`
   keeps its own copy of the `ambient_glow_boost` quietness formula
   rather than reading it from `draw_square`/`effects.draw_square`.
   When the formula changed (the `ambient_glow_ceiling` fix), only one
   copy was updated at first, and the diagnostic silently kept
   reporting stale behaviour. Any param whose logic is mirrored in the
   diagnostics block needs both copies updated together.
7. **A fixed pixel value will look wrong at some resolution.** Several
   params were originally hardcoded in pixels and only "worked" because
   testing happened at 1080p: `glow_width`, `wash_glow_base_radius`/
   `_max_radius`/`_max_sigma`. Each needed a `res_scale`-multiplied
   copy once resolution became variable. `overview_margin` and
   `overview_inset` haven't been through this yet — treat any new
   pixel-based param as needing the same check before assuming it'll
   look right across resolutions.
8. **A value reaching a genuinely new state can surface old bugs.**
   The `int(...)` truncation on `glow_width_active` existed before the
   `ambient_glow_ceiling` fix, but rarely mattered because `quietness`
   almost never reached exactly `0`. Fixing the ceiling made `0` a
   normal, frequently-hit value, and that's what triggered the
   `GaussianBlur` crash. Worth remembering that a fix which changes
   *how often* a code path runs can expose bugs that were already
   there, just rarely exercised.
9. **A short-named module alias can shadow a local variable, or vice
   versa.** After the module split, `effects.py` imports `renderer as
   r`. An existing function unpacking `r, g, b`-style locals would
   silently shadow that import inside its own scope — no error, just
   `r` meaning something different than intended for the rest of that
   function. Worth a second look at variable names any time a
   function moves into a file with its own short-named imports (`p`,
   `r`, `a`, `fx` in this project).
10. **A render slowing down over time isn't necessarily a code
    problem.** A creeping per-batch slowdown (fast at the start of a
    render, slower by the end) was diagnosed as `ambient_glow_boost`
    growing glow size/blur during quiet passages — a real and worth-
    fixing issue — but a separate instance of the same *symptom* was
    actually low disk space (under 3% free), which degrades write
    throughput and risks swap. Same external-cause check is worth
    running before concluding a timing regression is a parameter or
    code issue: check free disk space and Activity Monitor's swap
    usage first, since both can produce a pattern that looks
    identical to a real render-logic slowdown.
