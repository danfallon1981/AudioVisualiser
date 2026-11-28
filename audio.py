# ============================================================
# AUDIO
# ============================================================
# Loads the source file, normalises it, builds the smoothed array
# used for waveform shape, and finds the track's loudest RMS window
# (max_rms) so intensity can scale 0..1 relative to the track's own
# loudest moment.
#
# get_wave(ch, frame) is what the render loop calls every frame to
# pull one channel's waveform + intensity for that frame.
#
# Everything here runs once at import time except get_wave(), which
# runs every frame.
# ============================================================

import numpy as np
import soundfile as sf
from scipy.ndimage import gaussian_filter1d

import parameters as p

# === -- LOAD & NORMALISE ================================== #
audio, sr = sf.read(
    p.audio_path,
    always_2d=True
)
audio = audio.astype(np.float32)
peak = np.max(np.abs(audio))

if peak > p.silence_floor:
    audio /= peak
# If the entire file's loudest sample is below silence_floor, treat
# it as silence and don't normalise — normalising noise-floor-only
# audio amplifies that noise up to fill the full range.

duration = len(audio) / sr
n_frames = int(round(duration * p.fps))

if p.test_frame_limit is not None:
    n_frames = min(n_frames, p.test_frame_limit)

# === -- SMOOTHING & LOUDNESS REFERENCE ===================== #
window_n = int(p.window * sr)

pre_sigma = sr * 0.0018
# Light smoothing applied to the audio before waveform extraction.
post_sigma = p.smoothing

smoothed = np.empty_like(audio)
for ch in range(audio.shape[1]):
    smoothed[:, ch] = gaussian_filter1d(audio[:, ch], pre_sigma)

# Find the loudest RMS window across the whole track, from the RAW
# audio (not the lowpass-smoothed array — smoothed strips most
# mid/high-frequency energy, which would quietly kill intensity
# readings for pads and other non-bass-heavy content).
probe_hop = max(1, window_n // 4)
max_rms = 1e-6
for start in range(0, len(audio) - window_n, probe_hop):
    seg = audio[start:start + window_n]
    r = np.sqrt(np.mean(seg ** 2))
    if r > max_rms:
        max_rms = r
max_rms = max(max_rms, 0.001)
# If the loudest RMS window in the whole track never exceeds this,
# treat the track as silent rather than computing intensity as a
# ratio of two near-zero, essentially random noise values.


# ============================================================
# GET WAVEFORM
# ============================================================
def get_wave(ch, frame):
    """Return (wave, intensity, wave_raw) for one channel at one frame.

    wave      — gated, drawable waveform shape (-1..1 range, points long)
    intensity — 0..1 loudness for this frame, relative to max_rms
    wave_raw  — pre-gate waveform shape, used by the overview overlay
    """
    centre = int(frame * sr / p.fps)
    idx = np.arange(centre - window_n // 2, centre + window_n // 2)
    idx = np.clip(idx, 0, len(smoothed) - 1)

    segment = smoothed[idx, ch]

    # Intensity measured from RAW audio, not the lowpass-filtered
    # 'smoothed' array — see note above.
    raw_segment = audio[idx, ch]
    intensity = np.sqrt(np.mean(raw_segment ** 2)) / max_rms
    intensity = min(intensity, 1.0)

    # Resample waveform to requested number of points.
    wave = np.interp(
        np.linspace(0, 1, p.points),
        np.linspace(0, 1, len(segment)),
        segment
    )
    wave = gaussian_filter1d(wave, post_sigma)

    # Normalise waveform shape.
    m = np.max(np.abs(wave))
    if m > 1e-6:
        wave /= m

    # Nonlinear response so quiet passages are still visible without
    # flattening loud ones.
    wave = np.sign(wave) * np.abs(wave) ** 0.7

    # Raw (pre-gate) shape, used by the plain overview waveform.
    wave_raw = wave.copy()

    # Gate: suppress drawn amplitude during near-silence without a
    # hard cutoff. See gate_ceiling / gate_curve in parameters.py.
    wave_gate = min((intensity / p.gate_ceiling) ** p.gate_curve, 1.0) if p.gate_ceiling > 0 else 1.0
    wave = wave * wave_gate

    return wave, intensity, wave_raw
