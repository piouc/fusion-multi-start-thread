import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'MultiStartThread'))

from lib.geometry import (FaceInfo, derive, effective, validate, ridge_profile, breakpoints, build_ridge, all_ridges, fade,
                          fade_slope, root_flat, canonical_axis, canonical_radial, dot)
from lib.params import ThreadParams, PRESETS


def fdm_params(**kw):
    base = dict(preset='FDM 70° (3D print)', starts=4, pitch=3.0, thread_angle=70.0, thread_depth=1.0,
                crest_flat=0.6, crest_chamfer=0.0, length=30.0, start_offset=2.0, overlap=0.2,
                runout_angle=25.0, radial_clearance=0.3, axial_clearance=0.2, full_length=False)
    base.update(kw)
    return ThreadParams(**base)


def neck_face():
    return FaceInfo(radius=50.0, axis_point=(0, 0, 0), axis_dir=(0, 0, 1), radial_ref=(1, 0, 0),
                    z_min=0.0, z_max=60.0, is_external=True)


def hole_face():
    return FaceInfo(radius=50.0, axis_point=(0, 0, 0), axis_dir=(0, 0, 1), radial_ref=(1, 0, 0),
                    z_min=0.0, z_max=34.0, is_external=False)


def radius_of(p):
    return math.hypot(p[0], p[1])


class PresetTest(unittest.TestCase):
    def test_presets_close_the_pitch(self):
        for name in PRESETS:
            p = ThreadParams(preset=name, pitch=2.0).apply_preset()
            self.assertGreaterEqual(root_flat(p), -1e-9, name)
            total = p.crest_flat + root_flat(p) + 2 * p.thread_depth * math.tan(math.radians(p.thread_angle / 2))
            self.assertAlmostEqual(total, 2.0, places=9)

    def test_fdm_preset(self):
        p = ThreadParams(preset='FDM 70° (3D print)', pitch=3.0).apply_preset()
        self.assertAlmostEqual(p.thread_depth, 1.0)
        self.assertAlmostEqual(p.crest_flat, 0.6)
        self.assertAlmostEqual(root_flat(p), 1.0, places=3)

    def test_custom_preset_is_untouched(self):
        p = ThreadParams(preset='Custom', pitch=5.0, thread_depth=0.7).apply_preset()
        self.assertAlmostEqual(p.thread_depth, 0.7)


class DerivedTest(unittest.TestCase):
    def test_external_crest_is_face_minus_clearance(self):
        d = derive(fdm_params(), neck_face())
        self.assertAlmostEqual(d.major_dia, 99.4)
        self.assertAlmostEqual(d.minor_dia, 97.4)
        self.assertAlmostEqual(d.base_radius, 48.7)
        self.assertAlmostEqual(d.mate_major_dia, 100.0)
        self.assertAlmostEqual(d.lead, 12.0)
        self.assertAlmostEqual(d.sweep_deg, 900.0)
        self.assertAlmostEqual(d.ridge_crest_width, 0.6)
        self.assertAlmostEqual(d.ridge_base_width, 2.0, places=3)

    def test_internal_root_is_hole(self):
        d = derive(fdm_params(), hole_face())
        self.assertAlmostEqual(d.major_dia, 100.0)
        self.assertAlmostEqual(d.minor_dia, 98.0)
        self.assertAlmostEqual(d.base_radius, 50.0)
        self.assertAlmostEqual(d.mate_major_dia, 99.4)
        self.assertAlmostEqual(d.mate_minor_dia, 97.4)
        self.assertAlmostEqual(d.ridge_crest_width, 1.0 - 0.4, places=3)
        self.assertAlmostEqual(d.ridge_base_width, 2.4 - 0.4, places=3)

    def test_same_nominal_diameter_leaves_radial_clearance(self):
        ext = derive(fdm_params(), neck_face())
        hole = derive(fdm_params(), hole_face())
        self.assertAlmostEqual(hole.major_dia / 2 - ext.major_dia / 2, 0.3)
        self.assertAlmostEqual(hole.minor_dia / 2 - ext.minor_dia / 2, 0.3)


class FullLengthTest(unittest.TestCase):
    def test_full_length_follows_face(self):
        p = effective(fdm_params(full_length=True, length=5.0, start_offset=1.5), neck_face())
        self.assertAlmostEqual(p.length, 57.0)
        self.assertAlmostEqual(derive(p, neck_face()).sweep_deg, 360.0 * 57.0 / 12.0)

    def test_fixed_length_is_kept(self):
        self.assertAlmostEqual(effective(fdm_params(length=5.0), neck_face()).length, 5.0)

    def test_face_too_short(self):
        p = effective(fdm_params(full_length=True, start_offset=40.0), neck_face())
        self.assertTrue(any('too short' in e for e in validate(p, neck_face())))

    def test_default_is_full_length(self):
        self.assertTrue(ThreadParams().full_length)


class ValidateTest(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(validate(fdm_params(), neck_face()), [])
        self.assertEqual(validate(fdm_params(), hole_face()), [])
        self.assertEqual(validate(ThreadParams()), [])

    def test_negative_root_flat(self):
        self.assertTrue(any('Root flat' in e for e in validate(fdm_params(thread_depth=2.5), neck_face())))

    def test_chamfer_too_big(self):
        self.assertTrue(any('chamfer' in e for e in validate(fdm_params(crest_chamfer=0.3), neck_face())))

    def test_length_exceeds_face(self):
        self.assertTrue(any('exceeds' in e for e in validate(fdm_params(length=40.0), hole_face())))

    def test_runout_too_long(self):
        self.assertTrue(any('run-out' in e for e in validate(fdm_params(length=1.0), neck_face())))

    def test_internal_crest_vanishes(self):
        self.assertTrue(any('Axial clearance' in e for e in validate(fdm_params(axial_clearance=0.5), hole_face())))

    def test_too_deep_for_radius(self):
        small = FaceInfo(radius=2.0, axis_point=(0, 0, 0), axis_dir=(0, 0, 1), radial_ref=(1, 0, 0),
                         z_min=0.0, z_max=60.0, is_external=True)
        self.assertTrue(any('too large' in e for e in validate(fdm_params(), small)))


class ProfileTest(unittest.TestCase):
    def test_external_ridge(self):
        pts = ridge_profile(fdm_params(), True)
        self.assertEqual(len(pts), 4)
        self.assertAlmostEqual(pts[2][0] - pts[3][0], 0.6)
        self.assertAlmostEqual(pts[2][1], 1.0)
        self.assertAlmostEqual(pts[0][1], -0.2)
        self.assertGreater(pts[1][0] - pts[0][0], 2.0)

    def test_chamfer_adds_two_points(self):
        pts = ridge_profile(fdm_params(crest_chamfer=0.1), True)
        self.assertEqual(len(pts), 6)
        self.assertAlmostEqual(pts[3][0] - pts[4][0], 0.4)

    def test_profile_is_counter_clockwise(self):
        pts = ridge_profile(fdm_params(crest_chamfer=0.1), False)
        area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
        self.assertGreater(area, 0)


class RunoutTest(unittest.TestCase):
    def test_fade_ends_fully_sunk(self):
        p = fdm_params()
        self.assertAlmostEqual(fade(0.0, p, 900.0), 1.1)
        self.assertAlmostEqual(fade(900.0, p, 900.0), 1.1)
        self.assertEqual(fade(25.0, p, 900.0), 0.0)
        self.assertEqual(fade(450.0, p, 900.0), 0.0)

    def test_fade_slope_matches_finite_difference(self):
        p = fdm_params()
        for deg in (5.0, 12.5, 20.0, 880.0, 895.0):
            h = 1e-4
            numeric = (fade(deg + h, p, 900.0) - fade(deg - h, p, 900.0)) / (2 * math.radians(h))
            self.assertAlmostEqual(fade_slope(deg, p, 900.0), numeric, places=4)

    def test_no_runout(self):
        p = fdm_params(runout_start=False, runout_end=False)
        self.assertEqual(fade(0.0, p, 900.0), 0.0)

    def test_breakpoints_cover_sweep_and_runouts(self):
        p = fdm_params(segments_per_turn=24)
        marks = breakpoints(p, 900.0)
        self.assertEqual(marks[0], 0.0)
        self.assertAlmostEqual(marks[-1], 900.0)
        self.assertIn(25.0, marks)
        self.assertTrue(any(abs(m - 875.0) < 1e-9 for m in marks))
        self.assertTrue(all(b > a for a, b in zip(marks, marks[1:])))
        self.assertLessEqual(max(b - a for a, b in zip(marks, marks[1:])), 15.0 + 1e-9)
        self.assertEqual(len([m for m in marks if m <= 25.0 + 1e-9]), 7)


class RidgeTest(unittest.TestCase):
    def test_knots_match_control_points(self):
        d, frame, ridge = build_ridge(fdm_params(), neck_face())
        self.assertEqual(len(ridge.curves), 4)
        for cps in ridge.curves:
            self.assertEqual(len(ridge.knots), len(cps) + 4)

    def test_external_crest_reaches_face_minus_clearance(self):
        p = fdm_params(runout_start=False, runout_end=False)
        d, frame, ridge = build_ridge(p, neck_face())
        radii = sorted(radius_of(q) for q in ridge.start_section)
        self.assertAlmostEqual(radii[-1], 49.7)
        self.assertAlmostEqual(radii[0], 48.5)

    def test_external_runout_sinks_below_root(self):
        d, frame, ridge = build_ridge(fdm_params(), neck_face())
        self.assertLess(max(radius_of(q) for q in ridge.start_section), d.base_radius)
        self.assertLess(max(radius_of(q) for q in ridge.end_section), d.base_radius)

    def test_internal_ridge_grows_inward_and_sinks_outward(self):
        p = fdm_params(runout_start=False, runout_end=False)
        d, frame, ridge = build_ridge(p, hole_face())
        radii = sorted(radius_of(q) for q in ridge.start_section)
        self.assertAlmostEqual(radii[0], 49.0)
        self.assertAlmostEqual(radii[-1], 50.2)
        d, frame, ridge = build_ridge(fdm_params(), hole_face())
        self.assertGreater(min(radius_of(q) for q in ridge.start_section), 50.0)

    def test_external_and_internal_are_half_a_pitch_apart(self):
        p = fdm_params(runout_start=False, runout_end=False)
        _, _, ext = build_ridge(p, neck_face())
        _, _, hole = build_ridge(p, hole_face())
        a_ext = math.degrees(math.atan2(ext.start_section[0][1], ext.start_section[0][0]))
        a_int = math.degrees(math.atan2(hole.start_section[0][1], hole.start_section[0][0]))
        self.assertAlmostEqual(a_ext - a_int, 180.0 / p.starts)

    def test_axial_extent(self):
        p = fdm_params()
        _, _, ridge = build_ridge(p, neck_face())
        crest_mid_start = (ridge.start_section[2][2] + ridge.start_section[3][2]) / 2
        crest_mid_end = (ridge.end_section[2][2] + ridge.end_section[3][2]) / 2
        self.assertAlmostEqual(crest_mid_start, 2.0)
        self.assertAlmostEqual(crest_mid_end, 32.0)

    def test_flip_start_runs_downward(self):
        p = fdm_params(flip_start=True)
        _, _, ridge = build_ridge(p, neck_face())
        self.assertAlmostEqual((ridge.start_section[2][2] + ridge.start_section[3][2]) / 2, 58.0)
        self.assertAlmostEqual((ridge.end_section[2][2] + ridge.end_section[3][2]) / 2, 28.0)

    def test_left_hand_mirrors_rotation(self):
        p = fdm_params(runout_start=False, runout_end=False, starts=1, length=0.75)
        _, _, right = build_ridge(p, hole_face())
        _, _, left = build_ridge(p.copy(left_hand=True), hole_face())
        self.assertGreater(right.end_section[0][1], 0)
        self.assertLess(left.end_section[0][1], 0)
        self.assertAlmostEqual(right.end_section[0][0], left.end_section[0][0])

    def test_curve_stays_on_helix(self):
        p = fdm_params(runout_start=False, runout_end=False, segments_per_turn=16)
        d, frame, ridge = build_ridge(p, neck_face())
        cps = ridge.curves[2]
        worst = 0.0
        n = (len(cps) - 2) // 2
        marks = breakpoints(p, d.sweep_deg)
        for i in range(n):
            w0, w1 = math.radians(marks[i]), math.radians(marks[i + 1])
            theta0 = math.pi / p.starts + w0
            theta1 = math.pi / p.starts + w1
            a = (49.7 * math.cos(theta0), 49.7 * math.sin(theta0))
            b = (49.7 * math.cos(theta1), 49.7 * math.sin(theta1))
            b1, b2 = cps[2 * i + 1], cps[2 * i + 2]
            mid = tuple((a[k] + 3 * b1[k] + 3 * b2[k] + b[k]) / 8 for k in range(2))
            worst = max(worst, abs(math.hypot(mid[0], mid[1]) - 49.7))
        self.assertLess(worst, 1e-5)


class StartsTest(unittest.TestCase):
    def test_starts_are_evenly_rotated(self):
        p = fdm_params(runout_start=False, runout_end=False)
        d, frame, ridges = all_ridges(p, hole_face())
        self.assertEqual(len(ridges), 4)
        angles = [math.degrees(math.atan2(r.start_section[0][1], r.start_section[0][0])) % 360 for r in ridges]
        self.assertEqual([round(a) for a in angles], [0, 90, 180, 270])
        for r in ridges:
            self.assertAlmostEqual(r.start_section[0][2], ridges[0].start_section[0][2])
            self.assertAlmostEqual(radius_of(r.end_section[2]), radius_of(ridges[0].end_section[2]))


class AxisTest(unittest.TestCase):
    def test_canonical_axis_points_positive(self):
        self.assertEqual(canonical_axis((0, 0, -1)), (0.0, 0.0, 1.0))
        self.assertEqual(canonical_axis((0, 2, 0)), (0.0, 1.0, 0.0))

    def test_canonical_radial_is_perpendicular(self):
        for axis in ((0, 0, 1), (1, 0, 0), (0.6, 0.8, 0)):
            r = canonical_radial(axis)
            self.assertAlmostEqual(dot(r, axis), 0.0)
            self.assertAlmostEqual(dot(r, r), 1.0)


if __name__ == '__main__':
    unittest.main()
