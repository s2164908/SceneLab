"""Lane G, WP8-sweep-v2 d6: detection time and contact boundary with C's ray geometry (c0-2-design §3.4).
Rays from the front bumper at 6.25°·k, k = 0..4 (left side matters); an in-corridor hit needs the hit point |x| <= 1.5 m.
Pedestrian centre x(t) = -4.0 + vw·t on the crossing line; capsule radius 0.225. Car front reaches the corridor near
edge at TTC_0 (constant speed until detection). Contact predicted if the car cannot stop before the near edge after the
first in-corridor hit: v·(TTC_0 - t_hit) < v·t_lat + v²/(2a). Kinematics only; to check grid coverage, not a test."""
import math, json
VW, R, X0, TLAT, RANGE = 1.355855, 0.225, 4.0, 0.05, 35.0
ANG = [math.radians(6.25 * k) for k in range(5)]
def t_hit(v, ttc0, dt=0.002):
    t = 0.0
    while t < 8.0:
        D = v * ttc0 + R - v * t          # bumper to crossing line (pedestrian centre line)
        if D <= 0: return None
        xp = -X0 + VW * t
        for th in ANG:
            xr = -D * math.tan(th)        # left-side ray at the crossing line
            if abs(xr) <= 1.5 and math.hypot(D, xr) <= RANGE and abs(xp - xr) <= R / math.cos(th):
                return t
        t += dt
    return None
def contact(v, ttc0, a):
    th = t_hit(v, ttc0)
    if th is None: return True, None
    return v * (ttc0 - th) < v * TLAT + v * v / (2 * a), th
def main(argv=None):
    """Reads the grid json (default: wp8v2_grid.json next to this file) and writes the predictions (default:
    wp8v2_rays.json next to this file). Importing this module runs nothing; call t_hit() / contact() directly."""
    import argparse, os
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", default=os.path.join(here, "wp8v2_grid.json"))
    ap.add_argument("--out", default=os.path.join(here, "wp8v2_rays.json"))
    args = ap.parse_args(argv)
    grid = json.load(open(args.grid))
    out = {}
    for name, a, vs in (('dry', 6.1, range(3, 11)), ('wet', 4.5, (5, 10)), ('mud', 3.0, (5, 10))):
        for v in vs:
            lv = grid[str(v)]['levels']['in']; lo, hi = grid[str(v)]['window']
            ts = [round(lo + 0.01 * i, 2) for i in range(int((hi - lo) / 0.01) + 1)]
            res = [(t,) + contact(v, t, a) for t in ts]
            nc = [r[0] for r in res if not r[1]]
            # boundary = smallest ttc0 above which no contact within the window
            b = None
            for i, r in enumerate(res):
                if all(not x[1] for x in res[i:]): b = r[0]; break
            th_at = {t: (round(contact(v, t, a)[1], 2) if contact(v, t, a)[1] is not None else None) for t in lv}
            out[f"{name}{v}"] = {"boundary": b, "levels": lv, "window": [lo, hi], "t_hit_at_levels": th_at,
                                 "inside_grid": b is not None and lv[0] <= b <= lv[-1]}
            print(name, v, 'boundary', b, 'grid', lv[0], '-', lv[-1], 'win', lo, hi, '| t_hit@levels', th_at)
    json.dump(out, open(args.out, 'w'), indent=1)


if __name__ == '__main__':
    main()
