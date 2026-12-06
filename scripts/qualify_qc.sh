#!/usr/bin/env bash
# Offline qualification only: never calls Ollama, SSH or a production service.
set -Eeuo pipefail
trap 'echo "ERROR: Qualification failed at line $LINENO" >&2' ERR

cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.."
echo "=== QC integrated qualification ==="
python3 --version
node --version

echo "=== Dashboard deployment script syntax ==="
bash -n scripts/deploy_mac_agent_monitor.sh
bash -n scripts/deploy_nucbox_agent_monitor.sh
bash -n scripts/qualify_native_glassbox.sh
bash -n scripts/deploy_kiosk_layout.sh

echo "=== Python compilation ==="
python3 -m compileall -q penny/qc penny/runtime

echo "=== Python QC regressions ==="
python3 -m unittest discover -s tests -p 'test_qc_*.py' -v

echo "=== Existing production Python regressions ==="
python3 -m unittest discover -s tests -p 'test_production_*.py' -v
python3 -m unittest discover -s tests -p 'test_command_center_patch.py' -v

echo "=== Company handoff regressions ==="
python3 -m unittest discover -s tests -p 'test_proposal_handoff.py' -v
python3 -m unittest discover -s tests -p 'test_company_workflow.py' -v
python3 -m unittest discover -s tests -p 'test_decision_learning.py' -v

python3 -m unittest discover -s tests -p 'test_external_intelligence.py' -v

echo "=== Existing dashboard regressions ==="
node --test tests/production-state.test.mjs tests/production-ai-status.test.mjs \
    tests/production-board.test.mjs tests/command-center-state.test.mjs tests/command-center-agents.test.mjs tests/command-center-overview.test.mjs tests/command-center-company.test.mjs

echo "=== Integrated offline qualification passed ==="
