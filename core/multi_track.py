from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from .models import (
    Footprint,
    MultiTrackRelation,
    Point2D,
    Trackway,
    TrackwayMeasurements,
)


@dataclass
class TrackwayDirection:
    trackway_id: str
    direction_angle: float
    midpoint: Point2D
    start_point: Point2D
    end_point: Point2D
    linearity: float


def compute_trackway_direction(
    trackway: Trackway,
    measurements: Optional[TrackwayMeasurements] = None,
) -> Optional[TrackwayDirection]:
    fps = trackway.sorted_footprints()
    if len(fps) < 2:
        return None

    start = fps[0].position
    end = fps[-1].position
    vec = end - start
    direction = math.atan2(vec.y, vec.x)

    n = len(fps)
    sum_x = sum(f.position.x for f in fps)
    sum_y = sum(f.position.y for f in fps)
    midpoint = Point2D(sum_x / n, sum_y / n)

    path_len = 0.0
    for i in range(1, n):
        path_len += fps[i - 1].position.distance_to(fps[i].position)
    total_len = start.distance_to(end)
    linearity = total_len / path_len if path_len > 0 else 1.0

    return TrackwayDirection(
        trackway_id=trackway.id,
        direction_angle=measurements.midline_direction if measurements and measurements.midline_direction is not None else direction,
        midpoint=midpoint,
        start_point=start,
        end_point=end,
        linearity=linearity,
    )


def _angle_difference_deg(a: float, b: float) -> float:
    diff = abs(math.degrees(a) - math.degrees(b))
    diff = diff % 360.0
    if diff > 180.0:
        diff = 360.0 - diff
    return diff


def _point_to_line_distance(p: Point2D, a: Point2D, b: Point2D) -> float:
    ab = b - a
    if ab.magnitude() < 1e-12:
        return p.distance_to(a)
    ap = p - a
    cross = abs(ab.cross(ap))
    return cross / ab.magnitude()


def analyze_trackways(
    trackways: list[Trackway],
    measurements_map: Optional[dict[str, TrackwayMeasurements]] = None,
    angle_threshold_deg: float = 20.0,
    convergence_angle_threshold_deg: float = 30.0,
    distance_ratio_threshold: float = 2.5,
) -> list[MultiTrackRelation]:
    if len(trackways) < 2:
        return []

    measurements_map = measurements_map or {}
    directions: list[TrackwayDirection] = []
    for tw in trackways:
        meas = measurements_map.get(tw.id)
        d = compute_trackway_direction(tw, meas)
        if d is not None:
            directions.append(d)

    relations: list[MultiTrackRelation] = []
    for i in range(len(directions)):
        for j in range(i + 1, len(directions)):
            a = directions[i]
            b = directions[j]
            angle_diff = _angle_difference_deg(a.direction_angle, b.direction_angle)

            dist_mid = a.midpoint.distance_to(b.midpoint)

            len_a = a.start_point.distance_to(a.end_point)
            len_b = b.start_point.distance_to(b.end_point)
            avg_len = (len_a + len_b) / 2.0 if (len_a > 0 or len_b > 0) else 1.0

            d_ratio = dist_mid / max(avg_len, 1e-6)

            if angle_diff < angle_threshold_deg and d_ratio < distance_ratio_threshold:
                avg_linearity = (a.linearity + b.linearity) / 2.0
                conf = (1.0 - angle_diff / angle_threshold_deg) * (1.0 - d_ratio / distance_ratio_threshold)
                conf = conf * avg_linearity
                relations.append(
                    MultiTrackRelation(
                        trackway_a_id=a.trackway_id,
                        trackway_b_id=b.trackway_id,
                        relation_type="parallel_same_direction",
                        confidence=conf,
                        description=f"两条行迹大致平行同向，可能为结伴而行",
                        details={
                            "angle_diff_deg": round(angle_diff, 2),
                            "mid_distance": round(dist_mid, 2),
                            "distance_ratio": round(d_ratio, 2),
                        },
                    )
                )
                continue

            vec_a = a.end_point - a.start_point
            vec_b = b.end_point - b.start_point
            norm_a = vec_a.normalized()
            norm_b = vec_b.normalized()

            d1 = _point_to_line_distance(b.end_point, a.start_point, a.end_point)
            d2 = _point_to_line_distance(a.end_point, b.start_point, b.end_point)

            convergence_score = 0.0
            if avg_len > 0:
                convergence_score = 1.0 - min(d1, d2) / (avg_len * 2.0)
            convergence_score = max(0.0, min(1.0, convergence_score))

            angle_cross = abs(math.sin(a.direction_angle - b.direction_angle))
            if convergence_score > 0.5 and angle_cross > 0.3:
                conf = convergence_score * min(1.0, angle_cross / 0.7)
                relations.append(
                    MultiTrackRelation(
                        trackway_a_id=a.trackway_id,
                        trackway_b_id=b.trackway_id,
                        relation_type="converging_chase",
                        confidence=conf,
                        description="两条行迹有汇聚趋势，可能存在追逐行为",
                        details={
                            "angle_diff_deg": round(angle_diff, 2),
                            "convergence_score": round(convergence_score, 3),
                        },
                    )
                )

    return relations
