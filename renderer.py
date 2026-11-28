# ============================================================
# RENDERER
# ============================================================
# Everything to do with render settings and canvas geometry:
#   - resolves output_resolution/supersample into actual pixel
#     dimensions (W, H = internal render size; out_W, out_H = final)
#   - derives res_scale and every value that needs to stay visually
#     proportional across resolutions (margin, gap, scaled_glow_width,
#     the three scaled wash glow size values)
#   - works out where the two squares and their overview boxes sit
#   - owns the VideoWriter, the ffmpeg audio mux step, and the final
#     "Created: ..." summary print
#
# All of the geometry below runs once at import time, using
# parameters.py — nothing here depends on the audio or the frame
# loop, so it's safe to import from anywhere.
# ============================================================

import os
import subprocess

import cv2

import parameters as p

# === -- FOLDER SETUP ========================================= #
os.makedirs(p.output_dir, exist_ok=True)
# Output folder gets created automatically if it doesn't exist yet.
# Input folder is NOT auto-created — if it's missing, that means
# your audio file can't be there either, so audio.py's sf.read()
# will raise a clear "file not found" error instead of silently
# doing nothing.

# === -- RESOLUTION LOOKUP =================================== #
_RESOLUTIONS = {
    480:  (854, 480),
    720:  (1280, 720),
    1080: (1920, 1080),
    1440: (2560, 1440),
    2160: (3840, 2160),
}
if p.output_resolution not in _RESOLUTIONS:
    raise ValueError(
        f"output_resolution must be one of {sorted(_RESOLUTIONS)}, "
        f"got {p.output_resolution}"
    )

out_W, out_H = _RESOLUTIONS[p.output_resolution]

# Internal render size = final output size x supersample factor.
# All geometry below is calculated at THIS size. Frames get
# downscaled to (out_W, out_H) right before they're written to video.
W = out_W * p.supersample
H = out_H * p.supersample

# === -- SCALED VALUES (proportional across resolutions) ===== #
# margin/gap were tuned by eye at 1080p — scale them so the same
# visual proportions hold at any output_resolution/supersample combo.
res_scale = H / 1080
margin = int(50 * res_scale)
gap = int(50 * res_scale)
scaled_glow_width = p.glow_width * res_scale
scaled_wash_glow_base_radius = p.wash_glow_base_radius * res_scale
scaled_wash_glow_max_radius = min(p.wash_glow_max_radius * res_scale, 500)
scaled_wash_glow_max_sigma = min(p.wash_glow_max_sigma * res_scale, 60)
# Absolute ceilings on top of the res_scale multiplication — without
# these, a high output_resolution/supersample combo could scale the
# wash back into a near-full-frame, large-sigma blur, the exact
# performance problem the original caps were built to prevent (see
# CHANGELOG). Tune down if 4K/ss2+ renders still feel slow
# specifically on the wash step.

# === -- SQUARE / CANVAS GEOMETRY ============================ #
base_square = H - (margin * 2)
max_width_per_square = (W - gap) / 2 - margin
S = int(min(base_square, max_width_per_square) * p.scale)

left_x = int((W - (S * 2) - gap) / 2)
right_x = left_x + S + gap
top_y = int((H - S) / 2)

# === -- OVERVIEW GEOMETRY ==================================== #
overview_size = int(S * p.overview_size_pct)
# Overview size is relative to the waveform squares, since it's
# sitting inside their footprint, not the full screen.

overview_y = top_y + S - overview_size - p.overview_margin
overview_x_l = left_x + p.overview_margin
overview_x_r = right_x + S - overview_size - p.overview_margin


# ============================================================
# VIDEO WRITER
# ============================================================
def create_writer():
    """Open the silent-video writer at the final output size."""
    return cv2.VideoWriter(
        p.temp,
        cv2.VideoWriter_fourcc(*"mp4v"),
        p.fps,
        (out_W, out_H)
    )


# ============================================================
# AUDIO MUX + CLEANUP
# ============================================================
def mux_audio():
    """Mux the original audio onto the silent render, then remove temp."""
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i", p.temp,
            "-i", p.audio_path,
            "-c:v", p.video_codec,
            "-preset", p.video_preset,
            "-crf", str(p.video_crf),
            "-pix_fmt", p.pixel_format,
            "-c:a", p.audio_codec,
            "-b:a", p.audio_bitrate,
            "-shortest",
            p.out_path
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL
    )
    os.remove(p.temp)


# ============================================================
# OUTPUT SUMMARY
# ============================================================
def print_summary(duration):
    print()
    print(f"Created: {p.out_path}")
    res_note = f" (supersampled {p.supersample}x -> {W}x{H} render)" if p.supersample != 1 else ""
    print(
        f"{duration:.1f}s • "
        f"{out_W}x{out_H}{res_note} • "
        f"{p.fps} fps • "
        f"{p.window*1000:.0f} ms window • "
        f"{p.points} points"
    )
    print(
        f"Depth: {p.depth:.2f} • "
        f"Scale: {p.scale:.2f} • "
        f"Glow: {p.glow:.2f} • "
        f"Persistence: {p.persistence:.2f}"
    )
