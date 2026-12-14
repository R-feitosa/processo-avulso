#!/bin/bash
# Roda o robo Processo Avulso -> Vios. Chamado pelo launchd (com --commit) ou à mão.
#   bash scripts/rodar.sh            # DRY-RUN
#   bash scripts/rodar.sh --commit   # grava
# Log de cada rodada em output/logs/.
set -u
cd "$(dirname "$0")/.." || exit 1
export PYTHONIOENCODING=utf-8
mkdir -p output/logs
LOG="output/logs/rodada_$(date +%Y-%m-%d_%H%M).log"
PY=".venv/bin/python"
[ -x "$PY" ] || PY="python3"
"$PY" -m processo_avulso "$@" >"$LOG" 2>&1
CODIGO=$?
cat "$LOG"
exit $CODIGO
