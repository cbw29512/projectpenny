# NucBox QC guarded staging

This is an installation candidate, not a commission. Reuse the existing
dedicated MacBook local SSH forwarding path; do not provision it again.
The proxy is a single inference endpoint, not a scheduler or verdict authority.

Run only from an exact owner-reviewed checkout after inspecting the target's
existing QC objects. Provide two absolute, separate mode-0600 files outside
Git: the explicit proxy JSON described in QC_PROXY_CONTRACT.md and a random
ASCII token (at least 32 characters). The configured port must be 18883.
Do not infer or automatically choose a model or digest. The model must pass
the existing independent examination before activation; the reported
Research-model invalid-field-set and GPT-OSS 13/14 smoke are not passes.

Run: sudo bash scripts/stage_nucbox_qc_proxy.sh /absolute/proxy.json /absolute/token

The installer copies only the existing proxy modules into /opt/penny/qc,
creates a standard-library-only venv, installs root-owned configuration
and a mode-0600 systemd credential, validates the parser without a network
call, and verifies the existing unit. It refuses existing objects and port
collisions and removes only its own newly created objects on failure.
It does not reload systemd, start or enable the service, change Ollama,
Research, Frigate, Hermes, SSH policy, or install dependencies. Resource
caps remain provisional. Run the integrated offline tests on the exact head
before target staging.

Remaining gates: protected MacBook reviewer policy and negative producer
credential access; model examination and actual load/contention tests;
explicitly authorized start with fresh authenticated heartbeat, wrong-token
and malformed input rejection; process restart and reboot persistence;
same-card independent fail/rework/pass and byte-exact Good promotion.
Do not activate automatic acceptance or replace the existing MacBook QC
until these are proven. Never log or commit the token or private evidence.
