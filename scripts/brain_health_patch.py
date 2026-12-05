"""Stage dynamic read-only Ollama health discovery for the deployed kiosk."""
import argparse
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

PROBE = '''def probe(spec):
    """Report resident inventory, never infer token generation or QC activity."""
    name, port = spec
    conn = None
    result = {"model": "Model unavailable", "status": "unknown"}
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        conn.request("GET", "/api/ps")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("model health HTTP error")
        raw = response.read(LIMIT + 1)
        if len(raw) > LIMIT:
            raise ValueError("model health response too large")
        rows = json.loads(raw)["models"]
        if type(rows) is not list or any(type(r) is not dict for r in rows):
            raise ValueError("invalid model health response")
        names = [r.get("name") for r in rows]
        if any(type(n) is not str or not n.strip() or len(n) > 100
               or any(ord(c) < 32 or ord(c) == 127 for c in n) for n in names):
            raise ValueError("invalid resident model name")
        if len(names) != len(set(names)):
            raise ValueError("duplicate resident model name")
        if not rows:
            result.update(model="No resident model", status="standby")
        elif len(rows) != 1:
            # Do not guess which resident model serves a given agent.
            result.update(model=f"Multiple resident models ({len(rows)})",
                          status="multiple", resident_count=len(rows))
        else:
            row = rows[0]
            result.update(model=names[0], status="ready", resident_count=1)
            details = row.get("details")
            if type(details) is dict:
                for field in ("parameter_size", "quantization_level"):
                    value = details.get(field)
                    if (type(value) is str and 0 < len(value) <= 32
                            and all(32 <= ord(c) < 127 for c in value)):
                        result[field] = value
            for field in ("context_length", "size", "size_vram"):
                value = row.get(field)
                if type(value) is int and 0 <= value <= 2**53 - 1:
                    result[field] = value
            digest = row.get("digest")
            if type(digest) is str:
                digest = digest.removeprefix("sha256:")
                if len(digest) == 64 and all(c in "0123456789abcdef" for c in digest):
                    result["model_digest"] = digest
    except (OSError, TimeoutError, http.client.HTTPException) as exc:
        result = {"model": "Model unavailable", "status": "unreachable"}
        logger.debug("Brain %s health unreachable (%s)", name, type(exc).__name__)
    except Exception as exc:
        result = {"model": "Model unavailable", "status": "unknown"}
        logger.warning("Brain %s health unavailable (%s)", name, type(exc).__name__)
    finally:
        if conn is not None:
            conn.close()
    result["checked_at"] = int(time.time())
    return result


'''


def patch(source):
    # Recognize the inspected deployed implementation, not arbitrary code.
    old_models = ('MODELS = (\n'
                  '    ("local", 11434, "qwen3:14b", None),\n'
                  '    ("mac", 21434, "penny-qwen3.8-27b-q8-131k:latest",\n'
                  '     "b3d5160403245a42265ff1393670deea2bb48feb4f205a48d06f4028af0c9954"),\n'
                  ')')
    old_loop = 'for key, _, model, _ in MODELS:'
    old_fallback = '{"model": model, "status": "unknown", "checked_at": None}'
    for anchor in (old_models, old_loop, old_fallback, 'def probe(spec):', 'class BrainHealth:'):
        if source.count(anchor) != 1:
            raise ValueError("Deployed source does not match reviewed anchors")
    source = source.replace(old_models, 'MODELS = (("local", 11434), ("mac", 21434))')
    start = source.index('def probe(spec):')
    end = source.index('class BrainHealth:')
    if start >= end or 'matches = [r for r in rows if r.get("name") == model]' not in source[start:end]:
        raise ValueError("Unexpected deployed probe")
    source = source[:start] + PROBE + source[end:]
    source = source.replace(old_loop, 'for key, _ in MODELS:')
    source = source.replace(old_fallback,
                            '{"model": "Model unavailable", "status": "unknown", "checked_at": None}')
    compile(source, "<staged kiosk_brains>", "exec")
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        updated = patch(args.source.read_text(encoding="utf-8"))
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(updated)
        return 0
    except Exception as exc:
        logger.error("Brain health staging failed (%s): %s", type(exc).__name__, exc)
        return 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    raise SystemExit(main())
