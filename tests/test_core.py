from __future__ import annotations

import math
import sys
import os
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.models import (
    ClawMark,
    Footprint,
    FootSide,
    FootprintMorphology,
    GaitType,
    Point2D,
    Trackway,
)
from core.measurements import compute_trackway_measurements
from core.biomechanics import (
    alexander_speed,
    classify_gait,
    compute_biomechanics,
    estimate_hip_height,
)
from core.trackmaker import match_footprint_to_trackmaker, match_trackway_to_trackmaker
from core.multi_track import analyze_trackways, compute_trackway_direction
from core.analysis import (
    analyze_all,
    analyze_trackway,
    generate_converging_chase,
    generate_ornithopod_trackway,
    generate_parallel_pair,
    generate_sauropod_trackway,
    generate_straight_trackway,
)
from core.io_utils import (
    export_analysis_report,
    export_trackways_json,
    import_trackways_json,
)


def _fp(x, y, order, side, length=25, width=18, toe=3, claw=ClawMark.PRESENT, sym=0.4, rot=0):
    return Footprint(
        position=Point2D(x, y),
        order=order,
        side=side,
        morphology=FootprintMorphology(
            length=length, width=width, toe_count=toe,
            claw_mark=claw, symmetry=sym, rotation=rot,
        ),
    )


def build_perfect_straight(step=100.0, width=30.0, n=8, length=25, width_fp=18):
    tw = Trackway(name="完美直行迹")
    half = width / 2.0
    for i in range(n):
        side = FootSide.LEFT if i % 2 == 0 else FootSide.RIGHT
        along = (i // 2) * step + (0 if i % 2 == 0 else step / 2)
        y = -half if side == FootSide.LEFT else half
        tw.footprints.append(_fp(along, y, i + 1, side, length=length, width=width_fp))
    return tw


class TestModels(unittest.TestCase):
    def test_point_distance(self):
        a = Point2D(0, 0)
        b = Point2D(3, 4)
        self.assertAlmostEqual(a.distance_to(b), 5.0)

    def test_point_ops(self):
        a = Point2D(1, 2)
        b = Point2D(3, 4)
        self.assertEqual((a + b).x, 4)
        self.assertEqual((b - a).y, 2)
        self.assertAlmostEqual(Point2D(3, 4).magnitude(), 5.0)
        self.assertAlmostEqual(Point2D(3, 4).normalized().x, 0.6)


class TestMeasurements(unittest.TestCase):
    def test_perfect_straight_measurements(self):
        step = 100.0
        tw = build_perfect_straight(step=step, width=30.0, n=8)
        m = compute_trackway_measurements(tw)
        self.assertAlmostEqual(m.average_stride, step, places=2)
        self.assertGreater(len(m.stride_lengths), 0)
        self.assertGreater(len(m.step_lengths), 0)

    def test_step_length(self):
        step = 100.0
        tw = build_perfect_straight(step=step, width=30.0, n=8)
        m = compute_trackway_measurements(tw)
        expected_step = math.hypot(step / 2.0, 30.0)
        self.assertAlmostEqual(m.average_step, expected_step, places=1)

    def test_empty_trackway(self):
        tw = Trackway(name="空")
        m = compute_trackway_measurements(tw)
        self.assertEqual(m.average_stride, 0.0)
        self.assertEqual(m.average_step, 0.0)


class TestBiomechanics(unittest.TestCase):
    def test_hip_height(self):
        fp = _fp(0, 0, 1, FootSide.LEFT, length=25)
        h, r = estimate_hip_height([fp], "unknown")
        self.assertEqual(r, 4.0)
        self.assertAlmostEqual(h, 100.0)

    def test_alexander_speed_known_case(self):
        stride_cm = 200.0
        hip_cm = 100.0
        vmin, vmax, vmean = alexander_speed(stride_cm, hip_cm)
        self.assertLess(vmin, vmean)
        self.assertLess(vmean, vmax)
        h_m = hip_cm / 100.0
        s_m = stride_cm / 100.0
        expected_mean = 0.9 * math.sqrt(9.81 * h_m) * math.sqrt(s_m / h_m)
        self.assertAlmostEqual(vmean, expected_mean, places=4)
        self.assertLess(vmean, 15.0)

    def test_alexander_speed_zero(self):
        self.assertEqual(alexander_speed(0, 100), (0, 0, 0))
        self.assertEqual(alexander_speed(200, 0), (0, 0, 0))

    def test_classify_gait_thresholds(self):
        gait, conf, r = classify_gait(100, 100)
        self.assertEqual(gait, GaitType.WALKING)
        self.assertAlmostEqual(r, 1.0)

        gait, conf, r = classify_gait(250, 100)
        self.assertEqual(gait, GaitType.TROTTING)

        gait, conf, r = classify_gait(400, 100)
        self.assertEqual(gait, GaitType.RUNNING)

    def test_biomechanics_end_to_end(self):
        tw = build_perfect_straight(step=200.0, width=30.0, n=8, length=25)
        meas = compute_trackway_measurements(tw)
        bio = compute_biomechanics(tw, meas, "unknown")
        self.assertGreater(bio.hip_height, 0)
        self.assertGreater(bio.speed_mean, 0)
        self.assertIsNotNone(bio.gait)


class TestTrackmaker(unittest.TestCase):
    def test_theropod_match(self):
        fp = _fp(0, 0, 1, FootSide.LEFT, length=25, width=15, toe=3,
                 claw=ClawMark.PRESENT, sym=0.3)
        cands = match_footprint_to_trackmaker(fp)
        self.assertTrue(cands)
        self.assertIn("兽脚类", cands[0].group_name)
        self.assertGreater(cands[0].match_score, cands[-1].match_score)

    def test_sauropod_match(self):
        fp = _fp(0, 0, 1, FootSide.LEFT, length=60, width=80, toe=5,
                 claw=ClawMark.PRESENT, sym=0.7)
        cands = match_footprint_to_trackmaker(fp)
        self.assertTrue(cands)
        self.assertIn("蜥脚类", cands[0].group_name)

    def test_ornithopod_match(self):
        fp = _fp(0, 0, 1, FootSide.LEFT, length=20, width=22, toe=3,
                 claw=ClawMark.NONE, sym=0.65)
        cands = match_footprint_to_trackmaker(fp)
        self.assertTrue(cands)
        self.assertIn("鸟脚类", cands[0].group_name)

    def test_trackway_match(self):
        tw = generate_sauropod_trackway("蜥脚类测试")
        cands = match_trackway_to_trackmaker(tw.sorted_footprints())
        self.assertTrue(cands)
        self.assertIn("蜥脚类", cands[0].group_name)


class TestMultiTrack(unittest.TestCase):
    def test_parallel_same_direction(self):
        tw_a, tw_b = generate_parallel_pair("A", "B", separation=60.0)
        rels = analyze_trackways([tw_a, tw_b])
        self.assertTrue(any(r.relation_type == "parallel_same_direction" for r in rels))

    def test_converging(self):
        hunter, prey = generate_converging_chase("H", "P", angle_diff_deg=40.0)
        rels = analyze_trackways([hunter, prey])
        types = [r.relation_type for r in rels]
        self.assertIn("converging_chase", types)

    def test_single_trackway_no_relation(self):
        tw = generate_straight_trackway("单条")
        self.assertEqual(analyze_trackways([tw]), [])

    def test_direction_computation(self):
        tw = build_perfect_straight(step=100, width=30, n=6)
        d = compute_trackway_direction(tw)
        self.assertIsNotNone(d)
        self.assertGreater(abs(math.cos(d.direction_angle)), 0.98)


class TestAnalysisIntegration(unittest.TestCase):
    def test_analyze_trackway_full(self):
        tw = generate_straight_trackway()
        analysis = analyze_trackway(tw)
        self.assertEqual(analysis.trackway_id, tw.id)
        self.assertIsNotNone(analysis.measurements)
        self.assertIsNotNone(analysis.biomechanics)
        self.assertTrue(analysis.trackmaker_candidates)

    def test_analyze_all(self):
        tws = [generate_straight_trackway(f"行迹{i}") for i in range(3)]
        results = analyze_all(tws)
        self.assertEqual(len(results), 3)
        for tw in tws:
            self.assertIn(tw.id, results)

    def test_deterministic(self):
        tw = build_perfect_straight(step=100, width=30, n=8, length=25)
        a1 = analyze_trackway(tw)
        a2 = analyze_trackway(tw)
        self.assertAlmostEqual(a1.measurements.average_stride, a2.measurements.average_stride)
        self.assertAlmostEqual(a1.biomechanics.speed_mean, a2.biomechanics.speed_mean)
        self.assertEqual(a1.trackmaker_candidates[0].group_name, a2.trackmaker_candidates[0].group_name)
        self.assertEqual(a1.biomechanics.gait, a2.biomechanics.gait)


class TestIO(unittest.TestCase):
    def test_json_roundtrip(self, tmp_path=None):
        import tempfile
        tws = [
            generate_straight_trackway("A"),
            generate_sauropod_trackway("B"),
        ]
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "test.json")
            export_trackways_json(tws, path)
            loaded = import_trackways_json(path)
        self.assertEqual(len(loaded), 2)
        self.assertEqual(loaded[0].name, "A")
        self.assertEqual(loaded[1].name, "B")
        self.assertEqual(len(loaded[0].footprints), len(tws[0].footprints))
        self.assertAlmostEqual(loaded[0].footprints[0].position.x, tws[0].footprints[0].position.x)

    def test_report_generation(self):
        import tempfile
        tws = [
            generate_straight_trackway("测试行迹"),
            generate_sauropod_trackway("蜥脚类行迹"),
        ]
        analyses = analyze_all(tws)
        meas_map = {tid: a.measurements for tid, a in analyses.items()}
        from core.multi_track import analyze_trackways
        rels = analyze_trackways(tws, meas_map)
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "report.txt")
            export_analysis_report(tws, analyses, rels, path)
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
        self.assertIn("古生物足迹分析报告", content)
        self.assertIn("测试行迹", content)


if __name__ == "__main__":
    unittest.main()
