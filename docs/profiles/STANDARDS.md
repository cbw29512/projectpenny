# Product quality and production-readiness standards

Version: 1.3-candidate. Shared normative reference for new or revised approved
contracts. These standards do not silently add criteria to existing tasks.
The constitution, protected contract, runtime evidence gate and authorization
controls remain authoritative.

## 1. Definition of done

For every assignment establish audience, actual intended use, scope,
deliverable and file formats, acceptance criteria, artifact allowlist,
dependencies, data/state where relevant, resource limits, rights and release
requirements. Assign every criterion to a qualified independent check or
appropriate semantic/specialist inspection. Use the existing versioned
contract; reuse approved criteria and procedures where applicable. An
unimplemented required capability is a dependency, not a pass.

For new text-product contracts, use the protected project-aware v2 policy.
The brief must identify the product, domain, intended audience, actual use and
applicable standard/edition. Scope it to the exact task and contract version.
Define granular checks with specific expected behavior, approved evidence
sources, measurement or inspection method and acceptance boundaries before
production. Context describes the assignment; it is not proof of compliance.
Reuse existing check IDs for equivalent mechanics. Include independently
verified references and qualified domain checks where required. If essential
review capability is missing, report the dependency rather than reducing
the standard.

## 2. Required release candidate contents

- Complete usable deliverables in the intended format. No missing components,
  broken references, undisclosed placeholders, sample data posing as live data,
  or unimplemented features represented as complete.
- Necessary source/project files, assets, dependencies, versions and
  reproducible build/render/export instructions as appropriate to the assignment.
- End-user instructions, prerequisites, known limitations and any relevant
  installation, recovery, accessibility or support information.
- Documented rights, attribution, provenance and permissions for incorporated
  material. Never invent licensing conclusions; unresolved necessary rights
  block external release.
- Exact task/run, contract ID/version, immutable revision, artifact manifest,
  hashes, executed check outcomes and independent QC evidence. No credentials,
  private data, raw private evidence or unnecessary internal logs in the
  customer-facing package.

## 3. Domain-appropriate verification

| Deliverable | Coverage to include in the approved contract |
|---|---|
| Software | Intended user flow, real integrated execution, validation, security, error/restart handling, data integrity, dependencies and deployment/rollback; actual target tests where applicable |
| D&D adventure | Specified rules edition, lawful source use, mechanical consistency, stat blocks and encounter math, complete maps/handouts/references as required, playable structure and editing |
| Stories, scripts, comics | Complete narrative/required pages, audience fit, continuity, originality, readability, usable layout and export |
| Cartoons and animation | Actual final rendered media decode, required dimensions/duration, visual and character consistency, timing, audio/sync when required, audience suitability, rights |
| Printables and coloring books | Actual rendered pages, counts, dimensions, safe margins, legibility, print usability, complete assets and any answer keys |
| Research or factual products | Traceable primary sources, dates/versions, independent verification of material claims, uncertainty, reproducible method and limitations |

These examples guide contract definition, not automatic check implementations.
A text inspection cannot establish actual media quality, execution, license
clearance or the truth of external factual claims. Do not certify unsupported
properties from a synopsis or producer assertion. For software use explicit
schema/state, validation, meaningful error handling/logging, bounded resources
and modular Python; split modules above 150 lines. Preserve existing services.

## Initial project quality guidance

Use these as candidate coverage when preparing or revising an authorized
contract, not as new requirements imposed on already approved revisions.

| Initial product | Accuracy and customer-facing quality |
| --- | --- |
| D&D SRD monster coloring books | Verify applicable edition and permitted source/license, creature details when factual, original or permitted artwork, clean line art, no clipping or stray marks, actual page count, printable layout and print proof. |
| WEB Bible puzzles | Pin the approved edition and exact source verses; independently compare text, references and answer keys; verify each puzzle is solvable, readable and correctly linked to its solution; render and inspect pages. Retain the separate P01 source/edition gate. |
| Modern Aesop / original children's animation | Use approved source rights and original expression, coherent age-appropriate lesson, consistent approved character designs, intelligible dialogue, pacing, finished visuals, audio balance and sync, actual playable final export. Verify current platform requirements only where applicable. |
| Dungeon Court / comics / D&D adventures | Verify applicable rules edition and rights, consistent characters and narrative, complete panels/pages or playable adventure materials, legible dialogue and layout, accurate mechanics where presented as factual. |

For each approved assignment specify measurable checks before building,
including representative edge cases and actual rendered or executable
customer deliverables. Verify objective properties deterministically where
possible. Independent specialist review covers creative and visual properties
that cannot be established by a text inspector. Do not claim print, video,
rules, licensing or factual verification without the actual evidence.
Reuse prior verified procedures, but recheck the new artifact; every changed
revision needs fresh acceptance. Perfection is the quality objective, not
an assertion of guaranteed error-free performance.

## 4. Readiness states

| State | Evidence required |
|---|---|
| implemented | Deliverable/components exist |
| integrated | Actual components connected for the intended workflow |
| tested | Approved producer checks executed and recorded |
| QC-accepted | Final independent gate accepts exact contract and revision |
| production-ready | Complete approved release contract covers intended use, required checks pass, exact accepted package verified locally, no unresolved release-critical gap |
| released | Authorized external action confirmed for exact package |
| revenue-verified | Actual authoritative financial receipts |

A passing narrow contract or individual CI run is not production readiness.
If a release-critical requirement was omitted, obtain a revised authorized
contract and review it before the production-ready claim. No retroactive
criteria invention or silently lowered requirements. Every modified artifact
requires fresh submission/review. Keep accepted bytes immutable; verify
promotion into Good through the existing native finalizer. Production-ready
does not authorize release, spending or customer contact.

## 5. Continuous improvement

Retain the method, relevant versioned tools, inputs, evidence, failures and
successful repairs. Apply qualified methods to subsequent unfamiliar work;
measure actual quality, effort, repeatability and owner interventions.
Follow [LEARNING](LEARNING.md), [AUTHORITY](AUTHORITY.md) and
[GENERAL_PRODUCTION](GENERAL_PRODUCTION.md). Never claim universal mastery
or perfect error-free performance without demonstrated evidence.
