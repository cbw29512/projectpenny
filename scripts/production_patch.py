"""Prepare staged, syntax-checked production integrations; never edit live files."""
import argparse
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)


def replace_once(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise ValueError("Expected deployment anchor missing or ambiguous")
    return source.replace(anchor, replacement, 1)


def asset_line(route, file_name, media):
    return f'    "{route}": (ROOT / "kiosk/{file_name}", "{media}; charset=utf-8"),\n'


def patch_handler(source):
    assets = {
        "/command-center": ("command-center.html", "text/html"),
        "/command-center.css": ("command-center.css", "text/css"),
        "/command-center-state.mjs": ("command-center-state.mjs", "text/javascript"),
        "/command-center-view.mjs": ("command-center-view.mjs", "text/javascript"),
        "/command-center-monitor.mjs": ("command-center-monitor.mjs", "text/javascript"),
    }
    missing = []
    for route, (file_name, media) in assets.items():
        expected = asset_line(route, file_name, media)
        matches = [line for line in source.splitlines(keepends=True) if f'"{route}":' in line]
        if matches and (len(matches) != 1 or matches[0].strip() != expected.strip()):
            raise ValueError(f"Existing asset route differs: {route}")
        if not matches:
            missing.append(expected)
    if missing:
        source = replace_once(source, "ASSETS = {\n", "ASSETS = {\n" + "".join(missing))
    return source


def patch_source(kind, source, board=None):
    marker = '"/command-center-monitor.mjs":' if kind == "handler" else "import validate_production"
    if marker in source:
        raise ValueError("Command-center integration already present")
    if kind == "exporter":
        if not isinstance(board, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", board):
            raise ValueError("Invalid board")
        source = replace_once(source, "from pathlib import Path\n",
            "from pathlib import Path\nfrom production_export import read_board\n"
            "from production_transport import validate_production\n")
        return replace_once(source, "        print(json.dumps(snapshot, allow_nan=False))",
            "        snapshot['production'] = validate_production(\n"
            "            read_board(Path.home() / '.local/bin/penny', " + repr(board) + "), int(time.time()))\n"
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
        return patch_handler(source)
    raise ValueError("Unsupported patch kind")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("exporter", "collector", "api", "handler"))
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--board")
    args = parser.parse_args()
    try:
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