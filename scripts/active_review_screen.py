"""Upgrade only already-installed dashboard modules from the known release."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess
import sys

from stage_active_command_center import REPO, mac, nucbox, replace
from active_screen_install import install

sys.path.insert(0, str(REPO))

logger = logging.getLogger(__name__)
MAC_NATIVE_ENV = ".hermes/installs/8678263d2fed4b64/environments/dfcc2aed460c447cb7bf83f457d158f0/venv/bin/python"


def transport():
    return (REPO/"penny/qc/review_metrics_transport.py").read_text()


def screen_files(root, previous):
    # Reconstruct the exact deployed predecessor from its hash-pinned backups.
    summary = json.loads((root/"studio/qc-qualification.json").read_text())
    prior = nucbox(previous/"backup", summary)
    py = prior["studio/active_company_metrics.py"]
    py = replace(py, "from company_metrics_support.read_hermes_agent_usage import read_usage",
        "from company_metrics_support.read_hermes_agent_usage import read_usage\nfrom company_metrics_support.review_metrics_transport import validate_review_metrics")
    py = replace(py, '    remote = data.pop("agent_usage", None)',
        '    remote = data.pop("agent_usage", None)\n    reviews = data.pop("product_review_metrics", None)')
    py = replace(py, '            "product_reviews": None,',
        '            "product_reviews": validate_review_metrics(reviews, now) if data.get("connection") == "LIVE" else None,')
    js = prior["web/app.js"]
    old = (REPO/"scripts/active_company_metrics.js").read_text()
    new = (REPO/"scripts/active_company_review.js").read_text()
    js = replace(js, old, new)
    return prior, {"studio/active_company_metrics.py": py, "web/app.js": js,
                   "studio/company_metrics_support/review_metrics_transport.py": transport()}


def observer_files(root, previous):
    prior = mac(previous/"backup")
    py = prior["studio/collector.py"]
    py = replace(py, "from company_metrics_support.read_hermes_agent_usage import read_usage",
        "from company_metrics_support.read_hermes_agent_usage import read_usage\nfrom active_review_observer import observe_reviews")
    py = replace(py, "    return data\n\n\ndef publish",
        "    data['product_review_metrics'] = observe_reviews()\n    return data\n\n\ndef publish")
    home = Path.home()
    native = home/MAC_NATIVE_ENV
    source = home/".hermes/hermes-agent"
    if not native.is_file() or not source.is_dir():
        raise ValueError("Exact previously verified native environment unavailable")
    # Use a separate qualified checkout; do not edit the installed runtime.
    cfg = {"python":str(native),"hermes_root":str(source),
           "exporter":str(REPO/"scripts/read_product_review_metrics.py")}
    return prior, {"studio/collector.py":py,
                   "studio/active_review_observer.py":(REPO/"scripts/active_review_observer.py").read_text(),
                   "studio/review-export.json":json.dumps(cfg)+"\n",
                   "studio/company_metrics_support/review_metrics_transport.py":transport()}


def apply(root, previous, work, mode):
    """Validate predecessor, compile, backup and replace only selected files."""
    try:
        prior, desired = screen_files(root, previous) if mode=="nucbox" else observer_files(root, previous)
        originals = {name:sha256(prior[name].encode()).hexdigest()
                     for name in desired if name in prior}
        stage = work/"stage"
        stage.mkdir(mode=0o700)
        for name, value in desired.items():
            path = stage/name
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix==".py":
                compile(value, name, "exec")
            path.write_text(value, encoding="utf-8")
        if mode=="nucbox":
            subprocess.run(["node","--check",str(stage/"web/app.js")],check=True,timeout=10)
        (work/"files.json").write_text(json.dumps(sorted(desired)))
        install(root, work, originals=originals)
    except Exception:
        logger.exception("Incremental review screen update refused")
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode",choices=("mac","nucbox"))
    parser.add_argument("--root",type=Path,required=True)
    parser.add_argument("--previous",type=Path,required=True)
    parser.add_argument("--work",type=Path,required=True)
    args=parser.parse_args()
    try:
        apply(args.root.resolve(strict=True),args.previous.resolve(strict=True),
              args.work.resolve(strict=True),args.mode)
        return 0
    except Exception as exc:
        logger.error("Review dashboard update stopped (%s)",type(exc).__name__)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
