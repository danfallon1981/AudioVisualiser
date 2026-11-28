import os
import subprocess
import numpy as np
import soundfile as sf
import cv2
from scipy.ndimage import gaussian_filter1d
# ============================================================
# V0.5 — AUDIO WAVEFORM VISUALISER
# ============================================================
#
# Two independent waveform squares:
#   LEFT  = audio channel 1
#   RIGHT = audio channel 2
#
# Each square contains:
#   - 4 primary waveform lines
#   - 4 complementary/reverse waveform lines
#
# ============================================================
# ============================================================
# FILES
# ============================================================
audio_path = "test-audio.wav"
out_path = "waveform_visualiser_v05.mp4"
temp = "_waveform_v05_silent.mp4"
# ============================================================
# PARAMETERS
# ============================================================
# ------------------------------------------------------------
# AUDIO
# ------------------------------------------------------------
window = 0.050
# Audio represented by each frame, in seconds.
# Smaller = faster/more responsive movement.
# Larger = smoother/slower movement.
smoothing = 85
# Waveform smoothing.
# Smaller = more detailed/sharp.
# Larger = smoother.
points = 600
# Number of points used to draw the waveform.
# Higher = smoother/more detailed.
# Lower = more angular.
# ------------------------------------------------------------
# GEOMETRY
# ------------------------------------------------------------
depth = 1
# Maximum waveform travel into the square.
# 0.5 = half the square.
# 1.0 = full square.
scale = 1
# Overall size of both squares.
# 1.0 = current size.
# ------------------------------------------------------------
# LINE / GLOW
# ------------------------------------------------------------
line = 1
# Main waveform line thickness.
glow = 0.58
# Glow strength.
# 0 = no glow.
# 0.1 = subtle.
# 0.3+ = strong.
glow_width = 3
# Width of the glow line.
hit_boost = 2.5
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
ambient_smoothing = 90
# Long-window average used to detect sustained quiet passages.
# Higher = slower to react, smoother transitions into/out of pad sections.
ambient_glow_boost = 3
# How much wider glow gets during sustained quiet moments.


# ------------------------------------------------------------
# MOTION
# ------------------------------------------------------------
persistence = 0.87
# Previous-frame persistence.
#
# 0.0 = no trail.
# 0.1 = subtle trail.
# 0.3 = obvious trail.
# 0.7+ = heavy persistence.
hue_shift_rate = 60
# Degrees of hue rotation per second (0–360 scale).
# 0 = no shift.
# 30 = full colour cycle roughly every 12 seconds.
# Higher = faster cycling.
trail_boost = 1.08
# Multiplier applied to the persistence trail after blending.
# 1.0 = no boost.
# 1.5 = 50% brighter.
# 2.0+ = strong, may start clipping to white.


# ------------------------------------------------------------
# RENDERING
# ------------------------------------------------------------
fps = 30
# Frames rendered per second.



# ============================================================
# AUDIO SETUP
# ============================================================
audio, sr = sf.read(
    audio_path,
    always_2d=True
)
audio = audio.astype(np.float32)
peak = np.max(np.abs(audio))
if peak:
    audio /= peak
duration = len(audio) / sr
n_frames = int(
    round(duration * fps)
)
# ============================================================
# CANVAS
# ============================================================
W = 1920
H = 1080
margin = 50
gap = 50
base_square = H - (margin * 2)
S = int(
    base_square * scale
)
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
for start in range(0, len(smoothed) - window_n, probe_hop):
    seg = smoothed[start:start + window_n]
    r = np.sqrt(np.mean(seg ** 2))
    if r > max_rms:
        max_rms = r

# ============================================================
# GET WAVEFORM
# ============================================================
def get_wave(ch, frame):
    centre = int(
        frame * sr / fps
    )
    idx = np.arange(
        centre - window_n // 2,
        centre + window_n // 2
    )
    idx = np.clip(
        idx,
        0,
        len(smoothed) - 1
    )
    segment = smoothed[
        idx,
        ch
    ]

    # Loudness of this window, relative to the track's overall peak
    # (audio is already peak-normalised to 1.0 earlier in the script).
    intensity = np.sqrt(np.mean(segment ** 2)) / max_rms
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
    return wave, intensity

# ============================================================
# HUE SHIFT
# ============================================================
def shift_hue(img, degrees):
    # OpenCV hue runs 0–179, not 0–360, so halve the input.
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.int16)
    hsv[..., 0] = (hsv[..., 0] + int(degrees / 2)) % 180
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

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
    ambient_level
):
    brightness = 1.0 + (hit_boost - 1.0) * (min(intensity, 1.0) ** brightness_curve)

    line_color = tuple(min(int(c * brightness), 255) for c in (120, 120, 255))
    glow_color = tuple(min(int(c * brightness), 255) for c in (45, 255, 90))

    quietness = 1.0 - min(ambient_level, 1.0)
    glow_width_active = int(glow_width * (1 + (ambient_glow_boost - 1) * quietness))

    # Convert -1..1 waveform into
    # inward depth from 0..maximum depth.
    depth_amount = (
        ((wave + 1.0) / 2.0)
        * (depth * size)
    )
    # Secondary: wave reversed left-to-right (time axis flipped)
    reversed_wave = wave[::-1]
    depth_amount_rev = ((reversed_wave + 1.0) / 2.0) * (depth * size)

    # Position along each side.
    along = np.linspace(
        0,
        size,
        len(wave),
        dtype=np.float32
    )
    # --------------------------------------------------------
    # PRIMARY FOUR LINES
    # --------------------------------------------------------
    primary = [
        # Bottom
        np.column_stack((
            x0 + along,
            y0 + size - depth_amount
        )),
        # Top
        np.column_stack((
            x0 + along,
            y0 + depth_amount
        )),
        # Right
        np.column_stack((
            x0 + size - depth_amount,
            y0 + along
        )),
        # Left
        
        np.column_stack((
            x0 + depth_amount,
            y0 + along
        )),
    ]
    # --------------------------------------------------------
    # COMPLEMENTARY FOUR LINES
    # --------------------------------------------------------
    secondary = [
        # Bottom
        np.column_stack((
            x0 + along,
            y0 + size - depth_amount_rev
        )),

        # Top
        np.column_stack((
        x0 + along,
        y0 + depth_amount_rev
        )),
        # Right
        np.column_stack((
            x0 + size - depth_amount_rev,
            y0 + along
        )),
        # Left
        np.column_stack((
            x0 + depth_amount_rev,
            y0 + along
        )),
    ]
    paths = (
        primary
         + secondary
    )
    # ========================================================
    # GLOW
    # ========================================================
    if glow > 0:
        glow_layer = np.zeros_like(img)
        for path in paths:
            cv2.polylines(
                glow_layer,
               [np.round(path).astype(np.int32)],
                False,
                glow_color,
                2,
                lineType=cv2.LINE_AA
            )
        glow_layer = cv2.GaussianBlur(glow_layer, (0, 0), sigmaX=glow_width_active / 2)
        cv2.addWeighted(glow_layer, glow, img, 1.0, 0, img)

    # ========================================================
    # CRISP LINES
    # ========================================================
    for path in paths:
        cv2.polylines(
            img,
            [np.round(path).astype(np.int32)],
            False,
            line_color,
            line,
            lineType=cv2.LINE_AA
        )
# ============================================================
# VIDEO
# ============================================================
writer = cv2.VideoWriter(
    temp,
    cv2.VideoWriter_fourcc(
        *"mp4v"
    ),
    fps,
    (W, H)
)
# ============================================================
# FRAME RENDERING
# ============================================================
previous_frame = np.zeros(
    (H, W, 3),
    dtype=np.uint8
)

smoothed_intensity = [0.0, 0.0]
decay = 1 - 1 / intensity_smoothing

ambient_level = [0.0, 0.0]
ambient_decay = 1 - 1 / ambient_smoothing


for frame_no in range(n_frames):
    frame = np.zeros(
        (H, W, 3),
        dtype=np.uint8
    )
       # --------------------------------------------------------
    # LEFT SQUARE — CHANNEL 1
    # --------------------------------------------------------
    wave_l, intensity_l = get_wave(0, frame_no)
    smoothed_intensity[0] = smoothed_intensity[0] * decay + intensity_l * (1 - decay)
    ambient_level[0] = ambient_level[0] * ambient_decay + intensity_l * (1 - ambient_decay)
    draw_square(frame, left_x, top_y, S, wave_l, smoothed_intensity[0], ambient_level[0])
     # --------------------------------------------------------
    # RIGHT SQUARE — CHANNEL 2
    # --------------------------------------------------------
    wave_r, intensity_r = get_wave(1, frame_no)
    smoothed_intensity[1] = smoothed_intensity[1] * decay + intensity_r * (1 - decay)
    ambient_level[1] = ambient_level[1] * ambient_decay + intensity_r * (1 - ambient_decay)
    draw_square(frame, right_x, top_y, S, wave_r, smoothed_intensity[1], ambient_level[1])
    # --------------------------------------------------------
    # PERSISTENCE (accumulate in original colour)
    # --------------------------------------------------------
    if persistence > 0:
        frame = cv2.addWeighted(
            frame,
            1.0 - persistence,
            previous_frame,
            persistence,
            0
        )
    if trail_boost != 1.0:
        frame = np.clip(
            frame.astype(np.float32) * trail_boost,
            0,
            255
        ).astype(np.uint8)

    previous_frame = frame.copy()
    # previous_frame stays in base colour — never touched by hue shift.

    # --------------------------------------------------------
    # HUE SHIFT (display-only, does not feed back into the trail)
    # --------------------------------------------------------
    if hue_shift_rate > 0:
        hue_deg = (frame_no / fps) * hue_shift_rate
        output_frame = shift_hue(frame, hue_deg)
    else:
        output_frame = frame

    writer.write(output_frame)
writer.release()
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
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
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
print(
    f"{duration:.1f}s • "
    f"{W}×{H} • "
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