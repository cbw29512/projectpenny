"""Inventory Penny infrastructure without installing, loading or stopping any tool."""
import argparse
import json
import logging
import os
import platform
import shutil
from datetime import datetime, timezone
from pathlib import Path

from penny_originals.state_io import atomic_json
from penny_originals.studio_probe import command, comfyui, ollama

LOG = logging.getLogger(__name__)
SCHEMA = "penny.studio-inventory/v1"


def _executable(name, locations):
    """Presence is deliberately not a verified functional smoke test."""
    try:
        found = shutil.which(name)
        for path in ([Path(found)] if found else []) + list(locations):
            if path.is_file() and os.access(path, os.X_OK):
                return {"status": "present_not_tested", "path": str(path)}
        return {"status": "not_found_in_checked_paths"}
    except OSError:
        LOG.warning("Cannot inspect tool %s", name)
        return {"status": "unavailable"}


def _packages(env, wanted):
    """Read dist-info directory names, without importing venv packages."""
    try:
        if not (env / "bin/python").is_file():
            return {"status": "not_found_in_checked_paths"}
        names = {}
        for info in (env / "lib").glob("python*/site-packages/*.dist-info"):
            stem = info.name[:-len(".dist-info")]
            package, separator, version = stem.partition("-")
            if separator and package.lower().replace("_", "-") in wanted:
                names[package] = version
        return {"status": "present_not_tested", "path": str(env), "packages": names}
    except OSError:
        LOG.warning("Cannot inspect environment %s", env.name)
        return {"status": "unavailable"}


def _processes():
    """Use RSS and executable basename only, not potentially secret command arguments."""
    result = command(["/bin/ps", "-axo", "pid=,rss=,comm="], limit=512 * 1024)
    if result["status"] != "observed":
        return result
    rows = []
    for line in result["value"].splitlines():
        fields = line.split(maxsplit=2)
        if len(fields) == 3 and fields[0].isdigit() and fields[1].isdigit():
            rows.append({"pid": int(fields[0]), "rss_kib": int(fields[1]),
                         "executable": Path(fields[2]).name})
    return {"status": "observed", "value": sorted(rows, key=lambda r: r["rss_kib"], reverse=True)[:12]}


def collect(home=None, comfy_port=8188, ollama_port=11434):
    """Return an evidence snapshot, not an installation or production certification."""
    home = Path(home or Path.home())
    penny = home / "Penny"
    brew = Path("/opt/homebrew/bin")
    local = home / ".local/bin"
    apps = Path("/Applications")
    tools = {
        "hermes": [local / "hermes", home / ".hermes/hermes-agent/.hermes/bin/hermes"],
        "ffmpeg": [brew / "ffmpeg"],
        "ffprobe": [brew / "ffprobe"],
        "ollama": [apps / "Ollama.app/Contents/Resources/ollama", brew / "ollama"],
        "blender": [apps / "Blender.app/Contents/MacOS/Blender", brew / "blender"],
        "whisper-cli": [brew / "whisper-cli", local / "whisper-cli"],
        "inkscape": [apps / "Inkscape.app/Contents/MacOS/inkscape", brew / "inkscape"],
        "krita": [apps / "krita.app/Contents/MacOS/krita", apps / "Krita.app/Contents/MacOS/krita"],
    }
    disk = shutil.disk_usage(home)
    result = {
        "schema": SCHEMA,
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "host": {"platform": platform.system(), "architecture": platform.machine(),
                 "disk_free_bytes": disk.free, "disk_total_bytes": disk.total},
        "tools": {name: _executable(name, candidates) for name, candidates in tools.items()},
        "environments": {
            "comfyui": _packages(home / ".local/share/penny-comfy-py312",
                                 {"torch", "torchvision", "torchaudio", "comfyui-frontend-package"}),
            "publishing": _packages(penny / "Environments/publishing",
                                    {"pillow", "reportlab", "pypdf", "python-docx", "ebooklib", "fonttools"}),
        },
        "ollama": ollama(ollama_port),
        "comfyui": comfyui(comfy_port),
        "memory": {"status": "not_checked_on_non_macos"},
    }
    if platform.system() == "Darwin":
        result["memory"] = {
            "physical_bytes": command(["/usr/sbin/sysctl", "-n", "hw.memsize"]),
            "swap_usage": command(["/usr/sbin/sysctl", "-n", "vm.swapusage"]),
            "vm_stat": command(["/usr/bin/vm_stat"]),
            "top_processes": _processes(),
        }
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comfy-port", type=int, default=8188)
    parser.add_argument("--ollama-port", type=int, default=11434)
    parser.add_argument("--output", type=Path, help="Optional private JSON snapshot; existing parent required")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    try:
        if not all(1 <= port <= 65535 for port in (args.comfy_port, args.ollama_port)):
            raise ValueError("Ports must be between 1 and 65535")
        result = collect(comfy_port=args.comfy_port, ollama_port=args.ollama_port)
        if args.output:
            atomic_json(args.output, result)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, TypeError):
        LOG.exception("Studio inventory failed")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
