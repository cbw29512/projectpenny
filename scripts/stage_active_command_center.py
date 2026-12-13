#!/usr/bin/env python3
"""Stage exact source-compatible additions to the deployed Operations dashboard."""
import argparse
from hashlib import sha256
import json
import logging
from pathlib import Path
import subprocess

logger = logging.getLogger(__name__)
REPO = Path(__file__).resolve().parents[1]
ORIGINALS = {
    "studio/server.py": "b97bcd47013103487944ce70e557fb2924a42f091709f047164ffe9ca23f51b2",
    "web/index.html": "ec3f42189b7e1ecddb5526f29d57eb80f45bae278033e72dc67758fa26dec1cc",
    "web/app.js": "6566551307f79cb4dc4c02bda89d801338fc408a8d7808afb85db3fbe01f1c18",
    "web/style.css": "88e7146fa3d0585fe6a765fa3a2c60f06df85a31a9b16a278568c5333835e455",
    "studio/collector.py": "0b152251fc00c8fceb57d51f76b58ebe6eb38d3a8c740d4abbb280c505712571",
}


def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Missing or ambiguous active source anchor")
    return source.replace(old, new, 1)


def original(root, name):
    path = root/name
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError("Unexpected source path: " + name)
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != ORIGINALS[name]:
        raise ValueError("Active source has changed: " + name)
    return raw.decode("utf-8")


def support():
    """Reuse the CI-qualified reader and allowlist with local package imports."""
    reader = (REPO/"scripts/read_hermes_agent_usage.py").read_text()
    reader = replace(reader, 'sys.path.insert(0, str(Path(__file__).resolve().parents[1]))\nfrom penny.qc.command_metrics_transport import validate_agent_usage',
                     'from .command_metrics_transport import validate_agent_usage')
    return {
        "studio/company_metrics_support/__init__.py": '"""Dashboard-only telemetry helpers."""\n',
        "studio/company_metrics_support/command_metrics_transport.py":
            (REPO/"penny/qc/command_metrics_transport.py").read_text(),
        "studio/company_metrics_support/read_hermes_agent_usage.py": reader,
    }


def nucbox(root, summary):
    from penny.qc.command_metrics_transport import validate_qualification
    if validate_qualification(summary) is None:
        raise ValueError("Exact qualification projection required")
    out = support()
    server = original(root, "studio/server.py")
    server = replace(server, "from ops_state import project_ops",
                     "from ops_state import project_ops\nfrom active_company_metrics import project as company_metrics")
    out["studio/server.py"] = replace(server, "data['operations'] = project_ops(data)",
        "data['operations'] = project_ops(data)\n                data['company_metrics'] = company_metrics(data)")
    html = original(root, "web/index.html")
    out["web/index.html"] = replace(html, '<section class="bottom">',
        '<section id="company-measurements" aria-label="Company measured usage and QC results"></section>\n<section class="bottom">')
    app = original(root, "web/app.js")
    # Keep the existing production lanes and service footer; add one small metrics strip.
    app = replace(app, "function render(){", (REPO/"scripts/active_company_metrics.js").read_text()+"\nfunction render(){")
    out["web/app.js"] = replace(app, "  const services=o.services??{};",
                                 "  renderCompanyMetrics(d?.company_metrics);\n  const services=o.services??{};")
    out["web/style.css"] = original(root, "web/style.css") + (REPO/"scripts/active_company_metrics.css").read_text()
    out["studio/active_company_metrics.py"] = (REPO/"scripts/active_company_metrics.py").read_text()
    out["studio/qc-qualification.json"] = json.dumps(summary, allow_nan=False)+"\n"
    return out


def mac(root):
    out = support()
    collector = original(root, "studio/collector.py")
    collector = replace(collector, "from state import snapshot",
        "from state import snapshot\nfrom company_metrics_support.read_hermes_agent_usage import read_usage")
    out["studio/collector.py"] = replace(collector, "    return data\n\n\ndef publish",
        "    data['agent_usage'] = {role: read_usage(HOME/'.hermes', role, now=int(time.time()))\n"
        "                           for role in ('penny', 'qc')}\n    return data\n\n\ndef publish")
    return out


def stage(root, output, mode, summary=None):
    root = Path(root).resolve(strict=True)
    output = Path(output)
    if output.exists():
        raise ValueError("Use a new stage directory")
    files = nucbox(root, summary) if mode == "nucbox" else mac(root)
    output.mkdir(mode=0o700)
    for name, source in files.items():
        path = output/name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".py":
            compile(source, name, "exec")
        path.write_text(source, encoding="utf-8")
    if mode == "nucbox":
        subprocess.run(["node", "--check", str(output/"web/app.js")], check=True, timeout=15)
    return sorted(files)


def main():
    import sys
    sys.path.insert(0, str(REPO))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("nucbox", "mac"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--summary", type=Path)
    args = parser.parse_args()
    try:
        summary = json.loads(args.summary.read_text()) if args.summary else None
        print(json.dumps(stage(args.root, args.output, args.mode, summary)))
        return 0
    except Exception as exc:
        logger.error("Active dashboard staging refused: %s", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
