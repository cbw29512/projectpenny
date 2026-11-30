# Big Brother integration — engineering change log

Append dated entries with exact commit, verified CI result, deployment state,
decisions and next blocker. Do not rewrite failed trials as successes. This
is private engineering evidence, not a public activity feed or a revenue record.

## 2026-11-30 — foundations

- f282916865923dcab27442f27dc7ecb35f80f7db: structured sticker recovery and
  evidence-derived lesson reporting; CI 46490293577 passed.
- a7172be2842fa4733adb5631b6df9e0a8d287d66: deterministic mentor proposal and
  offline response quarantine; CI 46495413376 passed.
- 379cc6c4d19be464a7366fdf7fc7819a310f04cd: Amazon-only equipment inventory.
- c13437bda818fe8f3d2371343e24746dc021e7c4: Maker-attributed first sticker idea,
  fresh launch epoch without destroying engineering or accounting history.
- bffe0d2171612c63df4dd5f1f620eeda6752b409: master launch record linked to MVP;
  CI 46499461294 passed.
- f112087f29343e530c54fe02d5593a4a852b7694: launch audit and shared diagnostic
  vocabulary; CI 46501363316 passed.

## 2026-11-30 — durable assignments

- da5ddd9367d0b16331d85cf3c848e7d13e3a8f7a: immutable assignment/event tables,
  one-shot nonce reservation, receipt quarantine and uncertain-work closure.
  CI 46503839416 ran 729 backend tests; both mentor lifecycle tests passed,
  but the migration numbering test failed. Website job passed.
- c28c6c85bc6dd75c551686bd269bf2c507c2c7cc: rename unpublished migration 100
  to contiguous 097; add concurrent reservation and unsent expiration tests.
  [CI 46507494173](https://github.com/cbw29512/projectpenny/actions/runs/46507494173)
  passed. Separate scoped sticker branch 097–099 still needs renumbering.
- Provisional limits: one active remote assignment, three admissions per
  rolling day, 60–3600 seconds capped at experiment deadline. Local Maker
  confirmation only; no unattended remote dispatcher.

## 2026-11-30 — authenticated communication candidate

- c11fd2f9281b4df73611a3ee9ad78f814c2bbadd: versioned HMAC-SHA256 wire envelopes
  with dedicated 32-byte key, direction separation, exact request digest,
  assignment ID, nonce and deadline. Strict duplicate-key rejection, bounded
  JSON, no arbitrary instructions or permissions. Signing does not establish
  truth or remote execution uniqueness.
- 489a4c1ea1b31342836410e90754e9d0e2e02493: restricted LAN HTTPS client.
  Literal RFC1918 IPv4, fixed POST /v1/mentor/assignment, explicit private CA,
  certificate IP SAN verification, TLS 1.2 minimum, bounded 8192-byte
  response and no redirects, proxy or automatic retries.
- 145f9238e4f98c01054590da164045f8053dd986: offline tests for authentication,
  tampering, cross-request correlation, deadlines, invalid payloads, LAN
  restrictions and mocked HTTP response limits.
- f4e6a88a7d60937db6f633bc6feab9da0c451a15: bounded error logging on connection
  cleanup. Fresh CI required; no real certificate handshake has been tested.

Security decisions: HMAC key shared only by trusted adapters, never given to
a model; separate dedicated TLS trust material. The client is not yet wired
to the durable queue and no server, credential, timer or network listener is
installed. Socket timeouts are not absolute wall-clock deadlines; require
an isolated process supervisor before live execution. A valid signed request
can still be replayed until expiry; the remote receiver MUST atomically
persist assignment identity/nonce and refuse repeat execution before
invoking an agent. Require separately scoped agent credentials, bounded
execution, persistent result retrieval, exact reply correlation, protected
configuration and negative TLS tests. Big Brother must never receive
Penny database credentials, operator access, spending or publication rights.

Next: MacBook-side durable receiver and synthetic end-to-end rehearsal;
then restricted Hermes/OpenClaw adapter after actual version verification,
scoped dispatch integration, independent lesson review and measured competency.
Current transport is a synchronous short-task candidate, not the eventual
long-running research job API. No production changes made.
