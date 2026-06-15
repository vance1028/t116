from __future__ import annotations

import math
import random
from typing import Optional

from .models import (
    ClawMark,
    Footprint,
    FootSide,
    FootprintMorphology,
    Point2D,
    Trackway,
    TrackwayAnalysis,
    TrackwayMeasurements,
)
from .measurements import compute_trackway_measurements
from .biomechanics import compute_biomechanics
from .trackmaker import match_trackway_to_trackmaker


def analyze_trackway(trackway: Trackway) -> TrackwayAnalysis:
    measurements = compute_trackway_measurements(trackway)
    biomechanics = compute_biomechanics(trackway, measurements)
    candidates = match_trackway_to_trackmaker(trackway.sorted_footprints())
    return TrackwayAnalysis(
        trackway_id=trackway.id,
        measurements=measurements,
        biomechanics=biomechanics,
        trackmaker_candidates=candidates,
    )


def analyze_all(trackways: list[Trackway]) -> dict[str, TrackwayAnalysis]:
    return {tw.id: analyze_trackway(tw) for tw in trackways}


def _make_footprint(
    x: float,
    y: float,
    order: int,
    side: FootSide,
    length: float,
    width: float,
    toe_count: int = 3,
    claw: ClawMark = ClawMark.PRESENT,
    symmetry: float = 0.4,
    rotation: float = 0.0,
) -> Footprint:
    return Footprint(
        position=Point2D(x, y),
        order=order,
        side=side,
        morphology=FootprintMorphology(
            length=length,
            width=width,
            toe_count=toe_count,
            claw_mark=claw,
            symmetry=symmetry,
            rotation=rotation,
        ),
    )


def generate_straight_trackway(
    name: str = "直行迹",
    foot_length: float = 25.0,
    foot_width: float = 18.0,
    step: float = 100.0,
    track_width: float = 30.0,
    n_prints: int = 10,
    toe_count: int = 3,
    claw: ClawMark = ClawMark.PRESENT,
    symmetry: float = 0.4,
    start_x: float = 100.0,
    start_y: float = 200.0,
    noise: float = 2.0,
) -> Trackway:
    tw = Trackway(name=name)
    half = track_width / 2.0
    for i in range(n_prints):
        side = FootSide.LEFT if i % 2 == 0 else FootSide.RIGHT
        offset_y = -half if side == FootSide.LEFT else half
        ox = random.uniform(-noise, noise)
        oy = random.uniform(-noise, noise)
        x = start_x + (i // 2) * step + (0 if i % 2 == 0 else step / 2) + ox
        y = start_y + offset_y + oy
        fp = _make_footprint(
            x=x, y=y, order=i + 1, side=side,
            length=foot_length, width=foot_width,
            toe_count=toe_count, claw=claw, symmetry=symmetry,
        )
        tw.footprints.append(fp)
    return tw


def generate_parallel_pair(
    name_a: str = "行迹A",
    name_b: str = "行迹B",
    separation: float = 80.0,
) -> list[Trackway]:
    tw_a = generate_straight_trackway(name_a, n_prints=8, start_y=300, noise=1.5)
    tw_b = generate_straight_trackway(name_b, n_prints=8, start_y=300 + separation, noise=1.5)
    return [tw_a, tw_b]


def generate_converging_chase(
    name_hunter: str = "追逐者",
    name_prey: str = "被追者",
    angle_diff_deg: float = 30.0,
) -> list[Trackway]:
    hunter = generate_straight_trackway(name_hunter, foot_length=30, n_prints=8, start_x=50, start_y=100, noise=1.0)
    angle = math.radians(angle_diff_deg)
    cos_a = math.cos(angle)
    sin_a = math.sin(angle)
    prey = Trackway(name=name_prey)
    step = 110.0
    track_width = 35.0
    half = track_width / 2.0
    sx, sy = 300.0, 300.0
    for i in range(8):
        side = FootSide.LEFT if i % 2 == 0 else FootSide.RIGHT
        along = (i // 2) * step + (0 if i % 2 == 0 else step / 2)
        perp = -half if side == FootSide.LEFT else half
        x = sx + along * cos_a - perp * sin_a
        y = sy + along * sin_a + perp * cos_a
        fp = _make_footprint(
            x=x, y=y, order=i + 1, side=side,
            length=22, width=15, toe_count=3, claw=ClawMark.PRESENT, symmetry=0.45,
        )
        prey.footprints.append(fp)
    return [hunter, prey]


def generate_sauropod_trackway(name: str = "蜥脚类行迹") -> Trackway:
    return generate_straight_trackway(
        name=name,
        foot_length=60.0,
        foot_width=75.0,
        step=140.0,
        track_width=90.0,
        n_prints=8,
        toe_count=5,
        claw=ClawMark.PRESENT,
        symmetry=0.7,
        start_x=50,
        start_y=500,
        noise=3.0,
    )


def generate_ornithopod_trackway(name: str = "鸟脚类行迹") -> Trackway:
    return generate_straight_trackway(
        name=name,
        foot_length=20.0,
        foot_width=22.0,
        step=90.0,
        track_width=35.0,
        n_prints=10,
        toe_count=3,
        claw=ClawMark.NONE,
        symmetry=0.6,
        start_x=50,
        start_y=700,
        noise=2.0,
    )
