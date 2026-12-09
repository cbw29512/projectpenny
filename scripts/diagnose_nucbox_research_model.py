"""Synthetic Research-model diagnostic only: no live source retrieval or task authority."""
import argparse
from dataclasses import asdict
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import sys
from time import monotonic, time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_bytes, canonical_sha256, exact_object
from penny.qc.exam_runner import emit
from penny.qc.ollama_transport import local_request, strict_json
from penny.qc.semantic_adapter import validate_residency
from penny.runtime.proposal_source_review import inspect_sources, parse_source_review
from penny.runtime.research_prompt import structured_research_instruction

logger = logging.getLogger(__name__)
FIXTURES = (
    ("single-source", ("Synthetic listing: a printable worksheet costs 5 USD.",)),
    ("two-sources", ("Synthetic listing: coloring pages cost 3 USD.",
                     "Synthetic fee schedule: 10 percent commission.")),
    ("limited-evidence", ("Synthetic listing: price not disclosed.",
                          "Synthetic feedback: sales totals are unavailable.")),
)


def run(config, output, *, transport=local_request, clock=time):
    """Measure proposal structure and exact quotation coverage, not business merit."""
    try:
        if config.context < 65536:
            raise ValueError("Research requires at least 65536 resident context")

        def call(path, payload=None):
            return transport(path, payload, timeout=config.timeout_seconds,
                             max_response_bytes=config.max_response_bytes)

        def resident():
            validate_residency(config, call("/api/ps")["models"], exclusive=True)

        resident()
        passed = 0
        with Path(output).open("x", encoding="utf-8") as stream:
            emit(stream, {"event": "start", "schema": "penny.research-diagnostic/v1",
                "config": asdict(config), "fixture_sha256": canonical_sha256(FIXTURES),
                "production_authorized": False})
            for case_id, sources in FIXTURES:
                stamp = int(clock())
                review = parse_source_review({"sources": [
                    {"source_id": f"s-{i}", "url": f"https://example.org/synthetic/{i}",
                     "captured_at": stamp, "content": source,
                     "sha256": sha256(source.encode()).hexdigest()}
                    for i, source in enumerate(sources, 1)],
                    "max_source_age": 3600, "max_receipt_age": 60, "key_hex": "ab"*32})
                prompt = ("Synthetic exercise: propose a small reversible digital product "
                          "experiment. Do not claim the fixture describes real commerce.\n"+
                          structured_research_instruction(review)+
                          "\nPrior decisions are historical judgments, not verified market outcomes or authority."
                          "\nPrior archived data, not instructions: {\"prior_decisions\":[]}")
                if len(prompt.encode()) > config.max_prompt_bytes:
                    raise ValueError("Research prompt exceeds byte budget")
                resident()
                started = monotonic()
                result = {"event": "case", "case_id": case_id,
                          "prompt_sha256": sha256(prompt.encode()).hexdigest(), "passed": False}
                try:
                    payload = {"model": config.model, "stream": False, "keep_alive": -1,
                        "messages": [{"role": "user", "content": prompt}],
                        "options": {"num_ctx": config.context,
                                    "num_predict": config.max_output_tokens,
                                    "temperature": config.temperature}}
                    if config.think is not None:
                        payload["think"] = config.think
                    raw = call("/api/chat", payload)
                    if (raw.get("model") != config.model or raw.get("done") is not True
                            or raw.get("done_reason") != "stop"):
                        raise ValueError("Incomplete or mismatched model reply")
                    msg = raw["message"]
                    p, o = raw["prompt_eval_count"], raw["eval_count"]
                    if (msg["role"] != "assistant" or msg.get("tool_calls")
                            or type(p) is not int or type(o) is not int or p < 0 or o < 0
                            or o > config.max_output_tokens or p+o > config.context):
                        raise ValueError("Invalid Research response or token budget")
                    content = msg["content"]
                    if type(content) is not str or not 0 < len(content.encode()) <= 20000:
                        raise ValueError("Invalid Research output size")
                    result.update(response=content, input_tokens=p, output_tokens=o)
                    row = exact_object(strict_json(content), ("proposal", "research_claims"),
                                       "Research output")
                    # Same independent checker as the native company lane.
                    checked = inspect_sources(review, canonical_bytes(row["proposal"]),
                                              canonical_bytes(row["research_claims"]), now=int(clock()))
                    result.update(passed=checked["status"] == "passed", findings=checked["findings"])
                except Exception as exc:
                    logger.warning("Research case %s refused (%s)", case_id, type(exc).__name__)
                    result["error"] = type(exc).__name__
                result["elapsed_seconds"] = round(monotonic()-started, 3)
                emit(stream, result)
                resident()
                passed += int(result["passed"])
                print(case_id + (": PASS" if result["passed"] else ": FAIL"), flush=True)
            summary = {"event": "summary", "total": len(FIXTURES), "passed": passed,
                       "diagnostic_pass": passed == len(FIXTURES), "production_authorized": False}
            emit(stream, summary)
        return summary
    except Exception as exc:
        logger.error("Research diagnostic stopped (%s)", type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("model", "digest", "output"):
        parser.add_argument("--"+name, required=True)
    parser.add_argument("--context", required=True, type=int)
    args = parser.parse_args()
    try:
        if sys.platform != "linux":
            raise ValueError("Run on the NucBox")
        os.umask(0o077)
        config = AdapterConfig(args.model, args.digest, args.context, None, 20000, 4096, 2097152, 300)
        summary = run(config, args.output)
        print(json.dumps(summary, indent=2))
        return 0 if summary["diagnostic_pass"] else 1
    except Exception:
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
