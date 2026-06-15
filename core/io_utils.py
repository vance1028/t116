from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .models import (
    BiomechanicsResult,
    ClawMark,
    Footprint,
    FootSide,
    FootprintMorphology,
    GaitType,
    MultiTrackRelation,
    Point2D,
    TrackmakerCandidate,
    Trackway,
    TrackwayAnalysis,
    TrackwayMeasurements,
)


def footprint_to_dict(fp: Footprint) -> dict:
    return {
        "id": fp.id,
        "order": fp.order,
        "side": fp.side.value,
        "position": {"x": fp.position.x, "y": fp.position.y},
        "morphology": {
            "length": fp.morphology.length,
            "width": fp.morphology.width,
            "toe_count": fp.morphology.toe_count,
            "claw_mark": fp.morphology.claw_mark.value,
            "symmetry": fp.morphology.symmetry,
            "rotation": fp.morphology.rotation,
            "notes": fp.morphology.notes,
        },
    }


def footprint_from_dict(d: dict) -> Footprint:
    morph_data = d.get("morphology", {})
    return Footprint(
        id=d.get("id"),
        order=d.get("order", 0),
        side=FootSide(d.get("side", FootSide.LEFT.value)),
        position=Point2D(d["position"]["x"], d["position"]["y"]),
        morphology=FootprintMorphology(
            length=morph_data.get("length", 0.0),
            width=morph_data.get("width", 0.0),
            toe_count=morph_data.get("toe_count", 0),
            claw_mark=ClawMark(morph_data.get("claw_mark", ClawMark.UNCLEAR.value)),
            symmetry=morph_data.get("symmetry", 0.5),
            rotation=morph_data.get("rotation", 0.0),
            notes=morph_data.get("notes", ""),
        ),
    )


def trackway_to_dict(tw: Trackway) -> dict:
    return {
        "id": tw.id,
        "name": tw.name,
        "notes": tw.notes,
        "site_name": tw.site_name,
        "discovered_date": tw.discovered_date,
        "footprints": [footprint_to_dict(f) for f in tw.footprints],
    }


def trackway_from_dict(d: dict) -> Trackway:
    tw = Trackway(
        id=d.get("id"),
        name=d.get("name", "未命名行迹"),
        notes=d.get("notes", ""),
        site_name=d.get("site_name", ""),
        discovered_date=d.get("discovered_date", ""),
    )
    for fp_data in d.get("footprints", []):
        tw.footprints.append(footprint_from_dict(fp_data))
    return tw


def export_trackways_json(trackways: list[Trackway], filepath: str) -> None:
    data = {
        "version": "1.0",
        "exported_at": datetime.now().isoformat(),
        "trackways": [trackway_to_dict(t) for t in trackways],
    }
    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def import_trackways_json(filepath: str) -> list[Trackway]:
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [trackway_from_dict(d) for d in data.get("trackways", [])]


def import_footprints_csv(
    filepath: str,
    trackway_name: str = "导入的行迹",
) -> Trackway:
    tw = Trackway(name=trackway_name)
    with open(filepath, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        order = 0
        for row in reader:
            order += 1
            def _f(key: str, default: float = 0.0) -> float:
                v = row.get(key, "").strip()
                try:
                    return float(v) if v else default
                except (ValueError, TypeError):
                    return default

            def _i(key: str, default: int = 0) -> int:
                v = row.get(key, "").strip()
                try:
                    return int(v) if v else default
                except (ValueError, TypeError):
                    return default

            side_raw = str(row.get("side", "left")).strip().lower()
            if side_raw in ("r", "right", "右", "右脚"):
                side = FootSide.RIGHT
            else:
                side = FootSide.LEFT

            claw_raw = str(row.get("claw_mark", "unclear")).strip().lower()
            if claw_raw in ("present", "yes", "有", "1", "true"):
                claw = ClawMark.PRESENT
            elif claw_raw in ("none", "no", "无", "0", "false"):
                claw = ClawMark.NONE
            else:
                claw = ClawMark.UNCLEAR

            fp = Footprint(
                order=order,
                side=side,
                position=Point2D(_f("x"), _f("y")),
                morphology=FootprintMorphology(
                    length=_f("length"),
                    width=_f("width"),
                    toe_count=_i("toe_count"),
                    claw_mark=claw,
                    symmetry=_f("symmetry", 0.5),
                    rotation=_f("rotation"),
                    notes=str(row.get("notes", "")).strip(),
                ),
            )
            tw.footprints.append(fp)
    return tw


def export_analysis_report(
    trackways: list[Trackway],
    analyses: dict[str, TrackwayAnalysis],
    relations: list[MultiTrackRelation],
    filepath: str,
    format: str = "txt",
) -> None:
    lines: list[str] = []
    lines.append("=" * 70)
    lines.append("古生物足迹分析报告")
    lines.append(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"行迹数量: {len(trackways)}")
    lines.append("=" * 70)

    for tw in trackways:
        lines.append("")
        lines.append(f"【行迹】{tw.name}")
        lines.append(f"- ID: {tw.id}")
        if tw.site_name:
            lines.append(f"- 产地: {tw.site_name}")
        lines.append(f"- 足印数: {len(tw.footprints)}")

        analysis = analyses.get(tw.id)
        if analysis:
            m = analysis.measurements
            lines.append("")
            lines.append("  测量数据:")
            if m.stride_lengths:
                lines.append(f"  - 步幅（同脚间距）平均: {m.average_stride:.2f} cm")
                lines.append(f"    各步幅: {[round(x, 2) for x in m.stride_lengths]}")
            if m.step_lengths:
                lines.append(f"  - 复步（左右交替）平均: {m.average_step:.2f} cm")
                lines.append(f"    各复步: {[round(x, 2) for x in m.step_lengths]}")
            if m.stride_angle is not None:
                lines.append(f"  - 步角: {m.stride_angle:.2f}°")
            if m.trackway_width is not None:
                lines.append(f"  - 行迹宽度: {m.trackway_width:.2f} cm")
            if m.midline_direction is not None:
                lines.append(f"  - 中线方向角: {m.midline_direction:.4f} rad")

            b = analysis.biomechanics
            lines.append("")
            lines.append("  生物力学估算:")
            lines.append(f"  - 髋高: {b.hip_height:.2f} cm (比例系数 {b.hip_height_ratio})")
            lines.append(
                f"  - 速度 (Alexander公式): {b.speed_min:.2f} ~ {b.speed_max:.2f} m/s"
            )
            lines.append(f"    估算均值: {b.speed_mean:.2f} m/s")
            gait_zh = {
                GaitType.WALKING: "散步",
                GaitType.TROTTING: "小跑",
                GaitType.RUNNING: "奔跑",
            }.get(b.gait, b.gait.value)
            lines.append(f"  - 步态判定: {gait_zh} (置信度 {b.gait_confidence:.2f})")
            lines.append(f"  - 步幅髋高比 λ/h: {b.gait_ratio:.2f}")

            lines.append("")
            lines.append("  造迹者推断:")
            for i, cand in enumerate(analysis.trackmaker_candidates[:5], 1):
                lines.append(
                    f"    {i}. {cand.group_name} — 吻合度 {cand.match_score:.3f}"
                )
                if cand.matched_features:
                    lines.append(f"       吻合特征: {'; '.join(cand.matched_features[:3])}")
                if cand.mismatched_features:
                    lines.append(f"       偏离特征: {'; '.join(cand.mismatched_features[:3])}")

        lines.append("")
        lines.append("  足印明细:")
        lines.append(
            f"  {'序号':<4} {'侧':<4} {'x(cm)':>8} {'y(cm)':>8} "
            f"{'长(cm)':>8} {'宽(cm)':>8} {'趾数':<4} {'爪痕':<6} 备注"
        )
        for fp in tw.sorted_footprints():
            claw_map = {ClawMark.PRESENT.value: "有", ClawMark.NONE.value: "无"}
            claw_display = claw_map.get(fp.morphology.claw_mark.value, "?")
            lines.append(
                f"  {fp.order:<4} "
                f"{'左' if fp.side == FootSide.LEFT else '右':<4} "
                f"{fp.position.x:>8.2f} {fp.position.y:>8.2f} "
                f"{fp.morphology.length:>8.2f} {fp.morphology.width:>8.2f} "
                f"{fp.morphology.toe_count:<4} "
                f"{claw_display:<6} "
                f"{fp.morphology.notes}"
            )

    if relations:
        lines.append("")
        lines.append("=" * 70)
        lines.append("多行迹关系分析:")
        id_to_name = {tw.id: tw.name for tw in trackways}
        for r in relations:
            name_a = id_to_name.get(r.trackway_a_id, r.trackway_a_id)
            name_b = id_to_name.get(r.trackway_b_id, r.trackway_b_id)
            rel_zh = {
                "parallel_same_direction": "平行同向（结伴）",
                "converging_chase": "汇聚趋势（追逐）",
            }.get(r.relation_type, r.relation_type)
            lines.append(f"- [{name_a}] 与 [{name_b}]: {rel_zh}")
            lines.append(f"  置信度 {r.confidence:.2f} — {r.description}")
            if r.details:
                lines.append(f"  细节: {r.details}")

    content = "\n".join(lines) + "\n"

    path = Path(filepath)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


DEFAULT_STORAGE_DIR = os.path.join(
    os.path.expanduser("~"), ".paleo_tracks", "storage"
)


class ProjectStorage:
    def __init__(self, storage_dir: str = DEFAULT_STORAGE_DIR):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.projects_file = self.storage_dir / "projects.json"

    def list_projects(self) -> list[dict]:
        if not self.projects_file.exists():
            return []
        with open(self.projects_file, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_project(
        self,
        project_name: str,
        trackways: list[Trackway],
    ) -> None:
        projects = self.list_projects()
        project_file = self.storage_dir / f"{project_name}.json"
        export_trackways_json(trackways, str(project_file))
        existing = None
        for p in projects:
            if p["name"] == project_name:
                existing = p
                break
        if existing is None:
            projects.append({
                "name": project_name,
                "file": str(project_file),
                "saved_at": datetime.now().isoformat(),
                "trackway_count": len(trackways),
            })
        else:
            existing["saved_at"] = datetime.now().isoformat()
            existing["trackway_count"] = len(trackways)
            existing["file"] = str(project_file)
        with open(self.projects_file, "w", encoding="utf-8") as f:
            json.dump(projects, f, ensure_ascii=False, indent=2)

    def load_project(self, project_name: str) -> list[Trackway]:
        projects = self.list_projects()
        for p in projects:
            if p["name"] == project_name:
                return import_trackways_json(p["file"])
        return []

    def delete_project(self, project_name: str) -> bool:
        projects = self.list_projects()
        to_remove = None
        for p in projects:
            if p["name"] == project_name:
                to_remove = p
                break
        if to_remove is None:
            return False
        projects.remove(to_remove)
        with open(self.projects_file, "w", encoding="utf-8") as f:
            json.dump(projects, f, ensure_ascii=False, indent=2)
        fp = Path(to_remove["file"])
        if fp.exists():
            fp.unlink()
        return True
