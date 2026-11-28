# ============================================================
# ENGINE
# ============================================================
# The part that actually gets the render running: owns all the
# per-frame state (persistence accumulators, smoothed/ambient/
# rolling intensity trackers, transient pulses, diagnostics), and
# runs the main frame-by-frame loop that ties audio, effects, and
# renderer geometry together.
#
# main.py creates the video writer (via renderer.create_writer())
# and hands it to run(writer) here. Nothing outside this file knows
# about frame-to-frame state — audio.get_wave() and the effects.*
# draw functions are both stateless per call.
# ============================================================

import numpy as np
import cv2

import parameters as p
import renderer as r
import audio as a
import effects as fx


# ============================================================
# DIAGNOSTICS (only active if p.DIAGNOSTICS_ENABLE)
# ============================================================
_diag_state = {
    "hit_boost":    [False, False],
    "ambient_glow": [False, False],
    "gate_ceiling": [False, False],
    "fade_floor":   [False, False],
    "fade_ceiling": [False, False],
    "transient":    [False, False],
    "wash_glow":    [False, False],
}
_diag_ambient_range = {0: [1.0, 0.0], 1: [1.0, 0.0]}  # [min, max] per channel

_PULSE_NOTE_UNITS = {
    "whole": 16,
    "half": 8,
    "quarter": 4,
    "eighth": 2,
    "sixteenth": 1,
}
# Sixteenth-note ticks. Integer units instead of raw beat fractions
# means the downbeat check (hit_tick % bar_units) is exact — no
# floating point drift over a long render.


def _diag_check(ch, ch_name, frame_no, intensity_raw, smoothed_int, ambient_lvl, onset):
    # Keeps its own copy of the ambient_glow_boost quietness formula
    # (rather than reading it from effects.draw_square) so it can be
    # checked purely from these five values — if that formula ever
    # changes in effects.py, this copy needs updating too, or the
    # diagnostic will silently report stale behaviour.
    _diag_ambient_range[ch][0] = min(_diag_ambient_range[ch][0], ambient_lvl)
    _diag_ambient_range[ch][1] = max(_diag_ambient_range[ch][1], ambient_lvl)

    hit_contribution = (p.hit_boost - 1.0) * (min(smoothed_int, 1.0) ** p.brightness_curve)
    now_hit = hit_contribution > p.diag_hit_boost_threshold

    quietness = 1.0 - min(ambient_lvl / p.ambient_glow_ceiling, 1.0) if p.ambient_glow_ceiling > 0 else 1.0
    glow_mult = 1.0 + (p.ambient_glow_boost - 1.0) * quietness
    now_ambient_glow = (glow_mult - 1.0) > p.diag_ambient_glow_threshold

    now_gate = intensity_raw < p.gate_ceiling
    now_fade_floor = smoothed_int <= p.fade_floor
    now_fade_ceiling = smoothed_int >= p.fade_ceiling
    now_transient = onset > p.transient_sensitivity
    now_wash = ambient_lvl < p.wash_glow_min_ambient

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
        if now_active != _diag_state[key][ch]:
            state_word = "ON " if now_active else "off"
            print(f"[DIAG] frame {frame_no:4d} {ch_name} {key:14s} {state_word}  {detail}")
            _diag_state[key][ch] = now_active


def _print_diag_summary():
    for ch, name in ((0, "L"), (1, "R")):
        lo, hi = _diag_ambient_range[ch]
        print(f"[DIAG] {name} ambient_level range: {lo:.4f} - {hi:.4f}")


# ============================================================
# MAIN RENDER LOOP
# ============================================================
def run(writer):
    """Render every frame of audio.n_frames, writing each to `writer`."""

    previous_frame = np.zeros((r.H, r.W, 3), dtype=np.uint8)
    previous_wash_frame = np.zeros((r.H, r.W, 3), dtype=np.uint8)
    # Separate accumulator so the wash's persistence/trail is
    # independent of the line frame's — needed because the wash
    # composites AFTER hue_shift, so it can't share the lines' buffer.

    smoothed_intensity = [0.0, 0.0]
    decay = 1 - 1 / p.intensity_smoothing

    ambient_level = [0.0, 0.0]
    ambient_decay = 1 - 1 / p.ambient_smoothing

    rolling_intensity = [0.0, 0.0]
    transient_pulse = [0.0, 0.0]

    overview_prev = [None, None]

    pulse_value = 0.0
    prev_pulse_hit_index = -1

    for frame_no in range(a.n_frames):
        if frame_no % 30 == 0 or frame_no == a.n_frames - 1:
            pct = (frame_no + 1) / a.n_frames * 100
            print(f"Rendering: {pct:5.1f}%  (frame {frame_no+1}/{a.n_frames})", end="\r")

        frame = np.zeros((r.H, r.W, 3), dtype=np.uint8)

        # --------------------------------------------------------
        # BEAT PULSE (BPM clock, not audio-driven) — depth briefly
        # reduced on each hit, pushing lines away from centre.
        # Downbeats get a bigger push than other beats.
        # --------------------------------------------------------
        if p.pulse_enable:
            unit_duration = 60.0 / p.pulse_bpm / 4.0
            note_units = _PULSE_NOTE_UNITS[p.pulse_note_value]
            hit_duration = note_units * unit_duration
            bar_units = p.pulse_time_sig_numerator * 4

            t = frame_no / p.fps
            hit_index = int(t / hit_duration)

            if hit_index != prev_pulse_hit_index:
                hit_tick = hit_index * note_units
                is_downbeat = (hit_tick % bar_units) == 0
                pulse_value = p.pulse_downbeat_boost if is_downbeat else 1.0
                prev_pulse_hit_index = hit_index
            else:
                pulse_value *= p.pulse_decay

            pulse_depth_offset = p.pulse_strength * pulse_value
        else:
            pulse_depth_offset = 0.0

        # --------------------------------------------------------
        # LEFT SQUARE — CHANNEL 1
        # --------------------------------------------------------
        wave_l, intensity_l, wave_raw_l = a.get_wave(0, frame_no)
        smoothed_intensity[0] = smoothed_intensity[0] * decay + intensity_l * (1 - decay)
        ambient_level[0] = ambient_level[0] * ambient_decay + intensity_l * (1 - ambient_decay)

        onset_l = intensity_l - rolling_intensity[0]
        rolling_intensity[0] = rolling_intensity[0] * p.rolling_decay + intensity_l * (1 - p.rolling_decay)
        transient_pulse[0] = 1.0 if onset_l > p.transient_sensitivity else transient_pulse[0] * p.transient_decay

        if p.DIAGNOSTICS_ENABLE:
            _diag_check(0, "L", frame_no, intensity_l, smoothed_intensity[0], ambient_level[0], onset_l)

        fx.draw_square(frame, r.left_x, r.top_y, r.S, wave_l, smoothed_intensity[0], ambient_level[0], transient_pulse[0], pulse_depth_offset)

        # --------------------------------------------------------
        # RIGHT SQUARE — CHANNEL 2
        # --------------------------------------------------------
        wave_r, intensity_r, wave_raw_r = a.get_wave(1, frame_no)
        smoothed_intensity[1] = smoothed_intensity[1] * decay + intensity_r * (1 - decay)
        ambient_level[1] = ambient_level[1] * ambient_decay + intensity_r * (1 - ambient_decay)

        onset_r = intensity_r - rolling_intensity[1]
        rolling_intensity[1] = rolling_intensity[1] * p.rolling_decay + intensity_r * (1 - p.rolling_decay)
        transient_pulse[1] = 1.0 if onset_r > p.transient_sensitivity else transient_pulse[1] * p.transient_decay

        if p.DIAGNOSTICS_ENABLE:
            _diag_check(1, "R", frame_no, intensity_r, smoothed_intensity[1], ambient_level[1], onset_r)

        fx.draw_square(frame, r.right_x, r.top_y, r.S, wave_r, smoothed_intensity[1], ambient_level[1], transient_pulse[1], pulse_depth_offset)

        # --------------------------------------------------------
        # PERSISTENCE (accumulate in unboosted colour)
        # --------------------------------------------------------
        if p.persistence > 0:
            frame = cv2.addWeighted(frame, 1.0 - p.persistence, previous_frame, p.persistence, 0)
        previous_frame = frame.copy()

        # --------------------------------------------------------
        # TRAIL BOOST (display-only)
        # --------------------------------------------------------
        if p.trail_boost != 1.0:
            frame = np.clip(frame.astype(np.float32) * p.trail_boost, 0, 255).astype(np.uint8)

        # --------------------------------------------------------
        # HUE SHIFT (display-only, does not feed back into the trail)
        # --------------------------------------------------------
        if p.hue_shift_rate > 0:
            hue_deg = (frame_no / p.fps) * p.hue_shift_rate
            output_frame = fx.shift_hue(frame, hue_deg)
        else:
            output_frame = frame

        # --------------------------------------------------------
        # AMBIENT WASH GLOW — own layer, own persistence, drawn
        # after hue_shift so it's fully decoupled from the
        # frame-wide rotation.
        # --------------------------------------------------------
        if p.wash_glow_enable:
            wash_layer = np.zeros((r.H, r.W, 3), dtype=np.uint8)
            fx.draw_wash_glow(
                wash_layer, r.left_x, r.top_y, r.S, ambient_level[0], frame_no,
                p.wash_glow_phase_offset_l, p.wash_glow_speed_mult_l, p.wash_glow_hue_shift_mult_l,
                smoothed_intensity[0], transient_pulse[0]
            )
            fx.draw_wash_glow(
                wash_layer, r.right_x, r.top_y, r.S, ambient_level[1], frame_no,
                p.wash_glow_phase_offset_r, p.wash_glow_speed_mult_r, p.wash_glow_hue_shift_mult_r,
                smoothed_intensity[1], transient_pulse[1]
            )

            if p.persistence > 0:
                wash_layer = cv2.addWeighted(wash_layer, 1.0 - p.persistence, previous_wash_frame, p.persistence, 0)
            previous_wash_frame = wash_layer.copy()

            if p.trail_boost != 1.0:
                wash_layer = np.clip(wash_layer.astype(np.float32) * p.trail_boost, 0, 255).astype(np.uint8)

            output_frame = cv2.add(output_frame, wash_layer)

        # --------------------------------------------------------
        # OVERVIEW (plain reference waveform, per channel)
        # --------------------------------------------------------
        if p.show_overview:
            overview_prev[0] = fx.draw_overview(output_frame, wave_raw_l, r.overview_x_l, r.overview_y, r.overview_size, overview_prev[0])
            overview_prev[1] = fx.draw_overview(output_frame, wave_raw_r, r.overview_x_r, r.overview_y, r.overview_size, overview_prev[1])

        if p.supersample != 1:
            output_frame = cv2.resize(output_frame, (r.out_W, r.out_H), interpolation=cv2.INTER_AREA)

        writer.write(output_frame)

    writer.release()
    print()

    if p.DIAGNOSTICS_ENABLE:
        _print_diag_summary()
