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
bash -n scripts/render_private_video.sh
bash -n scripts/run_truth_day_private.sh
bash -n scripts/provision_company_qc_link.sh
bash -n scripts/provision_research_link.sh
sh -n deployment/research/run-research
bash -n scripts/stage_nucbox_qc_proxy.sh
bash -n scripts/qc_directory_access.sh
bash -n scripts/qualify_nucbox_qc_service.sh
bash -n scripts/provision_nucbox_qc_activation.sh
bash -n scripts/commission_nucbox_qc.sh
bash -n scripts/inspect_nucbox_research_runtime.sh
python3 -m py_compile scripts/read_hermes_agent_usage.py scripts/export_qc_qualification.py scripts/qc_private_acceptance_cases.py scripts/run_qc_private_acceptance.py scripts/qc_held_delta.py scripts/reconcile_nucbox_qc_held.py scripts/diagnose_qc_cases.py scripts/qualify_held_qc_http.py scripts/migrate_macbook_reviewer_policy.py scripts/qualify_production_qc_http.py
bash -n scripts/deploy_nucbox_agent_monitor.sh
bash -n scripts/qualify_native_glassbox.sh
bash -n scripts/qualify_native_bound_runtime.sh
bash -n scripts/install_browser_held.sh
bash -n scripts/upgrade_browser_protocol.sh
bash -n scripts/install_accepted_delivery_timer.sh
bash -n scripts/commission_slim_delivery_mac.sh
python3 -m py_compile scripts/verify_delivery_commissioning.py
python3 -m py_compile scripts/stage_calculator_policy.py scripts/export_accepted_product.py scripts/deliver_accepted_product.py scripts/sync_accepted_products.py scripts/reconcile_calculator_workspace.py scripts/verify_calculator_boundary.py scripts/verify_browser_host_inventory.py scripts/replay_browser_v2_controls.py scripts/verify_calculator_package.py
python3 -m py_compile scripts/native_company_probe.py scripts/native_remote_company_probe.py
bash -n scripts/apply_isolated_native_patches.sh
bash -n scripts/stage_native_compact_show.sh
bash -n scripts/deploy_kiosk_layout.sh
bash -n scripts/deploy_active_command_center.sh
bash -n scripts/deploy_mac_observer_usage.sh
python3 -m py_compile scripts/mac_observer_identity.py scripts/read_product_review_metrics.py
python3 -m py_compile scripts/active_company_metrics.py scripts/stage_active_command_center.py scripts/active_screen_install.py
node --check scripts/active_company_metrics.js
node --check scripts/active_company_review.js
python3 -m py_compile scripts/active_review_observer.py scripts/active_review_screen.py scripts/verify_active_review_feed.py
bash -n scripts/deploy_active_review_metrics.sh

echo "=== Python compilation ==="
python3 -m compileall -q penny/qc penny/runtime

echo "=== Python integrated regressions ==="
# One interpreter and loader, with explicit required suite coverage.
# unittest discovery otherwise succeeds when a pattern matches zero tests.
python3 - <<'PY'
import logging
import sys
import unittest

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
patterns = (
    "test_qc_*.py",
    "test_production_*.py",
    "test_command_center_patch.py",
    "test_proposal_handoff.py",
    "test_company_workflow.py",
    "test_decision_learning.py",
    "test_decision_archive.py",
    "test_native_decision.py",
    "test_native_proposal.py",
    "test_bound_company.py",
    "test_bound_proposal_inputs.py",
    "test_bound_proposal_worker.py",
    "test_bound_proposal_gateway.py",
    "test_proposal_source_review.py",
    "test_proposal_capture.py",
    "test_bound_learning.py",
    "test_company_link.py",
    "test_company_qc_tunnel.py",
    "test_company_qc_local.py",
    "test_proposal_qc_receipt.py",
    "test_external_intelligence.py",
    "test_animated_story_contract.py",
    "test_audition_neural_voice.py",
    "test_audition_original_voice.py",
    "test_character_reference_graph.py",
    "test_cinematic_motion_graph.py",
    "test_cinematic_opening_assembly.py",
    "test_cinematic_shot_graph.py",
    "test_inspect_animated_video.py",
    "test_inspect_private_video.py",
    "test_prepared_video_contract.py",
    "test_reuse_mpt_subtitles.py",
    "test_remux_timed_subtitles.py",
    "test_speech_aligned_opening.py",
    "test_local_visual_observer.py",
    "test_visual_review_budget.py",
    "test_inspect_opening_artwork.py",
    "test_repair_opening_artwork.py",
    "test_mlx_resident_monitor.py",
    "test_mlx_reference_review.py",
    "test_mlx_opening_batch.py",
    "test_mlx_retained_opening.py",
    "test_install_reference_models.py",
    "test_qualify_storyteller.py",
    "test_episode_narration.py",
    "test_episode_voice_recovery.py",
    "test_voice_idle_resources.py",
    "test_voice_exclusive_phase.py",
    "test_episode_captions.py",
    "test_episode_assembly.py",
    "test_continuation_artwork.py",
    "test_episode_direction.py",
    "test_prepare_episode_scene.py",
    "test_episode_assignment.py",
    "test_private_episode_review.py",
    "test_reconcile_opening_artwork.py",
    "test_video_project_direction.py",
    "test_video_review_brief.py",
    "test_visual_review_contract.py",
    "test_visual_story_compile.py",
    "test_print_story.py",
    "test_print_pdf_evidence.py",
    "test_print_enhancement.py",
    "test_print_candidate_integrity.py",
)

try:
    combined = unittest.TestSuite()
    for pattern in patterns:
        # Keep each discovery loader isolated; accumulate tests before running.
        suite = unittest.TestLoader().discover("tests", pattern=pattern)
        count = suite.countTestCases()
        if count == 0:
            raise RuntimeError(f"Required suite is empty: {pattern}")
        logging.info("Discovered %d tests for %s", count, pattern)
        combined.addTests(suite)
    result = unittest.TextTestRunner(verbosity=2).run(combined)
    if not result.wasSuccessful() or result.testsRun == 0:
        sys.exit(1)
except Exception:
    logging.exception("Integrated regression qualification failed")
    sys.exit(1)
PY

echo "=== Existing dashboard regressions ==="
node --test tests/production-state.test.mjs tests/production-ai-status.test.mjs \
    tests/production-board.test.mjs tests/command-center-state.test.mjs tests/command-center-agents.test.mjs tests/command-center-overview.test.mjs tests/command-center-company.test.mjs

echo "=== Browser interaction regressions ==="
node --check scripts/browser_qc_pipe.mjs
node --check scripts/browser_qc_run.mjs
node --test tests/browser-qc-dom.test.mjs tests/browser-qc-layout.test.mjs
python3 -m py_compile scripts/run_profit_browser_trial.py

echo "=== Integrated offline qualification passed ==="
