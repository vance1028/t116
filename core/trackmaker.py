from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .models import ClawMark, Footprint, TrackmakerCandidate


@dataclass
class TrackmakerProfile:
    group_name: str
    description: str
    toe_count_range: tuple[int, int]
    claw_mark: list[ClawMark]
    symmetry_range: tuple[float, float]
    length_width_ratio_range: tuple[float, float]
    weight: float = 1.0


TRACKMAKER_LIBRARY: list[TrackmakerProfile] = [
    TrackmakerProfile(
        group_name="兽脚类 (Theropoda)",
        description="肉食性两足恐龙，典型三趾，不对称明显，爪痕清晰尖锐",
        toe_count_range=(3, 3),
        claw_mark=[ClawMark.PRESENT],
        symmetry_range=(0.2, 0.55),
        length_width_ratio_range=(1.2, 2.0),
        weight=1.0,
    ),
    TrackmakerProfile(
        group_name="蜥脚类 (Sauropoda)",
        description="大型四足植食恐龙，前后足印差异大，前足椭圆后足肾形，五趾",
        toe_count_range=(4, 5),
        claw_mark=[ClawMark.PRESENT, ClawMark.UNCLEAR],
        symmetry_range=(0.45, 0.8),
        length_width_ratio_range=(0.6, 1.1),
        weight=1.0,
    ),
    TrackmakerProfile(
        group_name="鸟脚类 (Ornithopoda)",
        description="两足或兼性四足植食恐龙，三趾蹄状，对称较好，爪痕不明显",
        toe_count_range=(3, 4),
        claw_mark=[ClawMark.NONE, ClawMark.UNCLEAR],
        symmetry_range=(0.4, 0.75),
        length_width_ratio_range=(0.8, 1.4),
        weight=1.0,
    ),
    TrackmakerProfile(
        group_name="甲龙类 (Ankylosauria)",
        description="四足植食恐龙，足印短宽，五趾，爪痕钝",
        toe_count_range=(4, 5),
        claw_mark=[ClawMark.PRESENT, ClawMark.UNCLEAR],
        symmetry_range=(0.5, 0.8),
        length_width_ratio_range=(0.5, 0.9),
        weight=1.0,
    ),
    TrackmakerProfile(
        group_name="角龙类 (Ceratopsia)",
        description="四足植食恐龙，后足四趾，足印宽大",
        toe_count_range=(3, 4),
        claw_mark=[ClawMark.PRESENT, ClawMark.UNCLEAR],
        symmetry_range=(0.45, 0.75),
        length_width_ratio_range=(0.7, 1.1),
        weight=1.0,
    ),
]


def _score_range(value: float, low: float, high: float) -> float:
    if low <= value <= high:
        return 1.0
    spread = (high - low) * 0.5
    if value < low:
        diff = low - value
        return max(0.0, 1.0 - diff / max(spread, 1e-6))
    else:
        diff = value - high
        return max(0.0, 1.0 - diff / max(spread, 1e-6))


def match_footprint_to_trackmaker(
    fp: Footprint,
    library: Optional[list[TrackmakerProfile]] = None,
) -> list[TrackmakerCandidate]:
    library = library or TRACKMAKER_LIBRARY
    morph = fp.morphology
    lw_ratio = morph.length / morph.width if morph.width > 0 else 1.0
    results: list[TrackmakerCandidate] = []

    for profile in library:
        score = 0.0
        matched: list[str] = []
        mismatched: list[str] = []
        weight_sum = 0.0

        if morph.toe_count > 0:
            w = 2.0
            weight_sum += w
            toe_min, toe_max = profile.toe_count_range
            if toe_min <= morph.toe_count <= toe_max:
                score += w * 1.0
                matched.append(f"趾数 {morph.toe_count} 在 {toe_min}-{toe_max} 范围内")
            else:
                score += w * 0.0
                mismatched.append(f"趾数 {morph.toe_count} 超出 {toe_min}-{toe_max} 范围")

        if morph.claw_mark != ClawMark.UNCLEAR:
            w = 1.5
            weight_sum += w
            if morph.claw_mark in profile.claw_mark:
                score += w * 1.0
                matched.append(f"爪痕特征「{morph.claw_mark.value}」匹配")
            else:
                score += w * 0.3
                mismatched.append(f"爪痕「{morph.claw_mark.value}」不典型")

        w = 1.0
        weight_sum += w
        sym_score = _score_range(morph.symmetry, *profile.symmetry_range)
        score += w * sym_score
        if sym_score >= 0.8:
            matched.append(f"对称性 {morph.symmetry:.2f} 吻合度高")
        elif sym_score < 0.4:
            mismatched.append(f"对称性 {morph.symmetry:.2f} 偏离典型范围")

        if morph.width > 0 and morph.length > 0:
            w = 1.0
            weight_sum += w
            lw_score = _score_range(lw_ratio, *profile.length_width_ratio_range)
            score += w * lw_score
            if lw_score >= 0.8:
                matched.append(f"长宽比 {lw_ratio:.2f} 吻合度高")
            elif lw_score < 0.4:
                mismatched.append(f"长宽比 {lw_ratio:.2f} 偏离典型范围")

        final_score = (score / weight_sum) * profile.weight if weight_sum > 0 else 0.0
        results.append(
            TrackmakerCandidate(
                group_name=profile.group_name,
                match_score=final_score,
                matched_features=matched,
                mismatched_features=mismatched,
                description=profile.description,
            )
        )

    results.sort(key=lambda r: r.match_score, reverse=True)
    return results


def match_trackway_to_trackmaker(
    footprints: list[Footprint],
    library: Optional[list[TrackmakerProfile]] = None,
) -> list[TrackmakerCandidate]:
    library = library or TRACKMAKER_LIBRARY
    if not footprints:
        return []

    all_results: list[list[TrackmakerCandidate]] = []
    for fp in footprints:
        if fp.morphology.length > 0 or fp.morphology.toe_count > 0:
            all_results.append(match_footprint_to_trackmaker(fp, library))

    if not all_results:
        return []

    aggregated: dict[str, dict] = {}
    for profile in library:
        aggregated[profile.group_name] = {
            "scores": [],
            "matched": set(),
            "mismatched": set(),
            "description": profile.description,
        }

    for per_fp in all_results:
        for cand in per_fp:
            agg = aggregated[cand.group_name]
            agg["scores"].append(cand.match_score)
            for f in cand.matched_features:
                agg["matched"].add(f)
            for f in cand.mismatched_features:
                agg["mismatched"].add(f)

    results: list[TrackmakerCandidate] = []
    for name, agg in aggregated.items():
        if agg["scores"]:
            avg_score = sum(agg["scores"]) / len(agg["scores"])
            results.append(
                TrackmakerCandidate(
                    group_name=name,
                    match_score=avg_score,
                    matched_features=sorted(agg["matched"]),
                    mismatched_features=sorted(agg["mismatched"]),
                    description=agg["description"],
                )
            )

    results.sort(key=lambda r: r.match_score, reverse=True)
    return results
