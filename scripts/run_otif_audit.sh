#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="${REPO_ROOT}/src"

POLICY="${1:-${REPO_ROOT}/config/default_policy.yaml}"

echo "[otif-attribution-ledger] Auditing 50,000 POs for causal OTIF attribution..."
python3 -m otif_attribution_ledger.cli audit --policy "${POLICY}"
