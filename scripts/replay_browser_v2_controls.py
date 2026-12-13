"""Owner-only physical replay of the installed version-bound browser route.

Reuse the four known controls and independent comparator. This proves the
authenticated exchange and selected preflight checks, not complete hostile
HTML isolation or a native acceptance receipt.
"""
import argparse
from hashlib import sha256
import logging
import os
from pathlib import Path
import sys

# Use the existing deployed native runtime for all transport and comparisons.
LIVE = Path.home() / ".hermes/hermes-agent"
sys.path.insert(0, str(LIVE))
from penny.qc.browser_ssh import parse_browser_link, command, MAX_REPLY
from penny.qc.browser_target import MAX_REQUEST
from penny.qc.browser_diagnostic_replay import verify_control, CONTROLS
from penny.qc.common import canonical_bytes, digest
from penny.qc.containment_audit import read_bounded
from penny.qc.ollama_transport import strict_json
from penny.runtime.research_pipe import exchange_pipe

logger = logging.getLogger(__name__)
REV = "604fb91c3e69ce08c17d2a49d7ce1f0b669ed9ae"
BROWSER = "Chrome/159.0.8154.58"


def versioned_control(raw, *, cfg, revision, mode, expected, exchange=exchange_pipe):
    """Validate an exact archived v1 fixture and capture its actual v2 exchange."""
    try:
        request = strict_json(raw)
        if (set(request) != {"schema","mode","artifact_sha256","html"}
                or request["schema"] != "penny.browser-exchange/v1"
                or request["mode"] != mode):
            raise ValueError("Foreign original diagnostic fixture")
        frame = canonical_bytes({**request,"schema":"penny.browser-exchange/v2",
                                 "runtime_revision":revision})
        reply = exchange(command(cfg),frame,max_response_bytes=MAX_REPLY,timeout=210)
        result = strict_json(reply)
        if (result.get("runtime_revision") != revision or result.get("browser") != BROWSER
                or canonical_bytes(result) != reply):
            raise ValueError("Versioned browser evidence identity differs")
        # Independently recompute every result using the already installed
        # comparator. Remove only the verified version field for its v1 API.
        comparison = {k:v for k,v in result.items() if k!="runtime_revision"}
        report = verify_control(canonical_bytes(request),canonical_bytes(comparison),
                                mode=mode,expected=expected)
        report.update(runtime_revision=revision,
                      request_sha256=sha256(frame).hexdigest(),
                      result_sha256=sha256(reply).hexdigest())
        return frame,reply,report
    except Exception as exc:
        logger.warning("Versioned physical control refused (%s)",type(exc).__name__)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures",required=True,type=Path)
    parser.add_argument("--evidence",required=True,type=Path)
    args = parser.parse_args()
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner only")
        os.umask(0o077)
        home = Path.home().resolve(strict=True)
        from penny.qc.private_record import open_private_root
        for path in (args.fixtures,args.evidence):
            os.close(open_private_root(path))
        if args.fixtures == args.evidence:
            raise ValueError("Preserve original evidence")
        link = home / ".penny-browser-link"
        os.close(open_private_root(link))
        cfg = parse_browser_link({"host":"192.168.50.50",
            "identity":str(link/"identity"),"known_hosts":str(link/"known_hosts")},
            protected_paths=(args.fixtures,args.evidence,home/"Penny",home/".penny-native"))
        controls = {}
        for name,mode,expected in CONTROLS:
            frame,reply,report = versioned_control(
                read_bounded(args.fixtures/(name+".request.json"),MAX_REQUEST),
                cfg=cfg,revision=REV,mode=mode,expected=expected)
            for suffix,raw in ((".request.json",frame),(".result.json",reply)):
                with (args.evidence/(name+suffix)).open("xb") as stream:
                    stream.write(raw)
            controls[name] = report
            print(name,report["cases"],report["status"],flush=True)
        if sum(r["cases"] for r in controls.values()) != 20:
            raise ValueError("Incomplete physical control coverage")
        for mode in ("layout","functional"):
            if controls[mode+"-positive"]["artifact_sha256"] == controls[mode+"-negative"]["artifact_sha256"]:
                raise ValueError("Positive and negative fixtures must differ")
        report = {"schema":"penny.browser-versioned-physical/v1",
                  "runtime_revision":REV,"browser":BROWSER,"controls":controls,
                  "cases":20,"origin_authenticated":True,
                  "selected_host_preflight_passed":True,
                  "complete_hostile_html_isolation_verified":False,
                  "production_authorized":False}
        with (args.evidence/"diagnostic.json").open("xb") as stream:
            stream.write(canonical_bytes(report))
        print(canonical_bytes(report).decode())
        return 0
    except Exception as exc:
        logger.error("Versioned physical replay stopped (%s)",type(exc).__name__)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
