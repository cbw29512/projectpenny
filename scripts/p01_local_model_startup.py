"""Held owner recovery of the exact qualified MacBook Ollama model.

No model downloads, substitutions, evictions, scheduler or agent authority.
The owner must hold the existing shared worker slot and all business cards.
"""
import logging
import subprocess

logger = logging.getLogger(__name__)


def require_macbook_idle(*, run=subprocess.run):
    """Conservatively refuse visible established Ollama client connections."""
    result = run(["/usr/sbin/lsof","-nP","-iTCP:11434","-sTCP:ESTABLISHED"],
                 capture_output=True,text=True,timeout=10,check=False)
    # lsof returns 1 for no matching files. Errors/warnings are not proof of
    # idleness. This check cannot exclude a new or invisible external client.
    if result.returncode != 1 or result.stdout.strip() or result.stderr.strip():
        raise RuntimeError("Ollama connection inventory is active or uncertain")


def ensure_resident(config, *, transport, validate, idle=require_macbook_idle):
    """Reuse the existing residency loader only when the inventory is empty."""
    from research_trial_residency import TrialResidency
    try:
        trial = TrialResidency(transport=transport,idle=idle)
        rows = trial.inventory()
        if rows:
            # Wrong context, digest or another model: fail closed, never evict.
            validate(config,rows,exclusive=True)
            return {"model_started":False}
        tags = trial.request("/api/tags",timeout=5)["models"]
        if type(tags) is not list or any(type(row) is not dict for row in tags):
            raise ValueError("Invalid installed model inventory")
        matches = [row for row in tags if row.get("name")==config.model]
        if len(matches)!=1 or matches[0].get("digest")!=config.model_digest:
            raise ValueError("Exact qualified local model is not installed")
        # TrialResidency.load rechecks idle and the empty inventory before
        # sending one empty-message keep-alive request to the existing server.
        trial.load(config)
        logger.info("Qualified MacBook model residency restored")
        return {"model_started":True}
    except Exception as exc:
        logger.error("Local QC model startup refused (%s)",type(exc).__name__)
        raise


def verify_installed_runtime(repo,live,revision,*,package_paths):
    """Read the exact installed package; never reinstall or alter runtime files."""
    try:
        for name in package_paths(repo,revision):
            path=live/name
            expected=subprocess.check_output(["git","-C",str(repo),"show",
                revision+":"+name],timeout=10)
            if path.resolve(strict=True)!=path or path.read_bytes()!=expected:
                raise ValueError("Installed runtime differs: "+name)
    except Exception as exc:
        logger.error("Installed runtime verification stopped (%s)",type(exc).__name__)
        raise


def warm_held(config, *, slot, check, unchanged, pair, transport, validate):
    """Hold the existing QC slot while checking the exact owner boundary."""
    try:
        with slot("qc"):
            check()
            if not unchanged():
                raise ValueError("Maintenance boundary changed")
            if pair is not None:
                pair()
            return ensure_resident(config,transport=transport,validate=validate)["model_started"]
    except Exception as exc:
        logger.error("Held local startup stopped (%s)",type(exc).__name__)
        raise
