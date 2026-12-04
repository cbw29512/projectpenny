"""Prepare staged, syntax-checked integration patches; never edit live files."""
import argparse
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


def replace_once(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError("Expected deployment anchor missing or ambiguous")
    return source.replace(anchor, replacement, 1)


def patch_source(kind, source, board=None):
    # Do not stack the integration onto an already patched deployment.
    marker = '"/production-monitor.mjs":' if kind == "handler" else "import validate_production"
    if marker in source:
        raise ValueError("Production integration already present")
    if kind == "exporter":
        if not isinstance(board, str) or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", board
        ):
            raise ValueError("Invalid board")
        source = replace_once(source, "from pathlib import Path\n",
            "from pathlib import Path\nfrom production_export import read_board\n"
            "from production_transport import validate_production\n")
        return replace_once(source,
            "        print(json.dumps(snapshot, allow_nan=False))",
            "        snapshot['production'] = validate_production(\n"
            "            read_board(Path.home() / '.local/bin/penny', "
            + repr(board) + "), int(time.time()))\n"
            "        payload = json.dumps(snapshot, allow_nan=False)\n"
            "        if len(payload.encode('utf-8')) > MAX_BYTES:\n"
            "            snapshot['production'] = None\n"
            "            payload = json.dumps(snapshot, allow_nan=False)\n"
            "        print(payload)")
    if kind == "collector":
        source = replace_once(source, "from pathlib import Path\n",
            "from pathlib import Path\nfrom production_transport import validate_production\n")
        return replace_once(source, '        "events": cleaned,',
            '        "events": cleaned,\n'
            '        "production": validate_production(data.get("production"), now),')
    if kind == "api":
        source = replace_once(source, "from pathlib import Path\n",
            "from pathlib import Path\nfrom .production_transport import validate_production\n")
        return replace_once(source, '            "events": events,',
            '            "events": events,\n'
            '            "production": validate_production(data.get("production"), now)\n'
            '            if 0 <= age <= STALE_SECONDS else None,')
    if kind == "handler":
        assets = {"production": ("production.html", "text/html"),
                  "production-state.mjs": ("production-state.mjs", "text/javascript"),
                  "production-board.mjs": ("production-board.mjs", "text/javascript"),
                  "production-monitor.mjs": ("production-monitor.mjs", "text/javascript"),
                  "production-board.css": ("production-board.css", "text/css")}
        rows = "".join(f'    "/{route}": (ROOT / "kiosk/{file}", "{media}; charset=utf-8"),\n'
                       for route, (file, media) in assets.items())
        return replace_once(source, "ASSETS = {\n", "ASSETS = {\n" + rows)
    raise ValueError("Unsupported patch kind")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("exporter", "collector", "api", "handler"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--board")
    args = parser.parse_args()
    try:
        # Exclusive create refuses to overwrite originals or any existing stage file.
        result = patch_source(args.kind, args.source.read_text(), args.board)
        compile(result, str(args.output), "exec")
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(result)
        print("Staged:", args.output)
        return 0
    except Exception as exc:
        logger.error("Patch preparation failed (%s): %s", type(exc).__name__, exc)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
