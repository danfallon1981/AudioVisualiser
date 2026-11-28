# ============================================================
# PARAMETERS
# ============================================================
# Every tunable value for the visualiser lives in this file.
# Nothing in here does any work — audio.py, renderer.py, effects.py
# and engine.py all `import parameters as p` and read values off it
# (e.g. p.glow_width). Change values here, then re-run main.py.
#
# Grouped in the same order as the original single-file script, so
# this should read the same as before, just without the code mixed in.
# ============================================================

# === -- FILES =================================== #
input_dir = "input"
output_dir = "output"

audio_path = f"{input_dir}/test-audio.wav"
out_path = f"{output_dir}/rendered_track.mp4"
temp = f"{output_dir}/_waveform_silent.mp4"


# === -- AUDIO ===================================== #
window = 0.028
# Audio represented by each frame, in seconds.
	# faster/more responsive movement > smoother/slower movement.
	# FRAME RATE CHANGE REMAINS THE SAME
# 8 parameter settings
	# 0.014 / 0.028 / 0.056 / 0.112 / 0.224 / 0.448 / 0.896 / 1.792
smoothing = 72
# Waveform smoothing.
	# More detailed/sharp > Smoother
# 16 parameter Settings
	# 12 / 24 / 36 / 48 / 60 / 72 / 84 / 96 / 108 / 120 / 132 / 144 / 156 / 168 / 180 / 192
points = 400
# Number of points used to draw the waveform.
# Higher = smoother/more detailed.
# Lower = more angular.


# === -- GEOMETRY =================================== #
depth = 0.471
# Maximum waveform travel into the square.
# 31 parameter settings (15 below 1,  15 above 1)
# 0.098, 0.195, 0.290, 0.383, 0.471, 0.556, 0.634, 0.707, 0.773, 0.831, 0.882, 0.924, 0.957, 0.981, 0.995, 1.000, 1.005, 1.019, 1.043, 1.076, 1.118, 1.169, 1.227, 1.293, 1.366, 1.444, 1.529, 1.617, 1.710, 1.805, 1.902
scale = 1
# Overall size of both squares.
# 1.0 = current size.
num_lines = 8
# Number of waveform lines arranged around the centre point.
# 1 = single line. 2 = adds a line opposite it. 4 = classic TRBL.
# Works for any value 1-16, evenly spaced starting from "bottom".
# (tested up to 8)
mirror_lines = True
# If True, adds a second set of num_lines lines using the
# time-reversed waveform at the same angles. False = half as
# many lines, no mirrored set.

# === -- BEAT PULSE ===================================== #
pulse_enable = True
# Turns the BPM-driven pulse on/off. Runs on a fixed clock from
# pulse_bpm — independent of the actual audio, so it drifts out of
# sync if pulse_bpm doesn't match the track exactly.
pulse_bpm = 75
# Tempo of the track, in beats per minute (quarter notes per minute).
pulse_note_value = "half"
# How often the pulse fires. One of:
# "whole" (once per bar), "half" (twice per bar), "quarter" (every
# beat), "eighth" (twice per beat), "sixteenth" (four times per beat).
pulse_time_sig_numerator = 4
# Beats per bar. Used only to find the downbeat (first beat of each
# bar) for the bigger pulse below. 4 = 4/4, 3 = 3/4, etc.
pulse_strength = 0.04
# How much `depth` is reduced at full pulse value. Lower depth means
# the line's rest position sits farther from centre, so this reads
# as the lines pushing outward on each hit.
# Safe range: 0.05-0.3 — much higher and the push starts to dominate
# over the waveform shape itself.
pulse_downbeat_boost = 1.4
# Multiplier on the pulse's peak value for the first beat of each
# bar, so downbeats read as visibly bigger. 1.0 = no difference.
pulse_decay = 0.5
# How fast the pulse eases back to baseline after firing — same
# pattern as transient_decay. Lower = snappier. Higher = more of a
# swell than a hit.




# === -- LINE and GLOW =============================== #
line = 2
# Main waveform line thickness.
# 0 / 1 / 2 / 3 / 4 / 5 / 6 / 7 / 8 
glow = 0.707
# Glow strength.
# 0 = no glow.
# 0.1 = subtle.
# 0.3+ = strong.
glow_width = 8
# Width of the glow line.
# 0 / 1 / 2 / 4 / 8 / 16
glow_downscale = 3
# Render the local line-glow crop (source lines + blur) at 1/N
# resolution before scaling back up, same principle as
# wash_glow_downscale. Both the crop size and blur sigma grow
# together during sustained quiet passages (ambient_glow_boost),
# which is what makes render time creep up toward quiet
# sections/outros — this keeps that growth cheap regardless of how
# big glow_width_active gets. 1 = off. Safe range: 2-5.


# === -- INTENSITY =================================== #
hit_boost = 1.805
# How much brighter hits get above normal.
# 1.0 = no boost, always normal brightness.
# 2.0 = hits render twice as bright as baseline.
brightness_curve = 2
# Shapes how intensity maps to boost.
# <1 = boost kicks in early, more things read as "hits".
# >1 = only strong hits get the boost, most of the waveform stays baseline.
intensity_smoothing = 2
# How many frames of lag smooth the brightness change.
# 1 = instant, may flicker.
# Higher = smoother, more lag behind the actual hit.
# Must never be 0 — decay = 1 - 1/intensity_smoothing divides by zero.


# === -- AMBIENT SMOOTHING ============================ #
ambient_smoothing = 90
# Long-window average used to detect sustained quiet passages.
# Higher = slower to react, smoother transitions into/out of pad sections.
# Must never be 0 — same division-by-zero pattern as intensity_smoothing.
ambient_glow_boost = 5
# How much wider glow gets during sustained quiet moments.
ambient_glow_brightness_boost = 1.5
# How much brighter the glow (not the crisp line) gets during
# sustained quiet moments, on top of the normal hit/transient
# brightness. 1.0 = no extra boost. 2.0 = twice as bright at the
# quietest points. Same pattern as trail_boost — multiplies on top
# of what's already there, doesn't replace it.
ambient_glow_ceiling = 0.18
# ambient_level at or above which ambient_glow_boost (and
# ambient_glow_brightness_boost) eases fully off, back to 1x.
# Without this, boost only fades out as ambient_level approaches
# 1.0 — which real tracks rarely reach, since that's relative to
# the single loudest moment in the whole file. Set this using the
# diagnostic ambient_level range printout as a guide: something
# below your track's typical loud-passage ambient_level, above its
# quiet-passage one. Starting guess based on a range of 0.03-0.26:
# somewhere around 0.12-0.18.


# === -- FADE and GATE ================================ #
fade_floor = 0.005
# Intensity level below which the waveform fades toward invisible.
# Below this, opacity ramps down to 0.
fade_ceiling = 0.38
# Intensity level at which the waveform reaches full opacity.
# Between fade_floor and fade_ceiling, opacity ramps smoothly.
# Must stay strictly greater than fade_floor.
gate_ceiling = 0.45
# Intensity level at which the wave reaches full amplitude.
gate_curve = 0.55
# <1 lifts quiet and mid content faster than linear.
# 1.0 = same as a straight multiplier.
# Lower values (0.4-0.5) pull soft real sound up more aggressively
# without dragging the noise floor up as much as a bigger multiplier would.


# === -- AMBIENT WASH ================================== #
wash_glow_enable = True
wash_glow_max_strength = 0.383
# Peak opacity of the wash during the quietest moments.
wash_glow_min_ambient = 0.25
# Ambient level below which the wash starts appearing at all.

wash_glow_max_sigma = 40
# Hard ceiling on blur softness, regardless of square size.
# Keeps render time predictable even at large canvas sizes.
wash_glow_max_radius = 450

wash_glow_base_radius = 250
# Base size of the wash glow blob, before pulsing.
wash_glow_pulse_amount = 0.707
# How much each direction (top/right/bottom/left) shrinks/expands
# from base size. 0.15 = subtle breathing. 0.5 = dramatic swell.
wash_glow_pulse_speed = 0.02
# Cycles per second of the shrink/expand pulse.

wash_glow_phase_offset_l = 0.0
wash_glow_phase_offset_r = 3.7
# Starting offset (seconds) so left/right don't begin in sync.
wash_glow_speed_mult_l = 1.5
wash_glow_speed_mult_r = 0.35
# Cycle SPEED per channel, not just starting offset. A fixed phase
# offset alone keeps L and R locked at the same relationship forever,
# just shifted in time. Different speeds mean their growth/shrink
# timing drifts in and out of sync continuously, so they don't always
# move together, which is the actual behaviour we're after.

wash_glow_downscale = 8
# Render the wash blob and blur at 1/N resolution before scaling back
# up. Blur cost scales with area, so a 4x downscale cuts the pixel
# count blurred by roughly 16x, with no visible quality loss since
# the wash is already a soft, low-detail shape. 1 = off (full res).
# Safe range: 2-6. Higher = faster, but a blocky edge starts to show
# above ~8 on a small blob.

wash_glow_stretch_boost = 2.8
# Exaggerates the difference between each direction's radius and
# their shared average, so growth reads as elongation/skew rather
# than a circle breathing in and out. 1.0 = no change (raw radii).
# Higher = more extreme stretch. Safe range: 1.0-3.0.
wash_glow_lobe_sharpness = 4.6
# Controls how sharply the blob's edge transitions between each
# direction's radius, rather than smoothly interpolating toward a
# circle. 1.0 = original smooth blend. Higher = each direction's
# influence stays closer to its own axis, giving sharper lobes.
# Safe range: 1.0-4.0.

wash_glow_intensity_scale = 0.25
# Fractional size bump applied to the whole wash blob, scaling with
# per-frame intensity (the same smoothed signal driving hit_boost on
# the crisp lines). 0.05 = blob grows up to 5% at full intensity.
# 0 = off.
wash_glow_transient_brightness_boost = 2.6
# Brightness flash applied to the wash during a transient spike, on
# top of its normal ambient-driven opacity. 1.0 = no extra boost.
# Uses the same transient_pulse signal (and decay curve) that drives
# transient_boost on the crisp lines. Safe range: 1.0-3.0.


# === -- MOTION ========================================= #
persistence = 0.773
# Previous-frame persistence.
# 0.0 = no trail.
# 0.1 = subtle trail.
# 0.3 = obvious trail.
# 0.7+ = heavy persistence.
# Do not set to exactly 1.0 — the frame freezes permanently.
trail_boost = 1.076
# Multiplier applied to the persistence trail after blending.
# 1.0 = no boost.
# 1.5 = 50% brighter.
# 2.0+ = strong, may start clipping to white.


# === -- COLOUR ========================================= #
colour_line = (120, 120, 255)
colour_glow = (45, 255, 90)
wash_glow_color = (60, 180, 140)
# BGR. Deliberately separate from your line/glow colours.
hue_shift_rate = 10
# Degrees of hue rotation per second (0-360 scale).
# 0 = no shift.
# 30 = full colour cycle roughly every 12 seconds.
# Higher = faster cycling.
wash_glow_hue_shift_rate = 5
# Degrees/second the wash's OWN base colour slowly cycles through.
# Fully independent of the whole-frame hue_shift_rate — the wash is
# composited after that global shift, so it never passes through it.
# 0 = wash colour stays fixed at wash_glow_color.
wash_glow_hue_shift_mult_l = 1.0
wash_glow_hue_shift_mult_r = 1.6
# Per-channel multiplier on wash_glow_hue_shift_rate. Different RATES,
# not just a different starting point, so L and R drift in and out of
# colour sync continuously instead of staying at a fixed offset forever.


# === -- TRANSIENT SPIKES =============================== #
transient_sensitivity = 0.0707
# Minimum jump in intensity, relative to a short rolling average,
# needed to register as a transient hit. Lower = more sensitive,
# catches softer snare-like hits. Higher = only sharp jumps register.
transient_boost = 2.828
# Extra brightness applied briefly when a transient fires.
transient_decay = 0.707
# How fast the transient flash fades per frame after firing.
# Lower = snappier, shorter flash. Higher = lingers longer.
rolling_decay = 0.95
# How fast the rolling baseline itself adapts. Higher = baseline
# adapts slowly, more sensitive to sudden changes against it.


# === -- OVERLAY REFERENCE WAVEFORM ====================== #
show_overview = False
# Small reference waveform, bottom-right corner. True/False.
overview_size_pct = 0.15
# Max size of the overview square, as a fraction of the shorter screen dimension.
overview_margin = 15
# Distance from the screen edges.
overview_bg_opacity = 0.05
# Background box opacity behind each reference waveform.
overview_inset = 10
# Padding between the background box edge and the waveform line itself.
overview_temporal_smooth = 0.6
# How much each frame blends with the previous overview shape.
# 0 = no smoothing, full new shape each frame.
# 0.5 = eased halfway between old and new.
# 0.8 = heavy lag, very slow to react.
# Do not set to exactly 1.0 — same freeze risk as persistence.


# === -- RENDERING ======================================== #
fps = 30
# Frames rendered per second.

output_resolution = 1080
# Final output height, in pixels. One of: 480, 720, 1080, 1440 (2K),
# 2160 (4K). Width is derived automatically to keep 16:9.

supersample = 2
# Render internally at this multiple of output_resolution, then
# downscale to the final size for cleaner antialiasing.
# 1 = off (render directly at output size, fastest).
# 2 = render at 2x then downscale. Meaningfully slower — test on a
#     short clip before committing to a full render.

test_frame_limit = None
# Caps n_frames during test renders so a short clip renders fast
# instead of processing the whole track. Set to None to render the
# full track at its natural length. Was previously a commented-out
# line in the render setup ("# n_frames = min(n_frames, 300)") —
# now a proper toggle instead of something you comment/uncomment
# by hand.


# === -- ENCODING ========================================== #
# (ffmpeg mux step, run by renderer.mux_audio())
video_codec = "libx264"
video_preset = "ultrafast"
# x264 speed/size tradeoff, slowest to fastest:
# veryslow, slower, slow, medium, fast, faster, veryfast, superfast, ultrafast.
# Slower = smaller file at equal quality, but longer to encode.
video_crf = 20
# Quality — lower is better/larger file. 18-23 is a common
# visually-lossless range for x264.
pixel_format = "yuv420p"
# Keep this — it's what most players/platforms expect.
audio_codec = "aac"
audio_bitrate = "192k"


# === -- AUDIO (SETUP) ====================================== #
silence_floor = 0.01
# If the entire file's loudest sample is below this, treat it as
# silence and don't normalise, since normalising noise-floor-only
# audio amplifies that noise up to fill the full range.


# === -- DIAGNOSTICS ========================================= #
DIAGNOSTICS_ENABLE = False
# Prints a line every time one of the tracked params crosses its
# activation threshold — state CHANGES only, not every frame it's
# active, so a short test clip stays readable. Set False to fully
# disable with no effect on rendering.

diag_hit_boost_threshold = 0.05
# hit_boost's brightness contribution is continuous (nonzero at any
# intensity > 0), so "activated" here means "contributing at least
# this much extra brightness" on top of baseline.

diag_ambient_glow_threshold = 0.10
# Same idea for ambient_glow_boost — "activated" means glow is at
# least this much wider than its unboosted base width.
