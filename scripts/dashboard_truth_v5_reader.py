"""Upgrade the observed v4 memory-aware reader without replacing its extensions."""
import ast
import logging

from patch_active_queue_admission import replace

LOG = logging.getLogger(__name__)
OLD = "penny-native-cards/v4"
NEW = "penny-native-cards/v5"
CARD_KEYS = '{"id","title","status","assignee","admission","receipt","input_requested"}'
RUN_KEYS = '{"id","title","status","assignee","admission","receipt","input_requested","claim","last_run"}'


def upgrade_v5_reader(source, helper):
    """Add only run evidence to the observed v4 remote and local projections.

    The v4 schema already transports independently validated memory data.
    Do not rebuild its remote probe, policy classification or SSH transport.
    """
    try:
        tree = ast.parse(source)
        remote = next(
            node for node in tree.body
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "REMOTE"
                    for target in node.targets)
        )
        body = ast.literal_eval(remote.value)
        # Require the observed v4 contract and exact one-time insertion anchors.
        required = ("conn.execute('BEGIN')", "PRAGMA query_only=ON",
                    "mac_memory=observe_mac_memory()", "mac_memory=mac_memory",
                    "idempotency_key", "BACKLOG = frozenset")
        if (type(body) is not str or body.count(OLD) != 1 or
                source.count(OLD) != 2 or NEW in source or
                "project_run(conn,card,sampled)" in source or
                "validate_memory(row[\"mac_memory\"],now)" not in source or
                not all(mark in body for mark in required)):
            raise ValueError("Expected memory-aware v4 card reader; no changes")
        body = replace(body, "        card.update(card_evidence(",
                       "        card.update(project_run(conn,card,sampled))\n"
                       "        card.update(card_evidence(")
        body = helper + "\n" + body.replace(OLD, NEW)
        compile(body, "v5 remote card probe", "exec")

        # Replace only REMOTE and add helper to the local validation namespace.
        # Everything after the existing remote literal, including SSH and
        # cached collection, remains unchanged except the exact schema guard.
        lines = source.splitlines(keepends=True)
        prefix = "".join(lines[:remote.lineno - 1])
        suffix = "".join(lines[remote.end_lineno:])
        suffix = replace(suffix, OLD, NEW)
        suffix = replace(suffix, CARD_KEYS, RUN_KEYS)
        suffix = replace(
            suffix, '            if card["id"] in seen',
            '            if not valid_run(card,row["sampled_at"]):\n'
            '                raise ValueError("Invalid native run evidence")\n'
            '            if card["id"] in seen',
        )
        updated = prefix + helper + "\nREMOTE = " + repr(body) + "\n" + suffix
        compile(updated, "v5 native card reader", "exec")
        return updated
    except Exception:
        LOG.exception("Memory-aware dashboard migration refused")
        raise
