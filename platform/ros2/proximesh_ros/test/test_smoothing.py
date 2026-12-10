"""Tests for the position filter (proximesh_ros.smoothing) on synthetic tracks. Pure Python: no ROS, no library,
no hardware.

    cd platform/ros2/proximesh_ros && PYTHONPATH=. python -m unittest test.test_smoothing -v

Measurement model: the fix is the true position plus Gaussian noise of 0.12 m per axis, while the covariance handed
to the filter is the solver's (about 0.085 m per axis for three anchors around the tag), so the filter is also
tested with a covariance that is a little optimistic, as the solver's is on the bench. Tracks are sampled every
200 ms (the stock ranging block) and a seeded generator makes every number reproducible.
"""
import math
import random
import unittest

from proximesh_ros import smoothing as sm

DT_MS = 200
SIGMA = 0.12  # true position noise per axis, m
COV = 0.0072  # covariance the solver reports per axis, m^2
SEEDS = range(20)


def line(n=60, v=1.0):
    return [(0.5 + v * i * DT_MS / 1000.0, 1.5) for i in range(n)]


def turn(n=60, v=0.8, radius=1.5):
    """Straight, a 90 degree left arc, straight."""
    x, y, h = 0.8, 0.6, 0.0
    arc_steps = int(round((math.pi / 2) * radius / (v * DT_MS / 1000.0)))
    pts = []
    for i in range(n):
        if 15 <= i < 15 + arc_steps:
            h += (math.pi / 2) / arc_steps
        x += math.cos(h) * v * DT_MS / 1000.0
        y += math.sin(h) * v * DT_MS / 1000.0
        pts.append((x, y))
    return pts


def stop(n=60, v=1.0, moving=20):
    """1 m/s for 4 s, then standing still (the stop is instantaneous, harder than a real vehicle's)."""
    x, pts = 1.0, []
    for i in range(n):
        if i < moving:
            x += v * DT_MS / 1000.0
        pts.append((x, 1.5))
    return pts


def measure(truth, rng, outlier_p=0.0, outlier_m=1.0):
    """(t_ms, x, y, is_outlier) for each truth point."""
    out = []
    for i, (tx, ty) in enumerate(truth):
        x, y = tx + rng.gauss(0, SIGMA), ty + rng.gauss(0, SIGMA)
        bad = rng.random() < outlier_p
        if bad:
            a = rng.uniform(0, 2 * math.pi)
            x, y = x + outlier_m * math.cos(a), y + outlier_m * math.sin(a)
        out.append((100000 + i * DT_MS, x, y, bad))
    return out


def run_filter(cfg, truth, meas, skip=5):
    """Returns (raw RMS, filtered RMS, outputs) over the points after the first `skip`."""
    f = sm.PositionFilter(cfg, DT_MS)
    outs, se_raw, se_f, n = [], 0.0, 0.0, 0
    for i, ((tx, ty), (t, x, y, _)) in enumerate(zip(truth, meas)):
        o = f.update(t, x, y, COV, 0.0, COV, 2, i)
        outs.append(o)
        if i >= skip:
            se_raw += (x - tx) ** 2 + (y - ty) ** 2
            se_f += (o.x - tx) ** 2 + (o.y - ty) ** 2
            n += 1
    return math.sqrt(se_raw / n), math.sqrt(se_f / n), outs


def mean_rms(cfg, track, seeds=SEEDS, **kw):
    raw = filt = 0.0
    for s in seeds:
        truth = track()
        r, f, _ = run_filter(cfg, truth, measure(truth, random.Random(s), **kw))
        raw += r
        filt += f
    return raw / len(seeds), filt / len(seeds)


class Config(unittest.TestCase):
    def test_defaults_are_on(self):
        c = sm.FilterConfig.from_dict(None)
        self.assertEqual((c.enable, c.process_noise, c.gate, c.max_gap_s, c.max_gated), (True, 0.8, 3.5, 2.0, 3))
        self.assertEqual(sm.FilterConfig.from_dict({}), c)

    def test_values_are_read_and_checked(self):
        c = sm.FilterConfig.from_dict({"enable": False, "process_noise": 1.0, "gate": 4, "max_gap_s": 3,
                                       "max_gated": 5})
        self.assertEqual((c.enable, c.process_noise, c.gate, c.max_gap_s, c.max_gated), (False, 1.0, 4.0, 3.0, 5))
        for bad in ({"process_noise": 0}, {"process_noise": 50}, {"gate": 0.5}, {"gate": 20}, {"max_gap_s": 0.1},
                    {"max_gated": 0}, {"gait": 1}):
            with self.assertRaises(ValueError, msg=bad):
                sm.FilterConfig.from_dict(bad)


class Tracks(unittest.TestCase):
    cfg = sm.FilterConfig()

    def test_straight_line_is_smoother_than_raw(self):
        raw, filt = mean_rms(self.cfg, line)
        print(f"\nline  raw {raw:.3f} m  filtered {filt:.3f} m")
        self.assertLess(filt, 0.8 * raw)

    def test_turn_is_smoother_than_raw(self):
        raw, filt = mean_rms(self.cfg, turn)
        print(f"turn  raw {raw:.3f} m  filtered {filt:.3f} m")
        self.assertLess(filt, 0.9 * raw)

    def test_stop_is_smoother_than_raw_and_settles(self):
        raw, filt = mean_rms(self.cfg, stop)
        print(f"stop  raw {raw:.3f} m  filtered {filt:.3f} m")
        self.assertLess(filt, 0.9 * raw)
        # standing still for the last 4 s: the velocity estimate has decayed and the error is well below raw
        tail_raw = tail_f = 0.0
        for s in SEEDS:
            truth = stop()
            meas = measure(truth, random.Random(s))
            _, _, outs = run_filter(self.cfg, truth, meas)
            for (tx, ty), (_, x, y, _), o in list(zip(truth, meas, outs))[-20:]:
                tail_raw += (x - tx) ** 2 + (y - ty) ** 2
                tail_f += (o.x - tx) ** 2 + (o.y - ty) ** 2
        print(f"stop, last 4 s  raw {math.sqrt(tail_raw / 400):.3f} m  filtered {math.sqrt(tail_f / 400):.3f} m")
        self.assertLess(math.sqrt(tail_f), 0.7 * math.sqrt(tail_raw))

    def test_output_covariance_is_bounded_and_grows_when_coasting(self):
        f = sm.PositionFilter(self.cfg, DT_MS)
        truth = line()
        meas = measure(truth, random.Random(1))
        for i, (t, x, y, _) in enumerate(meas[:30]):
            o = f.update(t, x, y, COV, 0.0, COV, 2, i)
        self.assertLess(o.pxx, sm.MEAS_VAR_SCALE * COV)  # the fix's covariance as the filter weighs it
        self.assertLess(o.pyy, sm.MEAS_VAR_SCALE * COV)
        # a 1 m fix error is refused and the covariance grows with each coasted block
        t, x, y, _ = meas[30]
        g1 = f.update(t, x + 1.0, y, COV, 0.0, COV, 2, 30)
        g2 = f.update(t + DT_MS, x + 1.0, y, COV, 0.0, COV, 2, 31)
        self.assertEqual((g1.state, g2.state), (sm.GATED, sm.GATED))
        self.assertGreater(g2.pxx, g1.pxx)
        self.assertGreater(g1.pxx, o.pxx)

    def test_velocity_is_estimated(self):
        _, _, outs = run_filter(self.cfg, line(), measure(line(), random.Random(2)))
        self.assertAlmostEqual(outs[-1].vx, 1.0, delta=0.25)
        self.assertAlmostEqual(outs[-1].vy, 0.0, delta=0.25)


class Outliers(unittest.TestCase):
    cfg = sm.FilterConfig()

    def test_gross_outliers_are_refused(self):
        refused = total = passed = 0
        worst = 0.0
        for s in SEEDS:
            truth = line()
            meas = measure(truth, random.Random(s), outlier_p=0.1, outlier_m=1.0)
            _, _, outs = run_filter(self.cfg, truth, meas)
            for i, ((tx, ty), (_, _, _, bad), o) in enumerate(zip(truth, meas, outs)):
                if i < 5 or not bad:
                    continue
                total += 1
                refused += o.state == sm.GATED
                worst = max(worst, math.hypot(o.x - tx, o.y - ty))
        print(f"\noutliers (1.0 m, 10 %): {refused} of {total} refused, worst published error {worst:.2f} m")
        self.assertGreater(total, 50)
        self.assertGreaterEqual(refused / total, 0.9)

    def test_filtered_track_with_outliers_beats_raw(self):
        for track in (line, turn, stop):
            raw, filt = mean_rms(self.cfg, track, outlier_p=0.1, outlier_m=1.0)
            print(f"{track.__name__:5s} with outliers  raw {raw:.3f} m  filtered {filt:.3f} m")
            self.assertLess(filt, 0.6 * raw, track.__name__)

    def test_gated_fix_is_published_as_prediction(self):
        f = sm.PositionFilter(self.cfg, DT_MS)
        for i, (t, x, y, _) in enumerate(measure(line(), random.Random(3))[:25]):
            o = f.update(t, x, y, COV, 0.0, COV, 2, i)
        g = f.update(o_t(25), o.x + 2.0, o.y, COV, 0.0, COV, 2, 25)
        self.assertEqual(g.state, sm.GATED)
        self.assertAlmostEqual(g.x, o.x + 0.2, delta=0.15)  # moved on at about 1 m/s, not to the outlier

    def test_run_of_refusals_restarts_on_the_new_track(self):
        """The vehicle is moved by hand 3 m away: three fixes in a row are refused, the third restarts the filter."""
        f = sm.PositionFilter(self.cfg, DT_MS)
        meas = measure(stop(), random.Random(4))
        for i, (t, x, y, _) in enumerate(meas[:30]):
            o = f.update(t, x, y, COV, 0.0, COV, 2, i)
        states = []
        for k in range(1, 6):
            t, x, y, _ = meas[30 + k]
            o = f.update(t, x + 3.0, y, COV, 0.0, COV, 2, 30 + k)
            states.append(o.state)
        self.assertEqual(states, [sm.GATED, sm.GATED, sm.INIT, sm.OK, sm.OK])
        self.assertAlmostEqual(o.x, meas[35][1] + 3.0, delta=0.4)


def o_t(i):
    return 100000 + i * DT_MS


class Gaps(unittest.TestCase):
    cfg = sm.FilterConfig()

    def feed(self, f, meas, i0, i1, dx=0.0):
        o = None
        for i in range(i0, i1):
            t, x, y, _ = meas[i]
            o = f.update(t, x + dx, y, COV, 0.0, COV, 2, i)
        return o

    def test_lost_fixes_are_lost_and_do_not_move_the_state(self):
        f = sm.PositionFilter(self.cfg, DT_MS)
        meas = measure(line(), random.Random(5))
        self.feed(f, meas, 0, 20)
        o = f.update(o_t(20), 0.0, 0.0, 0.0, 0.0, 0.0, 0, 20)
        self.assertEqual(o.state, sm.LOST)
        self.assertFalse(o.has_position)
        o = self.feed(f, meas, 21, 22)  # next fix is used and the track continues
        self.assertEqual(o.state, sm.OK)

    def test_short_gap_keeps_the_track(self):
        f = sm.PositionFilter(self.cfg, DT_MS)
        truth = line()
        meas = measure(truth, random.Random(6))
        self.feed(f, meas, 0, 20)
        resets = f.counts["init"]
        o = self.feed(f, meas, 24, 25)  # four blocks (0.8 s) without a fix, vehicle kept going at 1 m/s
        self.assertEqual(f.counts["init"], resets)
        self.assertEqual(o.state, sm.OK)
        self.assertAlmostEqual(o.x, truth[24][0], delta=0.3)

    def test_long_gap_restarts_and_recovers(self):
        """Ranges lost for 3 s (above max_gap_s = 2 s) while the vehicle drove 3 m: the next fix restarts the filter
        and the track is right again at once, where a coasted prediction would be wrong."""
        f = sm.PositionFilter(self.cfg, DT_MS)
        truth = line(80)
        meas = measure(truth, random.Random(7))
        self.feed(f, meas, 0, 20)
        for i in range(20, 35):  # 15 blocks lost (3 s)
            f.update(meas[i][0], 0.0, 0.0, 0.0, 0.0, 0.0, 0, i)
        inits = f.counts["init"]
        t, x, y, _ = meas[35]
        o = f.update(t, x, y, COV, 0.0, COV, 2, 35)
        self.assertEqual(o.state, sm.INIT)
        self.assertEqual(f.counts["init"], inits + 1)
        self.assertEqual(f.counts["resets"], 1)
        self.assertAlmostEqual(o.x, x, places=6)  # restarted on the fix
        o = self.feed(f, meas, 36, 50)
        self.assertEqual(o.state, sm.OK)
        self.assertLess(math.hypot(o.x - truth[49][0], o.y - truth[49][1]), 0.3)

    def test_clock_stepping_back_restarts(self):
        f = sm.PositionFilter(self.cfg, DT_MS)
        meas = measure(line(), random.Random(8))
        self.feed(f, meas, 10, 20)
        o = f.update(1000, 5.0, 5.0, COV, 0.0, COV, 2, 3)
        self.assertEqual(o.state, sm.INIT)


class Switches(unittest.TestCase):
    def test_disabled_passes_the_fix_through(self):
        f = sm.PositionFilter(sm.FilterConfig(enable=False), DT_MS)
        o = f.update(1000, 1.5, 2.5, 0.01, 0.002, 0.02, 2, 1)
        self.assertEqual((o.state, o.x, o.y, o.pxx, o.pxy, o.pyy), (sm.OFF, 1.5, 2.5, 0.01, 0.002, 0.02))

    def test_bad_covariance_or_values_are_not_used(self):
        f = sm.PositionFilter(sm.FilterConfig(), DT_MS)
        self.assertEqual(f.update(1000, 1.0, 1.0, 0.0, 0.0, 0.0, 2, 1).state, sm.LOST)
        self.assertEqual(f.update(1200, float("nan"), 1.0, 0.01, 0.0, 0.01, 2, 2).state, sm.LOST)
        self.assertFalse(f.active)

    def test_block_index_is_the_time_base_when_it_agrees_with_the_clock(self):
        """Host arrival times jitter; two filters fed the same fixes, one with jittered times and exact block
        indexes, one with exact times, agree on the velocity to a few cm/s."""
        rng = random.Random(9)
        meas = measure(line(), rng)
        a = sm.PositionFilter(sm.FilterConfig(), DT_MS)
        b = sm.PositionFilter(sm.FilterConfig(), DT_MS)
        jr = random.Random(10)
        for i, (t, x, y, _) in enumerate(meas):
            oa = a.update(t + jr.randint(-40, 40), x, y, COV, 0.0, COV, 2, i)
            ob = b.update(t, x, y, COV, 0.0, COV, 2, i)
        self.assertAlmostEqual(oa.vx, ob.vx, delta=0.05)
        self.assertAlmostEqual(oa.x, ob.x, delta=0.05)


if __name__ == "__main__":
    unittest.main()
