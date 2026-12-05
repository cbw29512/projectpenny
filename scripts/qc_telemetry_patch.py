"""Stage changes to the three inspected telemetry components; no live writes."""
import argparse
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def replace(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError("Expected source anchor absent or ambiguous")
    return source.replace(anchor, replacement, 1)


def patch(kind, source):
    if "import validate_qc_exam" in source or "import read_qc_exam" in source:
        raise ValueError("QC telemetry already present")
    if kind == "exporter":
        source = replace(source, "from production_transport import validate_production\n",
            "from production_transport import validate_production\n"
            "from exam_transport import read_qc_exam\n")
        source = replace(source, "        payload = json.dumps(snapshot, allow_nan=False)\n        if",
            "        snapshot['qc_exam'] = read_qc_exam(\n"
            "            Path.home() / '.hermes/profiles/qc/qc-exam-status.json', int(time.time()))\n"
            "        payload = json.dumps(snapshot, allow_nan=False)\n        if")
        return replace(source, "        print(payload)",
            "        if len(payload.encode('utf-8')) > MAX_BYTES:\n"
            "            raise ValueError('Snapshot exceeds byte limit')\n"
            "        print(payload)")
    if kind == "collector":
        source = replace(source, "from production_transport import validate_production\n",
            "from production_transport import validate_production\n"
            "from exam_transport import validate_qc_exam\n")
        return replace(source, '        "production": validate_production(data.get("production"), now),',
            '        "production": validate_production(data.get("production"), now),\n'
            '        "qc_exam": validate_qc_exam(data.get("qc_exam"), now),')
    if kind == "api":
        source = replace(source, "from .production_transport import validate_production\n",
            "from .production_transport import validate_production\n"
            "from .exam_transport import validate_qc_exam\n")
        return replace(source, '            "events": events,',
            '            "events": events,\n'
            '            "qc_exam": validate_qc_exam(data.get("qc_exam"), now)\n'
            '            if 0 <= age <= STALE_SECONDS else None,')
    raise ValueError("Unknown telemetry component")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("exporter", "collector", "api"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        updated = patch(args.kind, args.source.read_text(encoding="utf-8"))
        compile(updated, str(args.output), "exec")
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(updated)
        return 0
    except Exception as exc:
        logger.error("QC telemetry staging failed (%s): %s", type(exc).__name__, exc)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
