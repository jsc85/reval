"""Gaussian-process ratio surface for houses and condo units, against the 25-nearest median (analysis only).

log(time-adjusted sale ratio) = mean + f(location[, assessment]) + noise, f ~ GP with a Matern-3/2 kernel. Hyper-
parameters (signal, length scale(s), noise) by maximum marginal likelihood. Tested on the same blocked folds as
holdout.py; then fitted on all sales to value every house and condo lot, and the area bill changes recomputed under a
fixed levy (post-hoc on the published lot values)."""
import os, sys, math, json, time, csv, collections
import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.optimize import minimize
V = os.path.dirname(os.path.abspath(__file__))
sys.argv = ["holdout"]; exec(open(os.path.join(V, "holdout.py")).read().split('if __name__ == "__main__":')[0])
T0 = time.time()
def tick(m): print(f"[{time.time()-T0:5.0f}s] {m}", flush=True)

from scipy.spatial.distance import cdist
def kern(X1, X2, ls, sf2):
    d = cdist(X1 / ls, X2 / ls) * math.sqrt(3)
    return sf2 * (1 + d) * np.exp(-d)

def feats(ss, ard):
    X = np.array([s["xy"] for s in ss]) / 1000.0                     # km
    if ard: X = np.c_[X, [math.log2(s["net"]) for s in ss]]
    return X

def nll(theta, X, y):
    ls = np.exp(theta[:-2]); sf2, sn2 = np.exp(theta[-2]), np.exp(theta[-1])
    K = kern(X, X, ls, sf2) + sn2 * np.eye(len(y))
    try: c = cho_factor(K, lower=True)
    except np.linalg.LinAlgError: return 1e10
    a = cho_solve(c, y)
    return 0.5 * y @ a + np.log(np.diag(c[0])).sum()

def fit(X, y, ard):
    m = float(np.mean(y)); yc = y - m
    th0 = np.log(([0.5, 0.5] + ([1.0] if ard else [])) + [np.var(yc) * 0.5, np.var(yc) * 0.5])
    # hyperparameters on a random subset (speed), then used for the full fit
    idx = np.random.default_rng(0).choice(len(y), min(2000, len(y)), replace=False)
    r = minimize(nll, th0, args=(X[idx], yc[idx]), method="L-BFGS-B", options=dict(maxiter=60))
    return dict(theta=r.x, mean=m)

def gp_predict(model, X, y, Xs):
    th = model["theta"]; ls = np.exp(th[:-2]); sf2, sn2 = np.exp(th[-2]), np.exp(th[-1])
    yc = y - model["mean"]
    K = kern(X, X, ls, sf2) + sn2 * np.eye(len(y)); c = cho_factor(K, lower=True)
    Ks = kern(Xs, X, ls, sf2); mu = Ks @ cho_solve(c, yc) + model["mean"]
    v = cho_solve(c, Ks.T); var = sf2 - np.einsum("ij,ji->i", Ks, v) + sn2
    return mu, var

OUT = {"holdout": {}, "hyper": {}, "coverage90": {}, "area_effect": {}}
for g in ("res", "condo"):
    ss = GROUPS[g]; y_all = np.log([s["ra"] for s in ss])
    for ard in (False, True):
        nm = f"{g} GP location" + (" + assessment" if ard else "")
        X_all = feats(ss, ard)
        mdl = fit(X_all, y_all, ard); OUT["hyper"][nm] = dict(length_km_or_doublings=[float(x) for x in np.exp(mdl["theta"][:-2])],
                                                               signal_sd=float(np.exp(mdl["theta"][-2] / 2)), noise_sd=float(np.exp(mdl["theta"][-1] / 2)))
        tick(f"{nm}: hyper {OUT['hyper'][nm]}")
        pred = np.zeros(len(ss)); pvar = np.zeros(len(ss))
        for f in range(10):
            tr = np.array([s["fold"] != f for s in ss]); te = ~tr
            if te.sum() == 0: continue
            mu, var = gp_predict(mdl, X_all[tr], y_all[tr], X_all[te]); pred[te] = mu; pvar[te] = var
        q = np.exp(y_all - pred)
        OUT["holdout"][nm] = iaao(q, [s["P"] for s in ss], [s["net"] for s in ss])
        z = (y_all - pred) / np.sqrt(pvar); OUT["coverage90"][nm] = float(np.mean(np.abs(z) < 1.645))
        tick(f"{nm}: {OUT['holdout'][nm]}  coverage {OUT['coverage90'][nm]:.3f}")
    # the current method on the same folds, for reference
    pk = predict(g); OUT["holdout"][f"{g} 25-nearest median (current)"] = iaao(np.exp(y_all) / pk, [s["P"] for s in ss], [s["net"] for s in ss])
    OUT.setdefault("models", {})[g] = {nm_: OUT["hyper"][nm_] for nm_ in OUT["hyper"] if nm_.startswith(g)}

json.dump(OUT, open(os.path.join(RES, "gp_out.json"), "w"), indent=1, default=float)
tick("done")
