"""Group totals check: does valuing by the median ratio get each group's TOTAL dollars right?

The median is the right ratio for one lot, but a group's share of the levy depends on its total value, and New Jersey's own
class ratios are total assessments over total prices (Twp. of Jefferson v. Director, 427 N.J. Super. 347). So every sale is
predicted from other lots' sales exactly as the model values a lot, and the group's factor is
    F = sum(predicted value) / sum(price moved to January 2026).
A group's neighbor ratios are multiplied by F, which changes its total and leaves the spread between its lots alone.
Only the groups with 200+ sales whose factor holds up on later sales get one: houses, condo units, apartment buildings
under $10M and commercial under $1M. Mid-size commercial comes out ~16% low only because of a few redevelopment sites, and
the $10M+ and land groups have too few sales, so they keep the median (user, Dec 29, 2026)."""
import collections
import numpy as np
GROUPS = ("res", "condo", "apt", "com:s")

def factors(sales, by_g, trees, city_med, radius, xy):
    out = {}
    for g in GROUPS:
        v = by_g[g]; tree, _ = trees[g]
        lot = [s.get("cx") or (s["k"][0] if s["k"] else (s.get("lk") or (id(s),))[0]) for s in v]
        ra = np.array([s["ra"] for s in v]); units = collections.defaultdict(list)
        for i, k in enumerate(lot): units[k].append(i)
        est = tot = 0.0
        for i, s in enumerate(v):
            q = xy(s["x"], s["y"]); P = tree.data; k = 200
            while True:                                 # nearest sales, widened until 25 other lots' sales are in hand
                d, jj = tree.query(q, k=min(k, len(v)), distance_upper_bound=radius[g] + 1e-6)
                c = [(round(float(a), 3), -v[j]["t"], int(j)) for a, j in zip(d, jj) if j < len(v) and lot[j] != lot[i]]
                if len(c) >= 40 or k >= len(v) or not np.isfinite(d[-1]): break
                k *= 3
            near = [ra[j] for *_, j in sorted(c)[:25]]
            loc = float(np.median(near)) if near else city_med[g]
            if len(near) < 8: loc = len(near) / 8 * loc + (1 - len(near) / 8) * city_med[g]
            if g == "condo":
                u = [ra[j] for j in units[lot[i]] if j != i]
                if u: w = len(u) / (len(u) + 3); loc = w * float(np.median(u)) + (1 - w) * loc
            est += s["net"] / loc; tot += s["net"] / s["ra"]
        out[g] = est / tot
    return out
