"""Native source probe without pytest; executes one case in a fresh interpreter.

Exit 3 identifies only the expected Glassbox cwd mismatch, never an import error.
Run exclusively in the isolated checkout created by qualify_native_glassbox.sh.
"""
import importlib.util
import json
import logging
import os
from dataclasses import asdict
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace

logging.basicConfig(level=logging.WARNING)
logger = logging.getLogger(__name__)
CASES = {
    "glassbox-conflict": ("glassbox", "other", "task"),
    "glassbox-default": ("glassbox", None, "task"),
    "ssh": ("ssh", "/srv/app", "/srv/app"),
    "docker": ("docker", "/workspace/app", "/workspace/app"),
    "local": ("local", "other", "task"),
    "missing": ("glassbox", None, None),
}


def run_case(name):
    try:
        root = Path.cwd().resolve()
        for module in ("gateway.session_kanban", "gateway.session_policy", "tools.terminal_tool"):
            spec = importlib.util.find_spec(module)
            if not spec or not spec.origin or not Path(spec.origin).resolve().is_relative_to(root):
                raise ValueError("Import outside isolated source: " + module)
        backend, configured, expected = CASES[name]
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory).resolve()
            home, task_dir, other = (fixture / part for part in ("home", "task", "other"))
            for path in (home, other):
                path.mkdir()
            if name != "missing":
                task_dir.mkdir()
            terminal = {"backend": backend}
            if configured is not None:
                terminal["cwd"] = str(other) if configured == "other" else configured
            config = {"terminal": terminal, "model": {"default": "m", "provider": "custom"}}
            (home / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
            os.environ["HERMES_HOME"] = str(home)
            os.environ["HERMES_KANBAN_HOME"] = str(home)

            from gateway.session_kanban import kanban_launch_policy
            from gateway.session_policy import policy_scope, restore_policy
            from persistence.core.errors import AuthorityRefusal
            task = SimpleNamespace(model_override="m", provider_override="custom",
                                   reasoning_effort=None, assignee="default")
            if name == "missing":
                try:
                    kanban_launch_policy(task, str(task_dir), config)
                except AuthorityRefusal:
                    print("PASS:", name)
                    return 0
                raise ValueError("Missing workspace was not refused")
            policy = kanban_launch_policy(task, str(task_dir), config)
            if policy.cwd != str(task_dir):
                raise ValueError("Unexpected policy workspace")
            expected_cwd = str(task_dir) if expected == "task" else expected
            actual = json.loads(policy.terminal_json).get("TERMINAL_CWD")
            if actual != expected_cwd:
                if backend == "glassbox":
                    print("WORKSPACE_MISMATCH:", name)
                    return 3
                raise ValueError("Remote/local terminal cwd mismatch")
            from tools.terminal_tool import _get_env_config
            with policy_scope(restore_policy(asdict(policy))):
                actual = _get_env_config()
            if actual["cwd"] != expected_cwd:
                raise ValueError("Restored terminal factory cwd mismatch")
            print("PASS:", name)
            return 0
    except Exception as exc:
        logger.error("Native case %s blocked: %s: %s", name, type(exc).__name__, exc)
        return 1


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in CASES:
        sys.exit(2)
    sys.exit(run_case(sys.argv[1]))
