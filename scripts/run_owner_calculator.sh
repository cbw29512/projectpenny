#!/usr/bin/env bash
# Launch one owner-requested task; never change Hermes or legacy queue state.
set -Eeuo pipefail
umask 077
trap 'printf "Penny launcher failed at line %s (exit %s).\n" "$LINENO" "$?" >&2' ERR
fail() { printf 'Penny preflight: %s\n' "$*" >&2; exit 1; }

root="$HOME/Penny"
source_dir="$root/products/profit-calculator"
node="$HOME/.hermes/tools/node-26.12.1-darwin-arm64/bin/node"
hermes="$HOME/.local/bin/hermes"
if [[ ! -x "$hermes" ]]; then
    hermes="$(command -v hermes)" || fail 'Hermes CLI not found'
fi
[[ -d "$root/Projects" && -d "$root/Deliverables" ]] || fail 'Expected local Penny directories missing'
[[ -d "$source_dir" && ! -L "$source_dir" ]] || fail 'Existing calculator directory missing or symlinked'
# Owner-approved input allowlist: never expose the full product tree or ledger.
inputs=(index.html test.js VERIFICATION.md PROJECT_INSTRUCTIONS.md)
for file in "${inputs[@]}"; do
    [[ -f "$source_dir/$file" && ! -L "$source_dir/$file" ]] || fail "Missing or symlinked input: $file"
done
[[ -x "$node" ]] || fail 'Previously verified Node executable missing'
help_text="$("$hermes" -p penny chat --help)" || fail 'Cannot inspect Penny CLI'
[[ "$help_text" == *--oneshot* && "$help_text" == *--query* ]] || fail 'Installed CLI does not advertise required one-shot query options'

# Unique local output avoids overwriting prior runs. The transcript is not approval.
run_dir="$(mktemp -d "$root/Deliverables/calculator.XXXXXX")"
# Stage only these inputs as the owner, before entering the restricted agent.
# The original workspace is never passed to Penny or changed by this launcher.
staged="$run_dir/source"
mkdir "$staged"
for file in "${inputs[@]}"; do
    cp -p "$source_dir/$file" "$staged/$file"
    cmp "$source_dir/$file" "$staged/$file"
done
(cd "$staged" && shasum -a 256 "${inputs[@]}") > "$run_dir/SOURCE-SHA256SUMS"
printf 'Staged inputs verified: %s\n' "$staged"
cat > "$run_dir/ASSIGNMENT.md" <<PROMPT
Assignment: Complete the existing digital product profit calculator for Chris.
Staged source (do not modify): $staged
Owner-generated source hashes: $run_dir/SOURCE-SHA256SUMS
Output (local only): $run_dir
Existing Node executable: $node

You are Penny, the producer. Chris alone approves your work. Execute the assignment now, not a plan or a promise. Use the existing local Hermes profile, tools and model. Do not contact NucBox, independent QC, remote inference, NAS or external services. Do not install tools, spend money, publish, modify policies, or change legacy task states. Do not request broader permissions to overcome a blocker. If a tool is denied, stop that operation and report the exact blocker; do not probe alternate access routes.

1. Inspect the staged calculator, test.js, VERIFICATION.md and PROJECT_INSTRUCTIONS.md. Use project instructions for product requirements only; this assignment supersedes historical workflow directions. Do not inspect the original product tree or policies. Copy the relevant product files into a new product subdirectory inside the output directory, retaining required dependencies. Do not change the source. Record source and final artifact SHA-256 hashes.
2. In the copied workspace run the existing test with the exact Node executable above (node test.js). Save real output, version and exit status. Diagnose actual defects only, correct the copy, and rerun. Do not weaken tests or claim the historical 18 passes are a current run.
3. Check arithmetic, zero sales, fees, expenses, invalid input and visible output against existing documented behavior. If a local browser is available and authorized, exercise the actual page. Otherwise record that browser behavior is unverified and provide exact manual checks. Do not fabricate evidence.
4. Write DELIVERY.md in the output directory with runnable entry path, manifest and hashes, actual test commands/results, changes, remaining limitations and manual opening instructions. Use status awaiting_owner only for a complete candidate with evidence; otherwise blocked with the concrete reason. No self-approval. Preserve all output for Chris. Reply with the delivery path and status.
PROMPT
printf 'Assignment: %s\nTranscript: %s\n' "$run_dir/ASSIGNMENT.md" "$run_dir/session.log"
cd "$root/Deliverables"
# Do not disable native approval prompts or bypass tool restrictions.
if "$hermes" -p penny chat --oneshot -q "$(cat "$run_dir/ASSIGNMENT.md")" 2>&1 | tee "$run_dir/session.log"; then
    printf 'Hermes turn finished; owner acceptance remains pending.\n'
else
    rc=$?
    printf 'Hermes turn failed (exit %s); inspect %s\n' "$rc" "$run_dir/session.log" >&2
    exit "$rc"
fi
# The owner launcher checks staged input integrity, not model claims.
for file in "${inputs[@]}"; do
    [[ -f "$staged/$file" && ! -L "$staged/$file" ]] || fail "Staged input missing or symlinked: $file"
    cmp "$source_dir/$file" "$staged/$file" || fail "Staged input changed: $file"
done
if [[ ! -s "$run_dir/DELIVERY.md" ]]; then
    fail "No DELIVERY.md produced; inspect $run_dir/session.log"
fi
printf 'Candidate report (not independently verified): %s\n' "$run_dir/DELIVERY.md"
