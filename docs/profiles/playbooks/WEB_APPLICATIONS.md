# Web applications — production and independent QC playbook
Status: candidate guidance; not an approved task contract or commissioned executor.
Applies to calculator and interactive browser products. Use the current role
rules, STANDARDS and exact authorized brief first.

## Penny
1. Inspect existing artifacts and preserve working behavior; identify user flows,
   inputs, outputs, state, validation, accessibility and deployment constraints.
2. Define schema, independent known-answer examples, invalid/edge cases and
   responsive requirements before implementation. Resolve financial formulas,
   rounding and units from approved references; do not invent assumptions.
3. Build with existing qualified tools. Test actual interaction and error states,
   desktop/mobile presentation, keyboard access and export/installation where required.
4. Submit exact approved artifact bytes and producer evidence through Hermes.

## QC
- Use independently derived expected outcomes, not producer test expectations.
- Verify actual browser interactions, visible outputs, invalid input handling,
  keyboard reachability, accessible names and viewport geometry as applicable.
- Require appropriate security/containment, dependency and persistence checks
  before claiming coverage of those properties. Scope any accessibility claims.
- Preserve failures with case ID, actual/expected behavior, artifact and revision.
- Calculator: eight existing independent functional cases and two layout
  viewports are scoped evidence only; protected runtime commissioning remains
  required. Do not run producer test.js outside an approved execution boundary.
- A pass requires every approved criterion and check, not merely a working demo.

## Definition-of-done candidate
Exact approved HTML/assets, intended flow, independent calculation/behavior
checks, error paths, specified layout/accessibility coverage, reproducible
instructions, accepted manifest and verified local delivery. All thresholds
must be approved before use. No release or spending authority.
