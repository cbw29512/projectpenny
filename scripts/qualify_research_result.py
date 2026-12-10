"""One scoped physical Research result qualification; no native task mutations."""
import argparse
from dataclasses import asdict
from functools import partial
from hashlib import sha256
import json
import logging
import os
from pathlib import Path
import sys
from time import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from penny.qc.adapter_config import AdapterConfig
from penny.qc.common import canonical_bytes, canonical_sha256, exact_object
from penny.qc.ollama_transport import strict_json
from penny.runtime.research_ssh import parse_link, send
from penny.runtime.research_capture import retrieve
from penny.runtime.research_wire import exchange
from penny.runtime.research_inference import proposal_schema
from penny.runtime.research_prompt import structured_research_instruction
from penny.runtime.proposal_source_review import parse_source_review, inspect_sources

logger = logging.getLogger(__name__)


def run(config, transport, output):
    """Preserve captured source and unmodified response before independent review."""
    try:
        with Path(output).open("x", encoding="utf-8") as stream:
            def record(event, **fields):
                stream.write(json.dumps({"event":event, **fields}, ensure_ascii=False,
                                        allow_nan=False)+"\n")
                stream.flush()
                os.fsync(stream.fileno())

            record("start", production_authorized=False, config=asdict(config),
                   schema_sha256=canonical_sha256(proposal_schema()))
            try:
                snapshot, media, body = retrieve("qualification", "https://example.org/",
                                                 send=transport)
                record("source", snapshot=snapshot, media=media,
                       raw_sha256=sha256(body).hexdigest())
                review = parse_source_review({"sources":[snapshot], "max_source_age":3600,
                    "max_receipt_age":60, "key_hex":"ab"*32})
                prompt = ("Qualification exercise only. Propose a small hypothetical "
                          "digital product experiment. The source is a test website, "
                          "not evidence of customer demand or revenue.\n"+
                          structured_research_instruction(review))
                record("prompt", prompt_sha256=sha256(prompt.encode()).hexdigest())
                result = exchange(config, prompt, max_result_bytes=20000, send=transport)
                record("response", content=result.content, input_tokens=result.input_tokens,
                       output_tokens=result.output_tokens)
                row = exact_object(strict_json(result.content), ("proposal","research_claims"),
                                   "Research output")
                checked = inspect_sources(review, canonical_bytes(row["proposal"]),
                                          canonical_bytes(row["research_claims"]), now=int(time()))
                record("review", result=checked)
                return {"status":checked["status"], "model":config.model,
                        "think":config.think, "context":config.context,
                        "config_sha256":canonical_sha256(asdict(config)),
                        "schema_sha256":canonical_sha256(proposal_schema()),
                        "input_tokens":result.input_tokens,"output_tokens":result.output_tokens,
                        "source_review":checked,"production_authorized":False}
            except Exception as exc:
                record("error", error_type=type(exc).__name__)
                raise
    except Exception as exc:
        logger.warning("Research result qualification stopped (%s)",type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("Run physical qualification on MacBook")
        os.umask(0o077)
        config = AdapterConfig(**strict_json(Path(args.config).read_bytes()))
        root = Path.home()/".penny-research-link"
        link = parse_link({"host":"192.168.50.50", "identity":str(root/"identity"),
                           "known_hosts":str(root/"known_hosts")}, workspace=Path.cwd())
        result = run(config, partial(send,link,workspace=Path.cwd()), args.output)
        print(json.dumps(result, indent=2))
        print("PRIVATE REPORT:", Path(args.output).resolve())
        return 0 if result["status"]=="passed" else 1
    except Exception as exc:
        logger.error("Qualification not passed (%s)",type(exc).__name__)
        return 2


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
