#!/usr/bin/env bash
# Rebuild the MAYNARD revaluation model from the inputs in this folder.
# Requires Python 3.9+ with numpy, scipy and OpenCV:  pip install numpy scipy opencv-python-headless
# The parsed source files are included; see README.md ("Re-running from raw files") to rebuild them too.
set -euo pipefail
cd "$(dirname "$0")"
echo "1/4 neighborhoods for every lot";              python3 reval/hoods.py
echo "2/4 sales, ratios, market values, bill changes"; python3 reval/reval.py > reval/logs_reval.txt; tail -1 reval/logs_reval.txt
cp -f reval/reval_lots.csv core/out/reval_lots.csv
echo "   home price indexes (each area's own sales; smoothed)"; python3 reval/price_index.py > reval/logs_price_index.txt; python3 reval/price_index_rw.py >> reval/logs_price_index.txt
echo "3/4 neighborhood and ward outlines";           python3 reval/shapes.py
echo "4/4 map page";                                 sh reval/build.sh; echo "    reval/jc-revaluation-map.html"
echo; python3 jc_reval_model.py
