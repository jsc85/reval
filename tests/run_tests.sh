#!/usr/bin/env bash
# Reruns every accuracy and robustness test on the current model (about 25 minutes). Results go to $VAL_RES (default /tmp/val).
set -uo pipefail
cd "$(dirname "$0")"; export MAYNARD_REVAL="$(cd .. && pwd)"; export VAL_RES="${VAL_RES:-/tmp/val}"; mkdir -p "$VAL_RES/runs"
python3 make_test_copy.py || exit 1
VAL_OUT=$VAL_RES/base python3 reval_x.py > $VAL_RES/base.log 2>&1
for f in reval_data.json reval_lots.csv reval_sales.csv; do cmp $VAL_RES/base/$f ../reval/$f || { echo "test copy differs from the model: $f"; exit 1; }; done
run() { n=$1; shift; env "$@" VAL_OUT=$VAL_RES/runs/$n python3 reval_x.py > $VAL_RES/run_$n.log 2>&1 && echo "done $n" || echo "FAIL $n"; }
run K10 VAL_K=10 & run K60 VAL_K=60 & wait
run rad05 VAL_RAD=0.5 & run rad2 VAL_RAD=2 & wait
run own25 VAL_OWN=0.25 & run own75 VAL_OWN=0.75 & wait
run condo_c1 VAL_CXK=1 & run no_tiers MAYNARD_NO_TIERS=1 & wait
run t_none VAL_TIME=none & run t_noresid VAL_TIME=noresid & wait
run t_cityresid VAL_TIME=cityresid & run t_hedonic VAL_TIME=hedonic & wait
run t_hedonic_raw VAL_TIME=hedonic_raw & run t_smooth VAL_TIME=smooth & wait
run t_smooth_raw VAL_TIME=smooth_raw & run coml60 MAYNARD_COML_RATIO=0.60 & wait
run coml90 MAYNARD_COML_RATIO=0.90 & run min15 VAL_MIN=15 & wait
run size_apt VAL_SIZE=apt & run size_comm VAL_SIZE=com:m & wait
run min4 VAL_MIN=4 & python3 thin.py > $VAL_RES/thin.log 2>&1 & wait
python3 compare_runs.py > $VAL_RES/compare.log 2>&1
python3 holdout.py > $VAL_RES/holdout.log 2>&1
python3 size_test.py > $VAL_RES/size.log 2>&1
python3 gp.py > $VAL_RES/gp.log 2>&1
GP_HOUSE_ARD=0 python3 gp_areas.py > $VAL_RES/gp_areas_loc.log 2>&1
python3 size_test2.py > $VAL_RES/size2.log 2>&1; python3 size_test3.py > $VAL_RES/size3.log 2>&1
for y in 1y 5y; do PUMS_SET=$y INCOME_OUT=income_out_$y.json python3 income_test.py > $VAL_RES/inc_$y.log 2>&1; PUMS_SET=$y INCOME_OUT=income_out_$y.json python3 income_effect.py > $VAL_RES/inceff_$y.log 2>&1; done
python3 land_approvals.py > $VAL_RES/land.log; python3 tiers.py > $VAL_RES/tiers.log
echo ALLTESTS
