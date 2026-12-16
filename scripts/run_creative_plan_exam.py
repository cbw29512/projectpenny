"""One offline creative-plan trial; no Hermes changes, model pulls or media rendering."""
import argparse
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import platform
import time

from penny.qc.macbook_admission import worker_slot
from penny.qc.ollama_transport import local_request, strict_json
from scripts.creative_exam_contract import BRIEF, check_project
from scripts.mlx_resident_monitor import memory_sample
from scripts.visual_story_compile import compile_project

logger = logging.getLogger(__name__)
MODELS = (
    "gemma4:31b-it-q8_0", "ripple-preview:65b",
    "hf.co/bartowski/Qwen4-35B-A3B-GGUF:Q5_K_M",
    "nemotron-3.5-bolt:74b-a9b", "muse-glimmer:30b", "penny:latest",
)
CONTEXT = 8192
OUTPUT_TOKENS = 4096


def api(route, payload=None):
    return local_request(route, payload, timeout=600, max_response_bytes=2 * 1024**2)


def write(path, obj):
    with path.open("x", encoding="utf-8") as out:
        json.dump(obj, out, indent=2, ensure_ascii=False, allow_nan=False)


def run(model, root, *, transport=api, observe=memory_sample):
    """Only one candidate at a time; preserve raw evidence and one repair."""
    try:
        if model not in MODELS:
            raise ValueError("Candidate not in approved exam cohort")
        lock = Path.home() / "Penny/audits/.expanded-model-exam.lock"
        example = (Path(__file__).resolve().parents[1] / "examples/visual_story/lighthouse.json").read_text()
        prompt = BRIEF + "\nSchema example:\n" + example
        root = Path(root)
        with worker_slot("penny"):
            if lock.exists() or transport("/api/ps")["models"]:
                raise RuntimeError("Another examination or resident model; defer")
            installed = {m["name"]: m for m in transport("/api/tags")["models"]}
            if model not in installed:
                raise ValueError("Model missing; no download authorized")
            digest = installed[model]["digest"]
            root.mkdir(mode=0o700, exist_ok=False)
            write(root / "assignment.json", {
                "schema": "penny.creative-plan-exam/v1", "model": model,
                "digest": digest, "context": CONTEXT, "output_tokens": OUTPUT_TOKENS,
                "prompt": prompt, "prompt_sha256": sha256(prompt.encode()).hexdigest(),
                "owner_approved": False,
            })
            correction = ""
            for attempt in (1, 2):
                if lock.exists() or transport("/api/ps")["models"]:
                    raise RuntimeError("Competing workload detected; preserve evidence")
                before = observe()
                if before["free_percent"] < 25:
                    raise RuntimeError("Insufficient initial memory headroom")
                start = time.monotonic()
                payload = {
                    "model": model, "stream": False, "keep_alive": 0,
                    "format": "json",
                    "options": {"num_ctx": CONTEXT, "num_predict": OUTPUT_TOKENS,
                                "temperature": 0, "seed": 42},
                    "messages": [{"role": "system", "content": "You are a creative producer. Return the requested JSON only."},
                                 {"role": "user", "content": prompt + correction}],
                }
                raw = transport("/api/chat", payload)
                write(root / f"response-{attempt}.json", raw)
                after = observe()
                if raw.get("model") != model or raw.get("done") is not True:
                    raise RuntimeError("Model identity or completion not verified")
                counts = [raw.get("prompt_eval_count"), raw.get("eval_count")]
                if any(type(n) is not int or n < 0 for n in counts) or sum(counts) > CONTEXT or counts[1] > OUTPUT_TOKENS:
                    raise RuntimeError("Token budget violation")
                if after["free_percent"] < 10 or after["swap_used_bytes"] - before["swap_used_bytes"] > 1024**3:
                    raise RuntimeError("Memory budget exceeded")
                if {m["name"]: m["digest"] for m in transport("/api/tags")["models"]}.get(model) != digest:
                    raise RuntimeError("Model digest changed")
                evidence = {"attempt": attempt, "elapsed_seconds": round(time.monotonic()-start, 2),
                            "memory_before": before, "memory_after": after}
                try:
                    project = check_project(strict_json(raw["message"]["content"]))
                except (ValueError, KeyError, TypeError) as exc:
                    logger.warning("Plan rejected: %s", type(exc).__name__)
                    write(root / f"attempt-{attempt}.json", {**evidence, "compiled": False,
                          "error_type": type(exc).__name__})
                    correction = "\nYour prior answer failed the schema or assignment checks. Recheck every field, count, ID, dimension, caption and reference. Return a complete corrected JSON project."
                    continue
                path = root / "project.json"
                write(path, project)
                manifest = compile_project(path, root / "jobs")
                write(root / "result.json", {**evidence, "compiled": True,
                      "project_sha256": manifest["project_sha256"], "jobs": manifest["jobs"],
                      "creative_review": "pending", "owner_approved": False})
                return True
            write(root / "result.json", {"compiled": False, "attempts": 2,
                  "creative_review": "pending", "owner_approved": False})
            return False
    except Exception:
        logger.exception("Creative trial stopped; no approval inferred")
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", choices=MODELS)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if platform.system() != "Darwin" or platform.machine() != "arm64":
            raise ValueError("Owner MacBook only")
        os.umask(0o077)
        return 0 if run(args.model, args.output) else 1
    except Exception:
        logger.exception("Trial aborted")
        return 2


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
