# Technology research baseline — 2026-12-05

Research snapshot, not a deployment specification. Official online sources
checked on this date; upstream documentation can move ahead of installed
versions. Verify exact installed versions and effective tool permissions on
both target hosts. No software or model was installed by this research.

## Retain and evaluate

| Technology | Finding and recommendation |
|---|---|
| Hermes Agent | The official latest-release URL resolved to v0.23.6, matching the previously reported MacBook installation. Retain framework; verify effective context, skills, review lifecycle and browser capabilities before adding wrappers. |
| Ollama | Official latest-release URL resolved to v0.40.21. Installed runtime version on each host not established by this research. Compare release notes, security fixes and compatibility before a pinned isolated upgrade; no automatic update. |
| MacBook producer model | Qwen3.8 27B is listed with a 256K advertised context and approximately 18 GB model files. The existing qwen3.8:27b-q4_K_M is the baseline. Advertised context is not verified usable context; measure actual long-context recall, tool reliability, memory and concurrent creative workloads on M1 Max 64 GB. |
| NucBox independent QC | Existing qwen3:14b scored 92/100 on the preserved original test. Run the actual production semantic diagnostic first. Compare installed qwen3.5:9b, qwen3:30b/32b and qwen3-coder:30b when approved; do not assume larger models fit all-GPU. |
| gpt-oss:20b | Official Ollama listing reports a 14 GB model file and MXFP4. Candidate for controlled QC comparison, not established installed or GPU-resident. The RTX 5060 Ti 16 GB must also accommodate runtime/KV cache and other consumers. |
| pplx-decider | A 27B decision model derived from Qwen3.8, listed at 17 GB; uses a distinct SystemOne interface. Interesting research candidate for narrow classifications, not a drop-in semantic adapter or proof of better QC. Do not expand production proxy API or move independence onto the producer host to accommodate it. |
| LFM3 1.7B | Recent small agent model, advertised 256K context. Consider only for bounded non-authoritative routing/classification experiments, not general producer intelligence or final approval. |
| MLX-LM and llama.cpp | Apple-silicon and portable Metal/CUDA inference alternatives respectively. Compare exact compatible model/quantization, context, tool schema and actual end-to-end results in isolated runs; don't replace working Ollama merely for speed. |
| Hermes context and skills | Upstream docs describe profile SOUL identity, priority-based project context selection and on-demand skills. Do not assume every Markdown file loads automatically. Use the existing profile identity plus one verified core project context and trusted on-demand references. Check installed tag behavior and effective prompt. |
| Browser and research | Hermes documents web search/extract and browser backends, including local operation. Verify actual backend, cost, scope and permission boundaries. Playwright is a candidate for repeatable browser acceptance with isolated test accounts; never attach unrestricted personal browser sessions. |
| Build/sandbox | uv provides lockfile-based environments; rootless Docker and no-network mode are candidates for isolated independent execution. Rootless mode alone is not sufficient sandbox evidence; verify mounts, secrets, network, process and resource limits. Never expose the Docker socket to an agent. |
| Agent evaluation | Inspect supports multi-step tool-based evaluation. Consider it for representative holdouts when the existing standard-library harness is insufficient. Keep existing tests and require actual tool/action outcomes, not just correct prose. |

## Source register

- Hermes stable release: https://github.com/NousResearch/hermes-agent/releases/tag/v0.23.6
- Ollama stable release: https://github.com/ollama/ollama/releases/tag/v0.40.21
- Model cards: https://ollama.com/library/qwen3.8 ; https://ollama.com/library/gpt-oss:20b ; https://ollama.com/library/pplx-decider ; https://ollama.com/library/lfm3
- Inference alternatives: https://github.com/ml-explore/mlx-lm ; https://github.com/ggml-org/llama.cpp
- Hermes context and skills: https://hermes-agent.nousresearch.com/docs/user-guide/features/context-files ; https://hermes-agent.nousresearch.com/docs/user-guide/features/skills ; https://hermes-agent.nousresearch.com/docs/reference/skills-catalog
- Hermes research/browser: https://hermes-agent.nousresearch.com/docs/user-guide/features/web-search ; https://hermes-agent.nousresearch.com/docs/user-guide/features/browser
- Browser tests: https://playwright.dev/docs/intro
- Dependency locking: https://docs.astral.sh/uv/concepts/projects/sync/
- Isolation: https://docs.docker.com/engine/security/rootless/ ; https://docs.docker.com/engine/network/drivers/none
- Evaluation: https://inspect.aisi.org.uk/

## Prioritized execution

1. Verify effective live profiles, capabilities and research access without changing services.
2. Qualify the current semantic prompt and compare models only if required.
3. Complete the live independent QC and production/rework loop.
4. Qualify local browser acceptance and repeatable product skills, then deliver one
   revenue-oriented product candidate. Use the existing creative pipeline where needed.
5. Measure outcome and costs, and research improvements against actual bottlenecks.

No benchmark in this snapshot establishes a best model for Penny. Keep the
baseline and require local, representative task and evidence-based comparison.
Research must not become a substitute for completing commercially useful work.
