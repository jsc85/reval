"""Builds reval_x.py: the current reval.py with test switches (settings, time adjustment) that writes to VAL_OUT.
Every replacement must match exactly once, and at the defaults the output is identical to the published run (run_tests.sh checks)."""
import os, re
H = os.path.dirname(os.path.abspath(__file__)); s = open(H + "/../reval/reval.py").read(); old = open(H + "/time_hook.txt").read()
def one(a, b, n=1):
    global s
    assert s.count(a) == n, (s.count(a), a[:80]); s = s.replace(a, b)
one('W = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "")', 'W = os.environ["MAYNARD_REVAL"] + "/"\nOUT = os.environ.get("VAL_OUT", "/tmp/val_out") + "/"; os.makedirs(OUT, exist_ok=True)\nimport sys as _sys; _sys.path.insert(0, W + "reval")')
s, n = re.subn(r'open\(W \+ "reval/([^"]+)", "w"', r'open(OUT + "\1", "w"', s); assert n >= 5, n
one('for s in sales:\n    if s["g"] in ("res", "condo", "apt", "apt:l"):\n        z = zip_of', old + 'for s in sales:\n    if s["g"] in ("res", "condo", "apt", "apt:l"):\n        z = zip_of')
one('            s["ra"] = s["r"] * ser[mk] / ser[ANCHOR]; s["zip"] = z; n_zhvi += 1\n', '            s["ra"] = s["r"] * ser[mk] / ser[ANCHOR]; s["zip"] = z; n_zhvi += 1\n            if _ALT: s["ra"] = s["r"] * _alt_index(s, mk)\n        if os.environ.get("VAL_TIME") == "none": s["ra"] = s["r"]\n')
one('for s in sales:\n    if s["t"] < -12: s["ra"] *= math.exp(-_resid(s))', '_VT = os.environ.get("VAL_TIME", "current")\nfor s in sales:\n    if _VT in ("noresid", "none", "hedonic_raw", "smooth_raw"): break\n    if s["t"] < -12: s["ra"] *= math.exp(-(_resid(s) if _VT != "cityresid" else TIME_RESID.get((_FAM[s["g"]], _half(s["t"])), 0.0)))')
one('RADIUS = {"land": 2500,', '_KN = int(os.environ.get("VAL_K", 25)); _MIN = int(os.environ.get("VAL_MIN", 8)); _OW = float(os.environ.get("VAL_OWN", 0.5)); _CX = float(os.environ.get("VAL_CXK", 3))\nRADIUS = {"land": 2500,')
one('"com:m": 2500, "com:l": 1e9}\n', '"com:m": 2500, "com:l": 1e9}\nRADIUS = {g_: (v_ * float(os.environ.get("VAL_RAD", 1)) if v_ < 1e8 else v_) for g_, v_ in RADIUS.items()}\n')
one('p[1]))[:25]', 'p[1]))[:_KN]')
one('    if len(near) >= 8:', '    if len(near) >= _MIN:'); one('        w = len(near) / 8\n', '        w = len(near) / _MIN\n')
one('else 0.5 * own[k] + 0.5 * loc if k in own', 'else _OW * own[k] + (1 - _OW) * loc if k in own'); one('w_ = len(u_) / (len(u_) + 3)', 'w_ = len(u_) / (len(u_) + _CX)')
one('l["r"] = 0.5 * l["own_ra"] + 0.5 * loc_t', 'l["r"] = _OW * l["own_ra"] + (1 - _OW) * loc_t')
# size-adjusted comparables (VAL_SIZE="apt" or "com:m"): each comparable's ratio moved to the subject's size, ratio x
# (size_subject / size_comp) ^ b; size = homes for apartment buildings, lot area x stories for commercial (slopes: size_test2.py)
one('own = {}\n_own_t = {}', """SZB = {g_: b_ for g_, b_ in (("apt", -0.1312), ("com:m", -0.2764)) if g_ in os.environ.get("VAL_SIZE", "").split(",")}
def _size(ks, grp):
    ks = [k_ for k_ in ks if k_ in model or k_ in d]
    if grp == "apt":
        h_ = sum(_hm(d.get(k_) or {}) for k_ in ks); return h_ if h_ > 0 else None
    fa = sum((model.get(k_) or {}).get("area_sqft") or 0 for k_ in ks) * max(max([((model.get(k_) or {}).get("stories") or 0) for k_ in ks] or [0]), 1)
    return fa if fa > 0 else None
SZMED = {}
for g_ in SZB:
    for s_ in by_g[g_]: s_["sz"] = _size(s_["k"] or [s_["lk"][0]], g_)
    SZMED[g_] = float(np.median([s_["sz"] for s_ in by_g[g_] if s_.get("sz")]))
own = {}
_own_t = {}""")
one('    near = [v[i]["ra"] for dd_, i in _c if dd_ <= RADIUS[gk]]\n', """    near = [v[i]["ra"] for dd_, i in _c if dd_ <= RADIUS[gk]]; _cm = city_med[gk]
    if gk in SZB:
        _z = _size([k], gk)
        if _z:
            near = [v[i]["ra"] * ((_z / v[i]["sz"]) ** SZB[gk] if v[i].get("sz") else 1) for dd_, i in _c if dd_ <= RADIUS[gk]]; _cm *= (_z / SZMED[gk]) ** SZB[gk]
""")
one('(1 - w) * city_med[gk]', '(1 - w) * _cm')
open(H + "/reval_x.py", "w").write(s); print("test copy built")
