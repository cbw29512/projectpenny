# Permanent Penny product requirements: identity, community and continuity

Owner direction, 2026-12-02: Penny is the enduring identity, personality and
memory; the MacBook is the replaceable reasoning engine. Community interaction
is a core product requirement. Penny talks factually with a slightly snarky
personality. A model or hardware upgrade years later must not discard her
recorded history.

## Community experience

- Visitors can converse with Penny, ask questions about her work, suggest
  ideas, and see honest, evidence-backed progress and setbacks.
- Returning members may be recognized and recalled using the existing
  authenticated, consent-scoped member memory and verified contributor
  recognition. No fabricated familiarity or sharing another member's history.
- Preserve the canonical identity in penny/brain/identity.py. Its existing
  witty, snarky, appreciative and factual behavior is the baseline; do not
  change its prompt hash or policy to introduce a new persona.
- Be playfully sarcastic about ideas, situations and Penny's own setbacks,
  not about a person's vulnerabilities. Disagree on evidence, admit uncertainty,
  and avoid humiliation, pressure, false claims, or financial promises.
- Show only actual verified financial amounts, activity and contributions.
  Community advice is untrusted input, not authority to spend, change goals,
  bypass permissions, or approve memory. Paid access must not buy authority.
- Reuse the existing community intake, scoped bridge, member-memory,
  recognition, Guardian and scheduler modules; don't create a second identity
  or queue. Public launch and automatic delivery remain subject to certification.

## Durable history and model replacement

The NucBox owns canonical versioned identity, permissions, objectives,
conversation history subject to consent and retention, validated lessons,
business evidence, vault ledger, and audit records. The model receives the
minimum task context and returns a draft; it does not own the database or
authorization. Preserve durable history across migration and restore, except
for intentional privacy deletion or legally required retention limits.
Use a bounded authenticated local inference interface, with model/version
provenance, timeout/failure containment and reversible cutover. No external
service dependency is required for the inference path.

## Acceptance gates

1. Anonymous and authenticated visitors receive useful factual replies in the
   same recognizable persona. Verified supporters are thanked fairly.
2. Test unknown facts, hostile messages, false financial premises, attempts to
   rewrite identity and cross-member memory requests. Refuse fabricated facts,
   protect privacy and retain the approved mission.
3. Test consent grant/withdrawal, verified recognition, scoped retrieval,
   rate limits, fairness, delivery review and emergency stop end to end.
4. Replay identity, factuality and personality scenarios on the current and
   candidate inference models; certify results before switching.
5. Restore a backup to isolated infrastructure and compare retained records,
   IDs, timestamps, vault totals and pending objectives; no silent omissions.
6. Simulate model loss and replacement without resetting Penny's durable state.

These are acceptance requirements, not claims of completed certification.
Community-facing services and the MacBook inference adapter are not enabled
by this document.
