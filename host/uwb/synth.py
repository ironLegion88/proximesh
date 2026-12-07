#!/usr/bin/env python3
"""Synthetic UWB range generator (SIMULATED data, never hardware evidence).

Noise model per range: Gaussian noise, a positive NLOS bias applied with some
probability, and random dropouts. Output is CSV, seeded and reproducible.

  multilat: t_ms,ref_id,range_mm,truth_x_mm,truth_y_mm   (one row per received range)
  route:    t_ms,range_mm,odo_ds_mm,truth_s_mm            (empty range_mm = dropout)

The default layout is mirrored in core/loc/tests/test_loc.c.
"""
import argparse
import math
import random
import sys

ANCHORS = [(0.0, 0.0, 2.0), (6.0, 0.0, 2.0), (3.0, 5.0, 2.0)]  # x, y, z (m)
TAG_Z = 0.3
ROUTE_LEN = 8.0
ROUTE_ANCHOR = (-2.0, 0.0, 0.5)   # on the extension of the straight route
SPEED = 0.5                       # m/s
PERIOD_MS = 200                   # 5 Hz


def noisy(rng, true_m, sigma, p_nlos, bias_lo, bias_hi):
    r = true_m + rng.gauss(0.0, sigma)
    if rng.random() < p_nlos:
        r += rng.uniform(bias_lo, bias_hi)   # NLOS only lengthens the path
    return r


def multilat(rng, n, sigma, p_nlos, p_drop, bias_lo, bias_hi):
    rows = []
    for k in range(n):
        t = k * PERIOD_MS
        ph = 2 * math.pi * k * PERIOD_MS / 1000.0 / 40.0
        x = 3.0 + 2.2 * math.cos(ph)
        y = 2.5 + 1.8 * math.sin(2 * ph)
        for i, (ax, ay, az) in enumerate(ANCHORS):
            if rng.random() < p_drop:
                continue
            true = math.sqrt((x - ax) ** 2 + (y - ay) ** 2 + (az - TAG_Z) ** 2)
            r = noisy(rng, true, sigma, p_nlos, bias_lo, bias_hi)
            rows.append((t, i, round(r * 1000), round(x * 1000), round(y * 1000)))
    return "t_ms,ref_id,range_mm,truth_x_mm,truth_y_mm", rows


def route(rng, n, sigma, p_nlos, p_drop, bias_lo, bias_hi, odo_scale_err=0.01):
    rows = []
    s = 0.5
    ax, ay, az = ROUTE_ANCHOR
    for k in range(n):
        t = k * PERIOD_MS
        ds = SPEED * PERIOD_MS / 1000.0
        if s + ds > ROUTE_LEN - 0.5:
            ds = 0.0 if s >= ROUTE_LEN - 0.5 else ROUTE_LEN - 0.5 - s
        s += ds
        odo = ds * (1.0 + rng.gauss(0.0, odo_scale_err))
        true = math.sqrt((s - ax) ** 2 + ay ** 2 + (az - TAG_Z) ** 2)
        if rng.random() < p_drop:
            r = ""
        else:
            r = round(noisy(rng, true, sigma, p_nlos, bias_lo, bias_hi) * 1000)
        rows.append((t, r, round(odo * 1000), round(s * 1000)))
    return "t_ms,range_mm,odo_ds_mm,truth_s_mm", rows


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kind", choices=("multilat", "route"))
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--n", type=int, default=300, help="rounds")
    p.add_argument("--sigma", type=float, default=0.05, help="Gaussian sigma (m)")
    p.add_argument("--p-nlos", type=float, default=0.03)
    p.add_argument("--p-drop", type=float, default=0.05)
    p.add_argument("--bias-lo", type=float, default=0.3)
    p.add_argument("--bias-hi", type=float, default=1.0)
    p.add_argument("--out", help="output file (default stdout)")
    a = p.parse_args(argv)
    rng = random.Random(a.seed)
    fn = multilat if a.kind == "multilat" else route
    header, rows = fn(rng, a.n, a.sigma, a.p_nlos, a.p_drop, a.bias_lo, a.bias_hi)
    lines = ["# SIMULATED (host/uwb/synth.py) kind=%s seed=%d sigma=%.3f p_nlos=%.3f p_drop=%.3f"
             % (a.kind, a.seed, a.sigma, a.p_nlos, a.p_drop), header]
    lines += [",".join(str(v) for v in r) for r in rows]
    text = "\n".join(lines) + "\n"
    if a.out:
        with open(a.out, "w", newline="\n") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
