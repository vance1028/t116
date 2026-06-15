from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class FootSide(str, Enum):
    LEFT = "left"
    RIGHT = "right"


class GaitType(str, Enum):
    WALKING = "walking"
    TROTTING = "trotting"
    RUNNING = "running"


class ClawMark(str, Enum):
    NONE = "none"
    PRESENT = "present"
    UNCLEAR = "unclear"


@dataclass
class Point2D:
    x: float
    y: float

    def distance_to(self, other: "Point2D") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def to_tuple(self) -> tuple[float, float]:
        return (self.x, self.y)

    def __add__(self, other: "Point2D") -> "Point2D":
        return Point2D(self.x + other.x, self.y + other.y)

    def __sub__(self, other: "Point2D") -> "Point2D":
        return Point2D(self.x - other.x, self.y - other.y)

    def __mul__(self, scalar: float) -> "Point2D":
        return Point2D(self.x * scalar, self.y * scalar)

    def magnitude(self) -> float:
        return math.hypot(self.x, self.y)

    def normalized(self) -> "Point2D":
        mag = self.magnitude()
        if mag == 0:
            return Point2D(0, 0)
        return Point2D(self.x / mag, self.y / mag)

    def dot(self, other: "Point2D") -> float:
        return self.x * other.x + self.y * other.y

    def cross(self, other: "Point2D") -> float:
        return self.x * other.y - self.y * other.x


@dataclass
class FootprintMorphology:
    length: float = 0.0
    width: float = 0.0
    toe_count: int = 0
    claw_mark: ClawMark = ClawMark.UNCLEAR
    symmetry: float = 0.5
    rotation: float = 0.0
    notes: str = ""


@dataclass
class Footprint:
    position: Point2D
    side: FootSide
    morphology: FootprintMorphology = field(default_factory=FootprintMorphology)
    order: int = 0
    id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def midline_angle(self) -> float:
        return self.morphology.rotation


@dataclass
class Trackway:
    name: str
    footprints: list[Footprint] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    notes: str = ""
    site_name: str = ""
    discovered_date: str = ""

    def sorted_footprints(self) -> list[Footprint]:
        return sorted(self.footprints, key=lambda f: f.order)

    def add_footprint(self, fp: Footprint) -> None:
        if fp.order == 0 and self.footprints:
            fp.order = max(f.order for f in self.footprints) + 1
        self.footprints.append(fp)

    def remove_footprint(self, fp_id: str) -> bool:
        for i, f in enumerate(self.footprints):
            if f.id == fp_id:
                self.footprints.pop(i)
                return True
        return False

    def get_footprint(self, fp_id: str) -> Optional[Footprint]:
        for f in self.footprints:
            if f.id == fp_id:
                return f
        return None


@dataclass
class TrackwayMeasurements:
    stride_lengths: list[float] = field(default_factory=list)
    step_lengths: list[float] = field(default_factory=list)
    stride_angle: Optional[float] = None
    trackway_width: Optional[float] = None
    average_stride: float = 0.0
    average_step: float = 0.0
    midline_direction: Optional[float] = None


@dataclass
class BiomechanicsResult:
    hip_height: float = 0.0
    hip_height_ratio: float = 0.0
    speed_min: float = 0.0
    speed_max: float = 0.0
    speed_mean: float = 0.0
    gait: GaitType = GaitType.WALKING
    gait_confidence: float = 0.0
    gait_ratio: float = 0.0


@dataclass
class TrackmakerCandidate:
    group_name: str
    match_score: float
    matched_features: list[str]
    mismatched_features: list[str]
    description: str


@dataclass
class TrackwayAnalysis:
    trackway_id: str
    measurements: TrackwayMeasurements
    biomechanics: BiomechanicsResult
    trackmaker_candidates: list[TrackmakerCandidate]


@dataclass
class MultiTrackRelation:
    trackway_a_id: str
    trackway_b_id: str
    relation_type: str
    confidence: float
    description: str
    details: dict = field(default_factory=dict)
