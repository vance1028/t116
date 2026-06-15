from __future__ import annotations

import math
from dataclasses import dataclass

from .models import (
    BiomechanicsResult,
    Footprint,
    GaitType,
    Trackway,
    TrackwayMeasurements,
)

GRAVITY = 9.81

HIP_HEIGHT_RATIO_TABLE = {
    "theropod": 4.0,
    "sauropod": 5.5,
    "ornithopod": 4.5,
    "ankylosaur": 3.5,
    "ceratopsian": 3.8,
    "unknown": 4.0,
}

GRAVITY_M_S2 = 9.81

ALEXANDER_COEFFICIENT_MIN = 0.7
ALEXANDER_COEFFICIENT_MAX = 1.2
ALEXANDER_COEFFICIENT_MEAN = 0.9


def estimate_hip_height(
    footprints: list[Footprint],
    trackmaker_group: str = "unknown",
) -> tuple[float, float]:
    valid_lengths = [
        f.morphology.length for f in footprints if f.morphology.length > 0
    ]
    if not valid_lengths:
        return 0.0, HIP_HEIGHT_RATIO_TABLE.get("unknown", 4.0)
    avg_length = sum(valid_lengths) / len(valid_lengths)
    ratio = HIP_HEIGHT_RATIO_TABLE.get(trackmaker_group, HIP_HEIGHT_RATIO_TABLE["unknown"])
    hip_height = avg_length * ratio
    return hip_height, ratio


def alexander_speed(
    stride_length_cm: float,
    hip_height_cm: float,
    g: float = GRAVITY_M_S2,
    coeff_min: float = ALEXANDER_COEFFICIENT_MIN,
    coeff_max: float = ALEXANDER_COEFFICIENT_MAX,
    coeff_mean: float = ALEXANDER_COEFFICIENT_MEAN,
) -> tuple[float, float, float]:
    if hip_height_cm <= 0 or stride_length_cm <= 0:
        return 0.0, 0.0, 0.0
    h_m = hip_height_cm / 100.0
    s_m = stride_length_cm / 100.0
    relative_stride = s_m / h_m
    base = math.sqrt(g * h_m)

    def _speed(c: float) -> float:
        return c * base * math.sqrt(relative_stride)

    v_min = _speed(coeff_min)
    v_max = _speed(coeff_max)
    v_mean = _speed(coeff_mean)
    return v_min, v_max, v_mean


def classify_gait(
    stride_length: float,
    hip_height: float,
) -> tuple[GaitType, float, float]:
    if hip_height <= 0:
        return GaitType.WALKING, 0.0, 0.0
    ratio = stride_length / hip_height
    if ratio < 2.0:
        gait = GaitType.WALKING
        confidence = min(1.0, (2.0 - ratio) / 0.5)
    elif ratio < 3.0:
        gait = GaitType.TROTTING
        dist_to_walk = abs(ratio - 2.0)
        dist_to_run = abs(3.0 - ratio)
        confidence = 1.0 - min(dist_to_walk, dist_to_run) / 0.5
    else:
        gait = GaitType.RUNNING
        confidence = min(1.0, (ratio - 3.0) / 0.5)
    return gait, confidence, ratio


def compute_biomechanics(
    trackway: Trackway,
    measurements: TrackwayMeasurements,
    trackmaker_group: str = "unknown",
) -> BiomechanicsResult:
    result = BiomechanicsResult()
    fps = trackway.sorted_footprints()
    if not fps:
        return result

    hip_height, ratio = estimate_hip_height(fps, trackmaker_group)
    result.hip_height = hip_height
    result.hip_height_ratio = ratio

    stride = measurements.average_stride
    if stride > 0 and hip_height > 0:
        v_min, v_max, v_mean = alexander_speed(stride, hip_height)
        result.speed_min = v_min
        result.speed_max = v_max
        result.speed_mean = v_mean

        gait, conf, gait_ratio = classify_gait(stride, hip_height)
        result.gait = gait
        result.gait_confidence = conf
        result.gait_ratio = gait_ratio

    return result
