# QC semantic inference adapter

## Objective and state

Provide a narrow synchronous semantic inspection primitive for the NucBox QC service. This is not the persistent proxy, worker heartbeat, task scheduler or final verdict engine. Do not commission it until model qualification and transport integration pass.

The caller supplies one criterion and one verified immutable UTF-8 artifact. Configuration explicitly binds resident model name and digest, context, thinking mode, prompt-byte cap, output-token cap, response-byte cap and socket timeout. Byte limits and token limits are independent units; the adapter never adds them as if they were interchangeable.

State: idle -> acquire single-instance lock -> validate bounded input -> check resident model identity/context -> call nonstreaming chat -> validate assistant role, completion reason, token usage, JSON shape and exact source line -> recheck resident model -> release lock. Busy requests are refused rather than queued. Errors raise and release the lock; they do not generate a pass or fabricated heartbeat.

The observation schema contains status (satisfied/violated/blocked), line (one-based integer or null), quote and reason. Satisfied/violated require an exact nonempty quote at the stated line. Blocked requires null line and empty quote. Returned metadata includes model identity, context and observed prompt/output token counts. Pre/post residency checks are samples, not cryptographic model provenance.

## Security and limitations

Only loopback Ollama /api/ps and /api/chat are used by this adapter; the shared transport additionally permits /api/tags for the isolated benchmark. Environment proxies and HTTP redirects are disabled. The request is generated internally, not accepted as an arbitrary remote Ollama payload. No shell, tools, file reads, model management, task mutations or external calls are exposed.

Prompt bytes and output tokens have separate caps. A byte cap is not a tokenizer and cannot prove the prompt fits the model context. The adapter verifies Ollama's reported prompt/output token counts after inference and rejects usage outside configured budgets; a preflight tokenizer and representative context qualification remain future work. Socket timeout is not a strict total wall-clock deadline; enforce that separately in the service supervisor. The lock is per adapter instance, not global across Ollama clients. Pre/post residency checks cannot eliminate races with other clients; coordinate deployment and model use separately. No persistent Ollama settings or service changes occur.

Exact citation matching verifies that a line exists, not logical relevance or truth of the reason. Semantic observations must be reconciled against independently verified artifacts and trusted deterministic records before any production verdict. The gateway must independently verify artifact provenance, review identity, revision, contract and permissions. Never accept a single-criterion observation as a completed product review.

## Qualification

Run offline unit tests, then qualify the exact model in an isolated maintenance window. Next build the authenticated bounded proxy and its real heartbeat, then connect the existing Hermes lifecycle. Automatic correction remains disabled until unattended end-to-end qualification passes.
