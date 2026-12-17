#!/usr/bin/env bash
# run_all.sh - reproduce the experiments and figures.
#
#   ./run_all.sh smoke [reps] [new-output-dir]
#   ./run_all.sh mid   [reps] [new-output-dir]
#   ./run_all.sh full  [reps] [new-output-dir]
#
# E7 requires the instructor's supervised lab procedure. See experiments/E7_security.md
#
# This drives the single-host runner. For the real multi-host / emulated-network
# results, run the same commands inside the labnet containers (README section 5).
set -euo pipefail
PROFILE="${1:-smoke}"
REPS="${2:-5}"
cd "$(dirname "$0")"
OUT_ROOT="${3:-results/repro-${PROFILE}-$(date +%Y%m%d-%H%M%S)}"
if [[ -e "$OUT_ROOT" ]]; then
  echo "output path already exists; choose a new output directory: $OUT_ROOT" >&2
  exit 1
fi
if ! python3 -c 'import numpy, matplotlib' >/dev/null 2>&1; then
  echo "Graphing dependencies are missing. Run: python3 -m pip install -r requirements.txt" >&2
  exit 1
fi
mkdir -p "$OUT_ROOT"

echo "raising file-descriptor limit (load generator opens thousands of sockets)"
ulimit -n 65536 || ulimit -n 8192 || true

echo "== unit tests =="
python3 -m unittest discover -s tests -t . -q

EXPERIMENTS="E1 E2 E3 E4 E5 E6 E8"
case "$PROFILE" in
  smoke) REPS="${2:-2}"; EXPERIMENTS="E1 E2 E3 E5" ;;
  mid)   : ;;
  full)  : ;;
  *) echo "profile must be smoke|mid|full"; exit 1 ;;
esac

for E in $EXPERIMENTS; do
  echo "== $E (profile=$PROFILE reps=$REPS) =="
  python3 -m experiments.experiments "$E" --profile "$PROFILE" --reps "$REPS" --out "$OUT_ROOT/$E"
  python3 -m analysis.process --dir "$OUT_ROOT/$E"
done

echo "== analytical model (edit inputs to match your measurements) =="
python3 -m analysis.capacity_model --service-ms 6 --save-rate 66 --spike-rate 400 \
    --p-synloss 0.02 --rtt-ms 120 --conn-rate 200 | tee "$OUT_ROOT/capacity_model.txt"

echo
echo "Done. Results are under $OUT_ROOT/<E>/"
echo "For the emulated network and E7 security tests, see README section 5 and experiments/E7_security.md"
