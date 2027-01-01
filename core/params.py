"""Shared constants for the MAYNARD models. Usage:

    import sys, os; sys.path.insert(0, os.path.join(<model root>, "core"))
    from params import P
    P["tax_rate_2026"]            # 0.02657

Values and their sources live in params.json next to this file. OUT is the folder of shared data files (out/).
"""
import json, os
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
DATA = os.path.join(HERE, "data")
_raw = json.load(open(os.path.join(HERE, "params.json")))
P = {k: v["value"] for k, v in _raw.items() if not k.startswith("_")}
SOURCE = {k: v["source"] for k, v in _raw.items() if not k.startswith("_")}
def out(name): return os.path.join(OUT, name)
def data(name): return os.path.join(DATA, name)
