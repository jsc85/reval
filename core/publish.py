"""Copy a model's shared outputs into core/out, where every other model reads them. Usage:

    python3 core/publish.py buildout     # after the buildout model's lot steps (model.json, lots.geojson, pilot_lots.json)
    python3 core/publish.py reval        # after the revaluation model (neighborhoods, outlines, lot ratios)

Models never read each other's folders, only core/out. CATALOG lists each shared file and the model that makes it.
"""
import os, sys, shutil, json
C = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(C)
CATALOG = {
    "buildout": {"model.json": "buildout/model.json",           # lot attributes: zone, plan, units, stories, year built, 2026 bill, flags
                 "lots.geojson": "buildout/lots.geojson",       # parcel outlines with 2026 bills and wards (city parcel data)
                 "pilot_lots.json": "buildout/pilot_lots.json",  # lots matched to the city's PILOT list or urban-renewal owners
                 "lot_plan.json": "buildout/lot_plan.json"},     # redevelopment plan of every lot (incl. condos, towers, public land)
    "reval": {"lot_hood.json": "reval/reval/lot_hood.json",       # neighborhood of every lot
              "hood_rename.json": "reval/reval/hood_rename.json",
              "shapes.json": "reval/reval/shapes.json",           # neighborhood and ward outlines
              "reval_lots.csv": "reval/reval/reval_lots.csv",     # each rated lot's assessed / market ratio
              "reval_data.json": "reval/reval/reval_data.json"},  # area results and sales-group medians
}
if __name__ == "__main__":
    who = sys.argv[1]
    for name, src in CATALOG[who].items():
        p = os.path.join(ROOT, src)
        if not os.path.exists(p):                      # standalone package: the model's folder is the package root
            p = os.path.join(ROOT, src.split("/", 1)[1])
        if os.path.exists(p):
            shutil.copyfile(p, os.path.join(C, "out", name)); print("  published", name)
        else:
            print("  missing", src, "(kept the copy in core/out)")
