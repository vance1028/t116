from __future__ import annotations

import math
from typing import Optional

from .models import Footprint, FootSide, Point2D, Trackway, TrackwayMeasurements


def _midline_linear_fit(footprints: list[Footprint]) -> Optional[tuple[float, float, float]]:
    n = len(footprints)
    if n < 2:
        return None
    sum_x = sum(f.position.x for f in footprints)
    sum_y = sum(f.position.y for f in footprints)
    sum_xx = sum(f.position.x ** 2 for f in footprints)
    sum_xy = sum(f.position.x * f.position.y for f in footprints)
    denom = n * sum_xx - sum_x * sum_x
    if abs(denom) < 1e-12:
        return None
    slope = (n * sum_xy - sum_x * sum_y) / denom
    intercept = (sum_y - slope * sum_x) / n
    return slope, intercept, math.atan(slope)


def compute_trackway_measurements(trackway: Trackway) -> TrackwayMeasurements:
    m = TrackwayMeasurements()
    fps = trackway.sorted_footprints()
    n = len(fps)
    if n < 2:
        return m

    stride_lengths: list[float] = []
    step_lengths: list[float] = []
    stride_angles: list[float] = []

    for i in range(n):
        if i + 1 < n:
            prev = fps[i]
            curr = fps[i + 1]
            if prev.side != curr.side:
                step_lengths.append(prev.position.distance_to(curr.position))
        if i + 2 < n:
            a = fps[i]
            b = fps[i + 2]
            if a.side == b.side:
                stride_lengths.append(a.position.distance_to(b.position))

    left_fps = [f for f in fps if f.side == FootSide.LEFT]
    right_fps = [f for f in fps if f.side == FootSide.RIGHT]

    pairs: list[tuple[Footprint, Footprint]] = []
    for lf in left_fps:
        candidates = sorted(right_fps, key=lambda r: lf.position.distance_to(r.position))
        if candidates:
            pairs.append((lf, candidates[0]))

    for lf, rf in pairs:
        a, b = (lf, rf) if lf.order < rf.order else (rf, lf)
        v_ab = b.position - a.position
        mid = (a.position + b.position) * 0.5
        next_prints = [f for f in fps if f.order > b.order]
        if next_prints:
            c = min(next_prints, key=lambda f: f.order)
            v_bc = c.position - mid
            cross = v_ab.cross(v_bc)
            dot = v_ab.dot(v_bc)
            angle = math.degrees(math.atan2(abs(cross), max(dot, 1e-9)))
            stride_angles.append(angle)

    fit = _midline_linear_fit(fps)
    if fit is not None:
        slope, intercept, angle_rad = fit
        m.midline_direction = angle_rad

        perp_distances: list[float] = []
        norm_factor = math.sqrt(slope * slope + 1)
        for f in fps:
            dist = abs(slope * f.position.x - f.position.y + intercept) / norm_factor
            perp_distances.append(dist)
        if perp_distances:
            m.trackway_width = 2.0 * sum(perp_distances) / len(perp_distances)

    if stride_lengths:
        m.stride_lengths = stride_lengths
        m.average_stride = sum(stride_lengths) / len(stride_lengths)
    if step_lengths:
        m.step_lengths = step_lengths
        m.average_step = sum(step_lengths) / len(step_lengths)
    if stride_angles:
        m.stride_angle = sum(stride_angles) / len(stride_angles)

    return m
