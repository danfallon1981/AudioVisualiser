# ============================================================
# EFFECTS
# ============================================================
# The actual drawing functions — everything that takes a wave/
# intensity/ambient value and turns it into pixels on a frame.
# No frame-loop state lives here (no previous_frame, no
# smoothed_intensity tracking) — that's engine.py's job. This file
# is pure "given these inputs, draw this", called fresh every frame.
#
# Reads tunables from parameters.py (p.*) and resolution-scaled
# geometry from renderer.py (r.*) — nothing here decides canvas
# size or resolution itself.
# ============================================================

import colorsys

import numpy as np
import cv2

import parameters as p
import renderer as r


# ============================================================
# HUE SHIFT (whole frame)
# ============================================================
def shift_hue(img, degrees):
    # OpenCV hue runs 0-179, not 0-360, so halve the input.
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV).astype(np.int16)
    hsv[..., 0] = (hsv[..., 0] + int(degrees / 2)) % 180
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


# ============================================================
# HUE SHIFT (single colour, used by the wash's own colour drift)
# ============================================================
def shift_color_hue(bgr, degrees):
    # Rotates a single BGR colour tuple's hue by the given degrees
    # (0-360 scale). Used for the wash glow's own slow colour drift,
    # separate from shift_hue() which rotates a whole frame.
    b, g, r_ = [c / 255.0 for c in bgr]
    h, s, v = colorsys.rgb_to_hsv(r_, g, b)
    h = (h + degrees / 360.0) % 1.0
    r2, g2, b2 = colorsys.hsv_to_rgb(h, s, v)
    return (int(b2 * 255), int(g2 * 255), int(r2 * 255))


# ============================================================
# DRAW ONE SQUARE (crisp lines + local-cropped line glow)
# ============================================================
def draw_square(img, x0, y0, size, wave, intensity, ambient_level, transient, pulse_depth_offset=0.0):
    # Fade opacity: 0 when intensity is below fade_floor,
    # 1 when intensity reaches fade_ceiling, smooth ramp between.
    if intensity <= p.fade_floor:
        opacity = 0.0
    elif intensity >= p.fade_ceiling:
        opacity = 1.0
    else:
        opacity = (intensity - p.fade_floor) / (p.fade_ceiling - p.fade_floor)

    if opacity <= 0.0:
        return  # nothing to draw, skip entirely

    layer = np.zeros_like(img)

    brightness = 1.0 + (p.hit_boost - 1.0) * (min(intensity, 1.0) ** p.brightness_curve)
    brightness += (p.transient_boost - 1.0) * transient

    quietness = 1.0 - min(ambient_level / p.ambient_glow_ceiling, 1.0) if p.ambient_glow_ceiling > 0 else 1.0
    glow_brightness = brightness * (1.0 + (p.ambient_glow_brightness_boost - 1.0) * quietness)

    line_color = tuple(min(int(c * brightness), 255) for c in (120, 120, 255))
    glow_color = tuple(min(int(c * glow_brightness), 255) for c in (45, 255, 90))

    glow_width_active = max(1, int(r.scaled_glow_width * (1 + (p.ambient_glow_boost - 1) * quietness)))

    effective_depth = max(0.0, p.depth - pulse_depth_offset)

    # Convert -1..1 waveform into inward depth from 0..maximum depth.
    depth_amount = ((wave + 1.0) / 2.0) * (effective_depth * size)

    # Mirror set: wave reversed left-to-right (time axis flipped)
    reversed_wave = wave[::-1]
    depth_amount_rev = ((reversed_wave + 1.0) / 2.0) * (effective_depth * size)

    # Position along each line, centred on 0 so lines pivot
    # around the square's centre point.
    along = np.linspace(0, size, len(wave), dtype=np.float32)
    lateral = along - size / 2.0

    cx = x0 + size / 2.0
    cy = y0 + size / 2.0
    count = max(1, min(8, int(p.num_lines)))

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
    if p.mirror_lines:
        paths = paths + make_lines(depth_amount_rev)

    # ========================================================
    # GLOW — cropped to a local region around the square, and
    # rendered at a fraction of that region's size before scaling
    # back up (glow_downscale). GaussianBlur cost scales with both
    # area and sigma, and both grow together during sustained quiet
    # passages via ambient_glow_boost, so this is what keeps render
    # time from creeping up specifically toward quiet sections.
    #
    # Blending onto `region` (a slice of `layer`) rather than `img`
    # also matters — blending against the whole accumulated frame
    # instead of this square's own layer would double-composite the
    # frame every square, every frame.
    # ========================================================
    if p.glow > 0:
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
            region_w = gx1c - gx0c
            region_h = gy1c - gy0c

            down = max(1, p.glow_downscale)
            small_w = max(1, region_w // down)
            small_h = max(1, region_h // down)

            small_glow = np.zeros((small_h, small_w, 3), dtype=np.uint8)
            small_thickness = max(1, int(round(source_thickness / down)))
            for path in paths:
                local_path = path.copy()
                local_path[:, 0] = (local_path[:, 0] - gx0c) / down
                local_path[:, 1] = (local_path[:, 1] - gy0c) / down
                cv2.polylines(
                    small_glow,
                    [np.round(local_path).astype(np.int32)],
                    False,
                    glow_color,
                    small_thickness,
                    lineType=cv2.LINE_AA
                )

            small_sigma = max((glow_width_active / 2) / down, 1)
            small_glow = cv2.GaussianBlur(small_glow, (0, 0), sigmaX=small_sigma)

            glow_layer = cv2.resize(small_glow, (region_w, region_h), interpolation=cv2.INTER_LINEAR)

            region = layer[gy0c:gy1c, gx0c:gx1c]
            cv2.addWeighted(glow_layer, p.glow * 1.8, region, 1.0, 0, region)

    # ========================================================
    # CRISP LINES
    # ========================================================
    for path in paths:
        cv2.polylines(
            layer,
            [np.round(path).astype(np.int32)],
            False,
            line_color,
            p.line,
            lineType=cv2.LINE_AA
        )
    cv2.addWeighted(layer, opacity, img, 1.0, 0, img)


# ============================================================
# DRAW AMBIENT WASH GLOW
# ============================================================
def draw_wash_glow(img, x0, y0, size, ambient_level, frame_no,
                    phase_offset=0.0, speed_mult=1.0, hue_mult=1.0,
                    intensity=0.0, transient=0.0):
    quietness = 1.0 - min(ambient_level / p.wash_glow_min_ambient, 1.0) if p.wash_glow_min_ambient > 0 else 0.0
    if quietness <= 0:
        return

    # Anchored on the square's centre point, same pivot as the
    # waveform lines. No positional drift.
    cx = x0 + size / 2.0
    cy = y0 + size / 2.0

    t = frame_no / p.fps

    if p.wash_glow_hue_shift_rate != 0:
        hue_deg = (t + phase_offset) * p.wash_glow_hue_shift_rate * hue_mult
        current_wash_color = shift_color_hue(p.wash_glow_color, hue_deg)
    else:
        current_wash_color = p.wash_glow_color

    # Four cardinal directions, each with its own fixed phase offset
    # so the blob grows unevenly per side instead of pulsing as a
    # uniform circle.
    dir_phases = {"top": 0.0, "right": 1.7, "bottom": 3.1, "left": 4.6}

    raw_radius = {}
    for name, dp in dir_phases.items():
        cycle = (t * speed_mult + phase_offset) * p.wash_glow_pulse_speed * 2 * np.pi + dp
        pulse = 1.0 + p.wash_glow_pulse_amount * np.sin(cycle)
        raw_radius[name] = r.scaled_wash_glow_base_radius * max(pulse, 0.15)

    # Push each direction's radius away from the shared average, so
    # differences between sides read as real elongation/skew instead
    # of getting smoothed out toward a circle. Intensity applies a
    # uniform size bump on top of that stretch.
    mean_r = sum(raw_radius.values()) / 4.0
    intensity_mult = 1.0 + p.wash_glow_intensity_scale * min(intensity, 1.0)

    dir_radius = {}
    for name, radius in raw_radius.items():
        stretched = mean_r + (radius - mean_r) * p.wash_glow_stretch_boost
        stretched = max(stretched, r.scaled_wash_glow_base_radius * 0.1)
        stretched *= intensity_mult
        dir_radius[name] = min(stretched, r.scaled_wash_glow_max_radius)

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
        w_top = max(0.0, -dy) ** p.wash_glow_lobe_sharpness
        w_bottom = max(0.0, dy) ** p.wash_glow_lobe_sharpness
        w_right = max(0.0, dx) ** p.wash_glow_lobe_sharpness
        w_left = max(0.0, -dx) ** p.wash_glow_lobe_sharpness
        wsum = w_top + w_bottom + w_right + w_left
        rad = (
            w_top * dir_radius["top"]
            + w_bottom * dir_radius["bottom"]
            + w_right * dir_radius["right"]
            + w_left * dir_radius["left"]
        ) / wsum
        pts[k, 0] = cx + dx * rad
        pts[k, 1] = cy + dy * rad

    sigma = min(max_r * 0.6, r.scaled_wash_glow_max_sigma)
    sigma = max(sigma, 1)

    # Crop padding only needs to cover the blob radius plus how far
    # the blur actually spreads (~3 sigma), not a second full radius.
    pad = int(max_r + sigma * 3)
    rx0, ry0 = int(cx - pad), int(cy - pad)
    rx1, ry1 = int(cx + pad), int(cy + pad)
    rx0c, ry0c = max(rx0, 0), max(ry0, 0)
    rx1c, ry1c = min(rx1, img.shape[1]), min(ry1, img.shape[0])
    if rx1c <= rx0c or ry1c <= ry0c:
        return

    region_w = rx1c - rx0c
    region_h = ry1c - ry0c

    # Render the blob and blur it at a fraction of the crop's real
    # size, then scale back up — blur cost scales with area, so this
    # is the main saving.
    down = max(1, p.wash_glow_downscale)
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

    transient_flash = 1.0 + (p.wash_glow_transient_brightness_boost - 1.0) * transient
    strength = p.wash_glow_max_strength * quietness * transient_flash
    region = img[ry0c:ry1c, rx0c:rx1c]
    cv2.addWeighted(local, strength, region, 1.0, 0, region)


# ============================================================
# DRAW OVERVIEW WAVEFORM (plain reference, no effects)
# ============================================================
def draw_overview(img, wave, x0, y0, size, prev_wave):
    # Temporal smoothing: blend this frame's wave with last frame's.
    if prev_wave is not None:
        wave = wave * (1 - p.overview_temporal_smooth) + prev_wave * p.overview_temporal_smooth

    # Background box, blended at low opacity.
    overlay = img.copy()
    cv2.rectangle(overlay, (x0, y0), (x0 + size, y0 + size), (255, 255, 255), -1)
    cv2.addWeighted(overlay, p.overview_bg_opacity, img, 1 - p.overview_bg_opacity, 0, img)

    # Line drawn inset from the box edges.
    inner_x0 = x0 + p.overview_inset
    inner_size = size - p.overview_inset * 2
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
