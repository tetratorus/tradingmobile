#!/usr/bin/env bash
# One-command local launcher for all 8 K+ Invest domain microservices + API Gateway (no Docker required).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_DIR="${SCRIPT_DIR}/.venv"
LOG_DIR="${SCRIPT_DIR}/data/logs"

mkdir -p "${SCRIPT_DIR}/data" "${LOG_DIR}"

if [ -x "${VENV_DIR}/bin/python" ]; then
  PYTHON="${VENV_DIR}/bin/python"
else
  PYTHON="$(command -v python3.12 || command -v python3.11 || command -v python3)"
fi

if ! "${PYTHON}" -c "import fastapi, uvicorn, httpx" >/dev/null 2>&1; then
  echo "[kinvest] Installing backend dependencies into ${VENV_DIR}..."
  "${PYTHON}" -m venv "${VENV_DIR}"
  PYTHON="${VENV_DIR}/bin/python"
  "${PYTHON}" -m pip install -q -r "${SCRIPT_DIR}/requirements.txt"
fi

export PYTHONPATH="${REPO_ROOT}"
export KINVEST_DB_PATH="${KINVEST_DB_PATH:-${SCRIPT_DIR}/data/kinvest.db}"
export KINVEST_REQUIRE_AUTH="${KINVEST_REQUIRE_AUTH:-false}"

HOST="${KINVEST_HOST:-127.0.0.1}"
GATEWAY_PORT="${GATEWAY_PORT:-8080}"

# Initialize SQLite schema and seed data once before spawning workers.
"${PYTHON}" -c "from backend.shared.db import init_db; init_db()"

PIDS=()

cleanup() {
  echo ""
  echo "[kinvest] Stopping all services..."
  for pid in "${PIDS[@]:-}"; do
    if kill -0 "${pid}" >/dev/null 2>&1; then
      kill "${pid}" >/dev/null 2>&1 || true
    fi
  done
  wait >/dev/null 2>&1 || true
  echo "[kinvest] All services stopped."
}

trap cleanup INT TERM EXIT

start_service() {
  local name="$1"
  local app_dir="$2"
  local port="$3"
  local log_file="${LOG_DIR}/${name}.log"
  "${PYTHON}" -m uvicorn main:app \
    --app-dir "${app_dir}" \
    --host "${HOST}" \
    --port "${port}" \
    --log-level warning \
    >"${log_file}" 2>&1 &
  PIDS+=("$!")
  echo "[kinvest] Started ${name} on http://${HOST}:${port} (pid $!, log ${log_file})"
}

start_service "auth-kyc"         "${SCRIPT_DIR}/services/auth-kyc"         8001
start_service "cash-transfer"    "${SCRIPT_DIR}/services/cash-transfer"    8002
start_service "fx-fcd"           "${SCRIPT_DIR}/services/fx-fcd"           8003
start_service "equities-market"  "${SCRIPT_DIR}/services/equities-market"  8004
start_service "funds-dca"        "${SCRIPT_DIR}/services/funds-dca"        8005
start_service "gold"             "${SCRIPT_DIR}/services/gold"             8006
start_service "cards"            "${SCRIPT_DIR}/services/cards"            8007
start_service "portfolio-social" "${SCRIPT_DIR}/services/portfolio-social" 8008

export AUTH_KYC_URL="http://${HOST}:8001"
export CASH_TRANSFER_URL="http://${HOST}:8002"
export FX_FCD_URL="http://${HOST}:8003"
export EQUITIES_MARKET_URL="http://${HOST}:8004"
export FUNDS_DCA_URL="http://${HOST}:8005"
export GOLD_URL="http://${HOST}:8006"
export CARDS_URL="http://${HOST}:8007"
export PORTFOLIO_SOCIAL_URL="http://${HOST}:8008"

start_service "gateway" "${SCRIPT_DIR}/gateway" "${GATEWAY_PORT}"

echo "[kinvest] Waiting for gateway health at http://${HOST}:${GATEWAY_PORT}/health ..."
for _ in $(seq 1 30); do
  if "${PYTHON}" -c "import json, urllib.request; d = json.loads(urllib.request.urlopen('http://${HOST}:${GATEWAY_PORT}/health', timeout=2).read()); assert d.get('status') == 'ok'" >/dev/null 2>&1; then
    echo "[kinvest] All 8 services + API Gateway are healthy on http://${HOST}:${GATEWAY_PORT}"
    echo "[kinvest] Press Ctrl+C to stop."
    break
  fi
  sleep 0.5
done

wait
