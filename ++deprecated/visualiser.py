import os
import subprocess
import colorsys
import numpy as np
import soundfile as sf
import cv2
from scipy.ndimage import gaussian_filter1d
# ============================================================
# V1.0 — AUDIO WAVEFORM VISUALISER
# ============================================================
#
# Two independent waveform squares:
#   LEFT  = audio channel 1
#   RIGHT = audio channel 2
#
#   Each square contains:
#       - 4 primary waveform lines
#       - 4 complementary/reverse waveform lines
#       - optional reference waveform
# 
# ============================================================


# ============== FILES ======================================= # 
audio_path = "test-audio.wav"
out_path = "rendered_track.mp4"
temp = "_waveform_silent.mp4"

# === PARAMETERS ============================================= #
# === -- AUDIO ================================== #

window = 0.055
# Audio represented by each frame, in seconds.
# Smaller = faster/more responsive movement.
# Larger = smoother/slower movement.
smoothing = 85
# Waveform smoothing.
# Smaller = more detailed/sharp.
# Larger = smoother.
points = 400
# Number of points used to draw the waveform.
# Higher = smoother/more detailed.
# Lower = more angular.


# === -- GEOMETRY =============================== #
depth = 0.853
# Maximum waveform travel into the square.
# 0.5 = half the square.
# 1.0 = full square.
scale = 1
# Overall size of both squares.
# 1.0 = current size.
num_lines = 5
# Number of waveform lines arranged around the centre point.
# 1 = single line. 2 = adds a line opposite it. 4 = classic TRBL.
# Works for any value 1-8, evenly spaced starting from "bottom".
mirror_lines = True
# If True, adds a second set of num_lines lines using the
# time-reversed waveform at the same angles. False = half as
# many lines, no mirrored set.


# === -- LINE and GLOW ========================== #
line = 2
# Main waveform line thickness.
glow = 0.707
# Glow strength.
# 0 = no glow.
# 0.1 = subtle.
# 0.3+ = strong.
glow_width = 8
# Width of the glow line.


# === -- INTENSITY ============================== #
hit_boost = 2.828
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
# alongside intensity_smoothing


# === -- AMBIENT SMOOTHING ====================== #
ambient_smoothing = 90
# Long-window average used to detect sustained quiet passages.
# Higher = slower to react, smoother transitions into/out of pad sections.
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


# === -- FADE and GATE ========================== #
fade_floor = 0.003
# Intensity level below which the waveform fades toward invisible.
# Below this, opacity ramps down to 0.
fade_ceiling = 0.28
# Intensity level at which the waveform reaches full opacity.
# Between fade_floor and fade_ceiling, opacity ramps smoothly.
gate_ceiling = 0.35
# Intensity level at which the wave reaches full amplitude.
gate_curve = 0.45
# <1 lifts quiet and mid content faster than linear.
# 1.0 = same as a straight multiplier.
# Lower values (0.4-0.5) pull soft real sound up more aggressively
# without dragging the noise floor up as much as a bigger multiplier would.


# === -- AMBIENT WASH =========================== # 
wash_glow_enable = True
wash_glow_max_strength = 0.383
# Peak opacity of the wash during the quietest moments.
wash_glow_min_ambient = 0.25
# Ambient level below which the wash starts appearing at all.


wash_glow_max_sigma = 40
# Hard ceiling on blur softness, regardless of square size.
# Keeps render time predictable even at large canvas sizes.
wash_glow_max_radius = 350

wash_glow_base_radius = 150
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

wash_glow_downscale = 6
# Render the wash blob and blur at 1/N resolution before scaling back
# up. Blur cost scales with area, so a 4x downscale cuts the pixel
# count blurred by roughly 16x, with no visible quality loss since
# the wash is already a soft, low-detail shape. 1 = off (full res).
# Safe range: 2-6. Higher = faster, but a blocky edge starts to show
# above ~8 on a small blob.

wash_glow_stretch_boost = 1.8
# Exaggerates the difference between each direction's radius and
# their shared average, so growth reads as elongation/skew rather
# than a circle breathing in and out. 1.0 = no change (raw radii).
# Higher = more extreme stretch. Safe range: 1.0-3.0.

wash_glow_lobe_sharpness = 2.2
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


# === -- MOTION ================================= #
persistence = 0.81
# Previous-frame persistence.
# 0.0 = no trail.
# 0.1 = subtle trail.
# 0.3 = obvious trail.
# 0.7+ = heavy persistence.
trail_boost = 1.06
# Multiplier applied to the persistence trail after blending.
# 1.0 = no boost.
# 1.5 = 50% brighter.
# 2.0+ = strong, may start clipping to white.


# === -- COLOUR ================================= #
colour_line = (120, 120, 255)
colour_glow = (45, 255, 90) 
wash_glow_color = (60, 180, 140)
# BGR. Deliberately separate from your line/glow colours.
hue_shift_rate = 10
# Degrees of hue rotation per second (0–360 scale).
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



# === -- TRANSIENT SPIKES ======================= #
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


# === -- OVERLAY REFERENCE WAVEFORM ============= #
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


# === -- RENDERING ============================== #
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


# === -- ENCODING =============================== #
# (ffmpeg mux step, at the end of the script) === #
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


# === -- AUDIO ================================== #
silence_floor = 0.01
# If the entire file's loudest sample is below this, treat it as
# silence and don't normalise, since normalising noise-floor-only
# audio amplifies that noise up to fill the full range.


# ============================================================ #


# === CONFIGURATIONS ========================================= #

# ------------------------------------------------------------
# DIAGNOSTICS
# ------------------------------------------------------------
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


# === -- AUDIO SETUP ============================ #
audio, sr = sf.read(
    audio_path,
    always_2d=True
)
audio = audio.astype(np.float32)
peak = np.max(np.abs(audio))


if peak > silence_floor:
    audio /= peak

duration = len(audio) / sr
n_frames = int(
    round(duration * fps)
)

n_frames = min(n_frames, 300)  # TEMPORARY — use for testing purposes

# === CANVAS =================================================== #
_RESOLUTIONS = {
    480:  (854, 480),
    720:  (1280, 720),
    1080: (1920, 1080),
    1440: (2560, 1440),
    2160: (3840, 2160),
}
if output_resolution not in _RESOLUTIONS:
    raise ValueError(
        f"output_resolution must be one of {sorted(_RESOLUTIONS)}, "
        f"got {output_resolution}"
    )

out_W, out_H = _RESOLUTIONS[output_resolution]

# Internal render size = final output size × supersample factor.
# All geometry below is calculated at THIS size. Frames get
# downscaled to (out_W, out_H) right before they're written to video.
W = out_W * supersample
H = out_H * supersample

# margin/gap were tuned by eye at 1080p — scale them so the same
# visual proportions hold at any output_resolution/supersample combo.
res_scale = H / 1080
margin = int(50 * res_scale)
gap = int(50 * res_scale)
scaled_glow_width = glow_width * res_scale
scaled_wash_glow_base_radius = wash_glow_base_radius * res_scale
scaled_wash_glow_max_radius = min(wash_glow_max_radius * res_scale, 500)
scaled_wash_glow_max_sigma = min(wash_glow_max_sigma * res_scale, 60)
# Absolute ceilings on top of the res_scale multiplication — without
# these, a high output_resolution/supersample combo could scale the
# wash back into a near-full-frame, large-sigma blur, the exact
# performance problem the original caps were built to prevent (see
# CHANGELOG). These numbers are a reasonable starting guess, not
# precisely tested — treat as a safety net, tune down if 4K/ss2+
# renders still feel slow specifically on the wash step.

base_square = H - (margin * 2)
max_width_per_square = (W - gap) / 2 - margin
S = int(min(base_square, max_width_per_square) * scale)

left_x = int(
    (W - (S * 2) - gap) / 2
)
right_x = (
    left_x
    + S
    + gap
)
top_y = int(
    (H - S) / 2
)

overview_size = int(S * overview_size_pct)
# Overview size is relative to the waveform squares,
# since it's sitting inside their footprint, not the full screen.

overview_y = top_y + S - overview_size - overview_margin

overview_x_l = left_x + overview_margin
overview_x_r = right_x + S - overview_size - overview_margin



# ============================================================
# AUDIO PROCESSING
# ============================================================
window_n = int(
    window * sr
)
# Initial light smoothing applied to the audio.
pre_sigma = sr * 0.0018
# Additional waveform smoothing.
post_sigma = smoothing
smoothed = np.empty_like(audio)
for ch in range(audio.shape[1]):
    smoothed[:, ch] = gaussian_filter1d(
        audio[:, ch],
        pre_sigma
    )
# Find the loudest RMS window across the whole track,
# so intensity scales 0..1 relative to the track's own loudest moment.
probe_hop = max(1, window_n // 4)
max_rms = 1e-6
for start in range(0, len(audio) - window_n, probe_hop):
    seg = audio[start:start + window_n]
    r = np.sqrt(np.mean(seg ** 2))
    if r > max_rms:
        max_rms = r

max_rms = max(max_rms, 0.001)
# If the loudest RMS window in the whole track never exceeds this,
# treat the track as silent rather than letting intensity be computed
# as a ratio of two near-zero, essentially random noise values.

# ============================================================
# GET WAVEFORM
# ============================================================
def get_wave(ch, frame):
    centre = int(frame * sr / fps)
    idx = np.arange(centre - window_n // 2, centre + window_n // 2)
    idx = np.clip(idx, 0, len(smoothed) - 1)

    segment = smoothed[idx, ch]

    # Intensity measured from the RAW audio, not the heavily
    # lowpass-filtered 'smoothed' array, so mid/high-frequency
    # content (pads, shimmer) isn't invisible to loudness detection.
    raw_segment = audio[idx, ch]
    intensity = np.sqrt(np.mean(raw_segment ** 2)) / max_rms
    intensity = min(intensity, 1.0)

    # Resample waveform to requested number of points.
    wave = np.interp(
        np.linspace(0,1,points),
        np.linspace(0,1,len(segment)),
        segment
    )
    # Smooth the resulting waveform.
    wave = gaussian_filter1d(
        wave,
        post_sigma
    )
    # Normalise waveform.
    m = np.max(
        np.abs(wave)
    )
    if m > 1e-6:
        wave /= m

    wave = np.sign(wave) * np.abs(wave) ** 0.7
    wave_raw = wave.copy()
    wave_gate = min((intensity / gate_ceiling) ** gate_curve, 1.0) if gate_ceiling > 0 else 1.0
    wave = wave * wave_gate


    return wave, intensity, wave_raw

 

# ============================================================
# HUE SHIFT
# ============================================================
def shift_hue(img, degrees):
    # OpenCV hue runs 0–179, not 0–360, so halve the input.
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.int16)
    hsv[..., 0] = (hsv[..., 0] + int(degrees / 2)) % 180
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

# wash shift

def shift_color_hue(bgr, degrees):
    # Rotates a single BGR colour tuple's hue by the given degrees
    # (0-360 scale). Used for the wash glow's own slow colour drift,
    # separate from shift_hue() which rotates a whole frame.
    b, g, r = [c / 255.0 for c in bgr]
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    h = (h + degrees / 360.0) % 1.0
    r2, g2, b2 = colorsys.hsv_to_rgb(h, s, v)
    return (int(b2 * 255), int(g2 * 255), int(r2 * 255))

# ============================================================
# DRAW ONE SQUARE
# ============================================================
def draw_square(
    img,
    x0,
    y0,
    size,
    wave, 
    intensity,
    ambient_level,
    transient
):

    # Fade opacity: 0 when intensity is below fade_floor,
    # 1 when intensity reaches fade_ceiling, smooth ramp between.
    if intensity <= fade_floor:
        opacity = 0.0
    elif intensity >= fade_ceiling:
        opacity = 1.0
    else:
        opacity = (intensity - fade_floor) / (fade_ceiling - fade_floor)

    if opacity <= 0.0:
        return  # nothing to draw, skip entirely

    layer = np.zeros_like(img)

    brightness = 1.0 + (hit_boost - 1.0) * (min(intensity, 1.0) ** brightness_curve)
    brightness += (transient_boost - 1.0) * transient

    quietness = 1.0 - min(ambient_level / ambient_glow_ceiling, 1.0) if ambient_glow_ceiling > 0 else 1.0
    glow_brightness = brightness * (1.0 + (ambient_glow_brightness_boost - 1.0) * quietness)

    line_color = tuple(min(int(c * brightness), 255) for c in (120, 120, 255))
    glow_color = tuple(min(int(c * glow_brightness), 255) for c in (45, 255, 90))

    glow_width_active = max(1, int(scaled_glow_width * (1 + (ambient_glow_boost - 1) * quietness)))
    
    # Convert -1..1 waveform into
    # inward depth from 0..maximum depth.
    depth_amount = (
        ((wave + 1.0) / 2.0)
        * (depth * size)
    )
    # Mirror set: wave reversed left-to-right (time axis flipped)
    reversed_wave = wave[::-1]
    depth_amount_rev = ((reversed_wave + 1.0) / 2.0) * (depth * size)

    # Position along each line, centred on 0 so lines pivot
    # around the square's centre point.
    along = np.linspace(0, size, len(wave), dtype=np.float32)
    lateral = along - size / 2.0

    cx = x0 + size / 2.0
    cy = y0 + size / 2.0
    count = max(1, min(8, int(num_lines)))

    # --------------------------------------------------------
    # GENERIC RADIAL LINE SET
    # angle 0 = bottom, increasing clockwise, evenly spaced.
    # At count=4 this reduces to the original TRBL positions.
    # --------------------------------------------------------
    def make_lines(depth_amt):
        lines = []
        for k in range(count):
            theta = np.radians(k * (360.0 / count))
            dx, dy = np.sin(theta), np.cos(theta)      # radial direction
            px, py = np.cos(theta), -np.sin(theta)     # perpendicular (along the line)
            radial = size / 2.0 - depth_amt
            x = cx + dx * radial + px * lateral
            y = cy + dy * radial + py * lateral
            lines.append(np.column_stack((x, y)))
        return lines

    paths = make_lines(depth_amount)
    if mirror_lines:
        paths = paths + make_lines(depth_amount_rev)

    # ========================================================
    # GLOW — cropped to a local region around the square instead
    # of blurred across the full canvas. GaussianBlur cost scales
    # with pixel area, and at supersample=2+ the full canvas is
    # millions of pixels being blurred twice per frame (once per
    # square) for a glow that only ever appears near the square
    # itself. Same bottleneck class the wash glow had before it
    # was cropped — this closes the same gap here.
    #
    # Blending onto `region` (a slice of `layer`) instead of `img`
    # also fixes a separate bug: the old version blended glow_layer
    # against the whole accumulated `img` and wrote that into
    # `layer`, so `layer` held a full copy of the frame-so-far plus
    # glow — then got composited onto `img` a second time at the
    # end of the function, doubling up brightness every square,
    # every frame.
    # ========================================================
    if glow > 0:
        source_thickness = max(2, int(glow_width_active / 3))
        # Lines can overshoot the square's own edges (corner-reaching
        # lateral offset, depth > 1 pushing rest position outward),
        # so pad generously: ~0.35x size covers worst-case overshoot,
        # plus margin for the blur itself to spread into.
        pad = int(size * 0.35 + glow_width_active * 3)
        gx0, gy0 = int(x0 - pad), int(y0 - pad)
        gx1, gy1 = int(x0 + size + pad), int(y0 + size + pad)
        gx0c, gy0c = max(gx0, 0), max(gy0, 0)
        gx1c, gy1c = min(gx1, img.shape[1]), min(gy1, img.shape[0])

        if gx1c > gx0c and gy1c > gy0c:
            glow_layer = np.zeros((gy1c - gy0c, gx1c - gx0c, 3), dtype=np.uint8)
            for path in paths:
                local_path = path.copy()
                local_path[:, 0] -= gx0c
                local_path[:, 1] -= gy0c
                cv2.polylines(
                    glow_layer,
                    [np.round(local_path).astype(np.int32)],
                    False,
                    glow_color,
                    source_thickness,
                    lineType=cv2.LINE_AA
                )
            glow_layer = cv2.GaussianBlur(glow_layer, (0, 0), sigmaX=glow_width_active / 2)
            region = layer[gy0c:gy1c, gx0c:gx1c]
            cv2.addWeighted(glow_layer, glow * 1.8, region, 1.0, 0, region)

    # ========================================================
    # CRISP LINES
    # ========================================================
    for path in paths:
        cv2.polylines(
            layer,
            [np.round(path).astype(np.int32)],
            False,
            line_color,
            line,
            lineType=cv2.LINE_AA
        )
    cv2.addWeighted(layer, opacity, img, 1.0, 0, img)

# ===
# Wash Glow 
# ===

def draw_wash_glow(img, x0, y0, size, ambient_level, frame_no, phase_offset=0.0, speed_mult=1.0, hue_mult=1.0, intensity=0.0, transient=0.0):
    quietness = 1.0 - min(ambient_level / wash_glow_min_ambient, 1.0) if wash_glow_min_ambient > 0 else 0.0
    if quietness <= 0:
        return

    # Anchored on the square's centre point, same pivot as the
    # waveform lines. No positional drift.
    cx = x0 + size / 2.0
    cy = y0 + size / 2.0

    t = frame_no / fps

    if wash_glow_hue_shift_rate != 0:
        hue_deg = (t + phase_offset) * wash_glow_hue_shift_rate * hue_mult
        current_wash_color = shift_color_hue(wash_glow_color, hue_deg)
    else:
        current_wash_color = wash_glow_color

    # Four cardinal directions, each with its own fixed phase offset
    # so the blob grows unevenly per side instead of pulsing as a
    # uniform circle.
    dir_phases = {"top": 0.0, "right": 1.7, "bottom": 3.1, "left": 4.6}

    raw_radius = {}
    for name, dp in dir_phases.items():
        cycle = (t * speed_mult + phase_offset) * wash_glow_pulse_speed * 2 * np.pi + dp
        pulse = 1.0 + wash_glow_pulse_amount * np.sin(cycle)
        raw_radius[name] = scaled_wash_glow_base_radius * max(pulse, 0.15)

    mean_r = sum(raw_radius.values()) / 4.0
    intensity_mult = 1.0 + wash_glow_intensity_scale * min(intensity, 1.0)

    dir_radius = {}
    for name, r in raw_radius.items():
        stretched = mean_r + (r - mean_r) * wash_glow_stretch_boost
        stretched = max(stretched, scaled_wash_glow_base_radius * 0.1)
        stretched *= intensity_mult
        dir_radius[name] = min(stretched, scaled_wash_glow_max_radius)

    max_r = max(dir_radius.values())

    # Sample points around a circle, blending the four directional
    # radii by angular closeness (raised to lobe_sharpness so the
    # blend stays closer to each axis instead of smoothing evenly),
    # to build a blob that bulges unevenly per side.
    n_pts = 32
    pts = np.zeros((n_pts, 2), dtype=np.float32)
    for k in range(n_pts):
        theta = 2 * np.pi * k / n_pts
        dx, dy = np.cos(theta), np.sin(theta)
        w_top = max(0.0, -dy) ** wash_glow_lobe_sharpness
        w_bottom = max(0.0, dy) ** wash_glow_lobe_sharpness
        w_right = max(0.0, dx) ** wash_glow_lobe_sharpness
        w_left = max(0.0, -dx) ** wash_glow_lobe_sharpness
        wsum = w_top + w_bottom + w_right + w_left
        r = (
            w_top * dir_radius["top"]
            + w_bottom * dir_radius["bottom"]
            + w_right * dir_radius["right"]
            + w_left * dir_radius["left"]
        ) / wsum
        pts[k, 0] = cx + dx * r
        pts[k, 1] = cy + dy * r

    sigma = min(max_r * 0.6, scaled_wash_glow_max_sigma)
    sigma = max(sigma, 1)

    pad = int(max_r + sigma * 3)
    rx0, ry0 = int(cx - pad), int(cy - pad)
    rx1, ry1 = int(cx + pad), int(cy + pad)
    rx0c, ry0c = max(rx0, 0), max(ry0, 0)
    rx1c, ry1c = min(rx1, img.shape[1]), min(ry1, img.shape[0])
    if rx1c <= rx0c or ry1c <= ry0c:
        return

    region_w = rx1c - rx0c
    region_h = ry1c - ry0c

    down = max(1, wash_glow_downscale)
    small_w = max(1, region_w // down)
    small_h = max(1, region_h // down)

    small = np.zeros((small_h, small_w, 3), dtype=np.uint8)
    small_pts = pts.copy()
    small_pts[:, 0] = (small_pts[:, 0] - rx0c) / down
    small_pts[:, 1] = (small_pts[:, 1] - ry0c) / down
    cv2.fillPoly(small, [np.round(small_pts).astype(np.int32)], current_wash_color)

    small_sigma = max(sigma / down, 1)
    small = cv2.GaussianBlur(small, (0, 0), sigmaX=small_sigma)

    local = cv2.resize(small, (region_w, region_h), interpolation=cv2.INTER_LINEAR)

    transient_flash = 1.0 + (wash_glow_transient_brightness_boost - 1.0) * transient
    strength = wash_glow_max_strength * quietness * transient_flash
    region = img[ry0c:ry1c, rx0c:rx1c]
    cv2.addWeighted(local, strength, region, 1.0, 0, region)

# ============================================================
# DRAW OVERVIEW WAVEFORM (plain reference, no effects)
# ============================================================
def draw_overview(
    img, 
    wave, 
    x0, 
    y0, 
    size, 
    prev_wave
):
    # Temporal smoothing: blend this frame's wave with last frame's.
    if prev_wave is not None:
        wave = wave * (1 - overview_temporal_smooth) + prev_wave * overview_temporal_smooth

    # Background box, blended at low opacity.
    overlay = img.copy()
    cv2.rectangle(
        overlay,
        (x0, y0),
        (x0 + size, y0 + size),
        (255, 255, 255),
        -1
    )
    cv2.addWeighted(overlay, overview_bg_opacity, img, 1 - overview_bg_opacity, 0, img)

    # Line drawn inset from the box edges.
    inner_x0 = x0 + overview_inset
    inner_size = size - overview_inset * 2
    along = np.linspace(0, inner_size, len(wave), dtype=np.float32)
    y = y0 + size / 2 - wave * (inner_size / 2 * 0.9)
    pts = np.column_stack((inner_x0 + along, y))
    cv2.polylines(
        img,
        [np.round(pts).astype(np.int32)],
        False,
        (255, 255, 255),
        1,
        lineType=cv2.LINE_AA
    )

    return wave  # smoothed version, becomes next frame's prev_wave

# ============================================================
# VIDEO
# ============================================================
writer = cv2.VideoWriter(
    temp,
    cv2.VideoWriter_fourcc(
        *"mp4v"
    ),
    fps,
    (out_W, out_H)
)
# ============================================================
# FRAME RENDERING
# ============================================================
previous_frame = np.zeros(
    (H, W, 3),
    dtype=np.uint8
)

previous_wash_frame = np.zeros(
    (H, W, 3),
    dtype=np.uint8
)
# Separate accumulator so the wash's persistence/trail is independent
# of the line frame's — needed because the wash now composites AFTER
# hue_shift, so it can't share the lines' buffer any more.

smoothed_intensity = [0.0, 0.0]
decay = 1 - 1 / intensity_smoothing

ambient_level = [0.0, 0.0]
ambient_decay = 1 - 1 / ambient_smoothing

rolling_intensity = [0.0, 0.0]
transient_pulse = [0.0, 0.0]


# ============================================================
# DIAGNOSTICS STATE (only used if DIAGNOSTICS_ENABLE)
# ============================================================
if DIAGNOSTICS_ENABLE:
    diag_state = {
        "hit_boost":    [False, False],
        "ambient_glow": [False, False],
        "gate_ceiling": [False, False],
        "fade_floor":   [False, False],
        "fade_ceiling": [False, False],
        "transient":    [False, False],
        "wash_glow":    [False, False],
    }

    diag_ambient_range = {0: [1.0, 0.0], 1: [1.0, 0.0]}  # [min, max] per channel

    def diag_check(ch, ch_name, frame_no, intensity_raw, smoothed_int, ambient_lvl, onset):
        diag_ambient_range[ch][0] = min(diag_ambient_range[ch][0], ambient_lvl)
        diag_ambient_range[ch][1] = max(diag_ambient_range[ch][1], ambient_lvl)
        hit_contribution = (hit_boost - 1.0) * (min(smoothed_int, 1.0) ** brightness_curve)
        now_hit = hit_contribution > diag_hit_boost_threshold

        quietness = 1.0 - min(ambient_lvl / ambient_glow_ceiling, 1.0) if ambient_glow_ceiling > 0 else 1.0
        glow_mult = 1.0 + (ambient_glow_boost - 1.0) * quietness
        now_ambient_glow = (glow_mult - 1.0) > diag_ambient_glow_threshold

        now_gate = intensity_raw < gate_ceiling
        now_fade_floor = smoothed_int <= fade_floor
        now_fade_ceiling = smoothed_int >= fade_ceiling
        now_transient = onset > transient_sensitivity
        now_wash = ambient_lvl < wash_glow_min_ambient

        checks = [
            ("hit_boost",    now_hit,          f"contribution={hit_contribution:.3f}"),
            ("ambient_glow", now_ambient_glow, f"width x{glow_mult:.2f}"),
            ("gate_ceiling", now_gate,         f"intensity={intensity_raw:.4f}"),
            ("fade_floor",   now_fade_floor,   f"intensity={smoothed_int:.4f}"),
            ("fade_ceiling", now_fade_ceiling, f"intensity={smoothed_int:.4f}"),
            ("transient",    now_transient,    f"onset={onset:.4f}"),
            ("wash_glow",    now_wash,         f"ambient={ambient_lvl:.4f}"),
        ]

        for key, now_active, detail in checks:
            if now_active != diag_state[key][ch]:
                state_word = "ON " if now_active else "off"
                print(f"[DIAG] frame {frame_no:4d} {ch_name} {key:14s} {state_word}  {detail}")
                diag_state[key][ch] = now_active

overview_prev = [None, None]


for frame_no in range(n_frames):
    if frame_no % 30 == 0 or frame_no == n_frames - 1:
        pct = (frame_no + 1) / n_frames * 100
        print(f"Rendering: {pct:5.1f}%  (frame {frame_no+1}/{n_frames})", end="\r")

    frame = np.zeros(
        (H, W, 3),
        dtype=np.uint8
    )
    # --------------------------------------------------------
    # LEFT SQUARE — CHANNEL 1
    # --------------------------------------------------------
    wave_l, intensity_l, wave_raw_l = get_wave(0, frame_no)
    smoothed_intensity[0] = smoothed_intensity[0] * decay + intensity_l * (1 - decay)
    ambient_level[0] = ambient_level[0] * ambient_decay + intensity_l * (1 - ambient_decay)

    onset_l = intensity_l - rolling_intensity[0]
    rolling_intensity[0] = rolling_intensity[0] * rolling_decay + intensity_l * (1 - rolling_decay)
    transient_pulse[0] = 1.0 if onset_l > transient_sensitivity else transient_pulse[0] * transient_decay

    if DIAGNOSTICS_ENABLE:
        diag_check(0, "L", frame_no, intensity_l, smoothed_intensity[0], ambient_level[0], onset_l)

    draw_square(frame, left_x, top_y, S, wave_l, smoothed_intensity[0], ambient_level[0], transient_pulse[0])

    # --------------------------------------------------------
    # RIGHT SQUARE — CHANNEL 2
    # --------------------------------------------------------
    wave_r, intensity_r, wave_raw_r = get_wave(1, frame_no)
    smoothed_intensity[1] = smoothed_intensity[1] * decay + intensity_r * (1 - decay)
    ambient_level[1] = ambient_level[1] * ambient_decay + intensity_r * (1 - ambient_decay)

    onset_r = intensity_r - rolling_intensity[1]
    rolling_intensity[1] = rolling_intensity[1] * rolling_decay + intensity_r * (1 - rolling_decay)
    transient_pulse[1] = 1.0 if onset_r > transient_sensitivity else transient_pulse[1] * transient_decay

    if DIAGNOSTICS_ENABLE:
        diag_check(1, "R", frame_no, intensity_r, smoothed_intensity[1], ambient_level[1], onset_r)

    draw_square(frame, right_x, top_y, S, wave_r, smoothed_intensity[1], ambient_level[1], transient_pulse[1])

     # --------------------------------------------------------
    # PERSISTENCE (accumulate in unboosted colour)
    # --------------------------------------------------------
    if persistence > 0:
        frame = cv2.addWeighted(
            frame,
            1.0 - persistence,
            previous_frame,
            persistence,
            0
        )
    previous_frame = frame.copy()

    # --------------------------------------------------------
    # TRAIL BOOST (display-only)
    # --------------------------------------------------------
    if trail_boost != 1.0:
        frame = np.clip(
            frame.astype(np.float32) * trail_boost,
            0,
            255
        ).astype(np.uint8)

    # --------------------------------------------------------
    # HUE SHIFT (display-only, does not feed back into the trail)
    # --------------------------------------------------------
    if hue_shift_rate > 0:
        hue_deg = (frame_no / fps) * hue_shift_rate
        output_frame = shift_hue(frame, hue_deg)
    else:
        output_frame = frame


    # --------------------------------------------------------
    # AMBIENT WASH GLOW — own layer, own persistence, drawn after
    # hue_shift so it's fully decoupled from the frame-wide rotation.
    # --------------------------------------------------------
    if wash_glow_enable:
        wash_layer = np.zeros((H, W, 3), dtype=np.uint8)
        draw_wash_glow(wash_layer, left_x, top_y, S, ambient_level[0], frame_no, wash_glow_phase_offset_l, wash_glow_speed_mult_l, wash_glow_hue_shift_mult_l, smoothed_intensity[0], transient_pulse[0])
        draw_wash_glow(wash_layer, right_x, top_y, S, ambient_level[1], frame_no, wash_glow_phase_offset_r, wash_glow_speed_mult_r, wash_glow_hue_shift_mult_r, smoothed_intensity[1], transient_pulse[1])

        if persistence > 0:
            wash_layer = cv2.addWeighted(
                wash_layer,
                1.0 - persistence,
                previous_wash_frame,
                persistence,
                0
            )
        previous_wash_frame = wash_layer.copy()

        if trail_boost != 1.0:
            wash_layer = np.clip(
                wash_layer.astype(np.float32) * trail_boost,
                0,
                255
            ).astype(np.uint8)

        output_frame = cv2.add(output_frame, wash_layer)

    if show_overview:
        overview_prev[0] = draw_overview(output_frame, wave_raw_l, overview_x_l, overview_y, overview_size, overview_prev[0])
        overview_prev[1] = draw_overview(output_frame, wave_raw_r, overview_x_r, overview_y, overview_size, overview_prev[1])

    if supersample != 1:
        output_frame = cv2.resize(output_frame, (out_W, out_H), interpolation=cv2.INTER_AREA)

    writer.write(output_frame)
writer.release()

if DIAGNOSTICS_ENABLE:
    for ch, name in ((0, "L"), (1, "R")):
        lo, hi = diag_ambient_range[ch]
        print(f"[DIAG] {name} ambient_level range: {lo:.4f} - {hi:.4f}")

# ============================================================
# ADD AUDIO
# ============================================================
subprocess.run(
    [
        "ffmpeg",
        "-y",
        "-i",
        temp,
        "-i",
        audio_path,
        "-c:v",
        video_codec,
        "-preset",
        video_preset,
        "-crf",
        str(video_crf),
        "-pix_fmt",
        pixel_format,
        "-c:a",
        audio_codec,
        "-b:a",
        audio_bitrate,
        "-shortest",
        out_path
    ],
    check=True,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL
)
# ============================================================
# CLEANUP
# ============================================================
os.remove(
    temp
)
# ============================================================
# OUTPUT INFORMATION
# ============================================================
print()
print(
    f"Created: {out_path}"
)
res_note = f" (supersampled {supersample}x → {W}×{H} render)" if supersample != 1 else ""
print(
    f"{duration:.1f}s • "
    f"{out_W}×{out_H}{res_note} • "
    f"{fps} fps • "
    f"{window*1000:.0f} ms window • "
    f"{points} points"
)
print(
    f"Depth: {depth:.2f} • "
    f"Scale: {scale:.2f} • "
    f"Glow: {glow:.2f} • "
    f"Persistence: {persistence:.2f}"
)