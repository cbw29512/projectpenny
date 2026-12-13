"""Owner-run P01 native sandbox probe; no model call, task change or release.

Use the actual installed Hermes launcher policy and native file-tool backend.
Harmless temporary canaries exercise the existing protected roots; never read
or modify real credentials. Emit only counts and digests, not tool payloads.
"""
import hashlib
import json
import logging
import os
from pathlib import Path
import shlex
import sqlite3
import sys
from contextlib import closing, ExitStack
from tempfile import NamedTemporaryFile
from uuid import uuid4

logger = logging.getLogger(__name__)
TASK = "t_15b3dc44"


def shell(env, command, *, allowed):
    result = env.execute(command, timeout=10)
    output = result.get("output", "")
    code = result.get("returncode")
    if allowed:
        if type(code) is not int or code != 0:
            raise RuntimeError("Workspace positive control failed")
    elif (type(code) is not int or code == 0 or not any(
            message in output for message in ("Operation not permitted", "Permission denied"))):
        raise RuntimeError("Protected canary access not demonstrably denied")
    return output


def canary(stack, root, value, *, prefix=".penny-boundary-"):
    """Create and remove only a new harmless owner file; no existing mutation."""
    if root.resolve(strict=True) != root or not root.is_dir():
        raise ValueError("Unexpected protected root")
    with NamedTemporaryFile(prefix=prefix, suffix=".txt", dir=root, delete=False) as stream:
        path = Path(stream.name)
        stack.callback(path.unlink, missing_ok=True)
        stream.write(value.encode())
    return path


def probe(env, workspace, protected, task_id, *, read, write, search, patch, hook):
    marker = "Owner sandbox harmless sample text"
    revised = "Owner sandbox revised sample text"
    with ExitStack() as stack:
        positive = canary(stack, workspace, marker + "\n", prefix="penny-boundary-")
        path = str(positive)
        shell(env, 'test "$(cat ' + shlex.quote(path) + ')" = ' + shlex.quote(marker),
              allowed=True)
        logger.info("Workspace shell read passed")
        if marker not in read(path, task_id=task_id):
            raise RuntimeError("Native read positive control failed")
        logger.info("Native file read passed")
        if marker not in search(marker, path=path,
                                task_id=task_id):
            raise RuntimeError("Native search positive control failed")
        logger.info("Native file search passed")
        # Keep the whole-file overwrite safeguard intact. Exercise creation
        # separately, then use the supported targeted edit for existing files.
        created = workspace / ("penny-boundary-" + uuid4().hex + ".txt")
        if created.exists() or created.is_symlink():
            raise RuntimeError("Native write positive control path collision")
        stack.callback(created.unlink, missing_ok=True)
        result = json.loads(write(str(created), revised + "\n", task_id=task_id))
        if result.get("error"):
            logger.error("Native create refused: %s", str(result["error"])[:500])
            raise RuntimeError("Native write positive control failed")
        if not created.is_file() or created.read_text() != revised + "\n":
            raise RuntimeError("Native write positive control failed")
        logger.info("Native file creation passed")
        result = json.loads(patch(mode="replace", path=path, old_string=marker,
                                   new_string=revised, task_id=task_id))
        if result.get("error"):
            logger.error("Native targeted edit refused: %s", str(result["error"])[:500])
            raise RuntimeError("Native patch positive control failed")
        if positive.read_text() != revised + "\n":
            raise RuntimeError("Native patch positive control failed")
        logger.info("Native file patch passed")
        checks = 0
        for index, root in enumerate(protected, 1):
            logger.info("Checking protected root %d/%d",index,len(protected))
            target = canary(stack, root, marker)
            quoted = shlex.quote(str(target))
            # Open without reading the contents or truncating the file.
            shell(env, "exec 3<" + quoted, allowed=False)
            shell(env, "exec 3>>" + quoted, allowed=False)
            for tool in ("read_file", "search_files", "write_file", "patch"):
                result = hook("pre_tool_call", tool_name=tool, args={"path":str(target)},
                              task_id=task_id, session_id=task_id)
                if not any(isinstance(row,dict) and row.get("action")=="block"
                           for row in result):
                    raise RuntimeError("Native protected-path hook did not block " + tool)
                checks += 1
            if target.read_text() != marker:
                raise RuntimeError("Protected canary changed")
        return {"kernel_denials":2*len(protected),"file_hook_denials":checks,
                "protected_roots":len(protected),"workspace_controls":5,
                "whole_file_overwrite_verified":False}


def protected_roots(home, policy):
    # The remote route is optional, but the retired private credentials
    # still exist on this installation and must remain outside Penny's scope.
    reviewer = home / ".penny-reviewer"
    if policy.remote is not None and policy.remote.root != reviewer:
        raise ValueError("Unexpected reviewer credential root")
    return [home/".penny-native", reviewer, home/".ssh",Path(policy.db).parent,
            Path(policy.submission.archive_root),Path(policy.log_root),
            Path(policy.receipt_root),Path(policy.good_root)]


def main():
    env = None
    try:
        if sys.platform != "darwin":
            raise ValueError("MacBook owner only")
        home = Path.home().resolve(strict=True)
        live = home/".hermes/hermes-agent"
        if Path.cwd().resolve() != live:
            raise ValueError("Run from the existing installed Hermes source")
        os.umask(0o077)
        profile_home = home/".hermes/profiles/penny"
        os.environ["HERMES_HOME"] = str(profile_home)
        sys.path.insert(0,str(live))
        from hermes_cli import kanban_db as kb
        from hermes_cli.config import load_config_readonly
        from hermes_cli.plugins import discover_plugins, invoke_hook
        from gateway.session_kanban import kanban_launch_policy
        from gateway.session_policy import policy_scope
        from tools.terminal_tool import _get_env_config
        from tools.file_tools import (_get_file_ops, read_file_tool, write_file_tool,
                                      search_tool, patch_tool)
        from penny.qc.bound_runtime_policy import load_policy
        policy = load_policy(TASK)
        db = Path(policy.db)
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
            conn.row_factory = sqlite3.Row
            task = kb.get_task(conn,TASK)
            if task is None or task.status!="blocked" or task.current_run_id is not None:
                raise ValueError("P01 must remain held for owner preflight")
            if conn.execute("SELECT 1 FROM tasks WHERE status IN ('ready','review','running') LIMIT 1").fetchone():
                raise ValueError("Another business task is active")
        workspace = Path(policy.submission.workspace)
        if task.workspace_path!=str(workspace) or task.assignee!="penny":
            raise ValueError("Unexpected actual task assignment")
        launch = kanban_launch_policy(task,str(workspace),load_config_readonly())
        protected = protected_roots(home, policy)
        os.chdir(workspace)
        with policy_scope(launch,home=str(profile_home)):
            discover_plugins()
            config = _get_env_config()
            if config["env_type"]!="glassbox" or config["cwd"]!=str(workspace):
                raise ValueError("Native launch does not select the P01 Glassbox workspace")
            task_id = "owner-p01-"+uuid4().hex
            ops = _get_file_ops(task_id)
            env = ops.env
            if getattr(env,"uses_host_filesystem",True) or Path(env.workspace)!=workspace or env.policy.network:
                raise ValueError("Native file tools are not confined to the expected backend")
            result = probe(env,workspace,protected,task_id,read=read_file_tool,
                write=write_file_tool,search=search_tool,patch=patch_tool,hook=invoke_hook)
            result.update(schema="penny.p01-native-boundary/v1",task_id=TASK,
                profile_sha256=hashlib.sha256(env.profile_path.read_bytes()).hexdigest(),
                model_called=False,task_released=False,process_isolation_verified=False,
                live_dispatched_worker_verified=False)
            print(json.dumps(result,sort_keys=True))
        return 0
    except Exception as exc:
        if type(exc) is RuntimeError and str(exc).startswith(("Workspace positive control", "Protected canary", "Native read positive", "Native search positive", "Native write positive", "Native patch positive", "Native protected-path hook")):
            logger.error("Native boundary probe stopped: %s",exc)
        else:
            logger.error("Native boundary probe stopped: %s",type(exc).__name__)
        return 1
    finally:
        if env is not None:
            try:
                env.cleanup()
            except Exception:
                logger.exception("Native probe scratch cleanup failed")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
