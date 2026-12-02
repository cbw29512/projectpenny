"""Actual PostgreSQL archive round trip, restricted to synthetic CI databases."""
import hashlib
import logging
import os
import re
import subprocess
from uuid import uuid4

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo

logger = logging.getLogger(__name__)
MAX_ARCHIVE = 32 * 1024 * 1024


def rows_and_sequences(conn):
    # Only small, synthetic rehearsal data. Include empty tables and exact
    # contents, not merely counts, and preserve sequence positions.
    tables = conn.execute("""SELECT tablename FROM pg_tables
        WHERE schemaname='public' ORDER BY tablename""").fetchall()
    state = {}
    for (name,) in tables:
        rows = conn.execute(sql.SQL("SELECT to_jsonb(t)::text FROM public.{} t "
                                   "ORDER BY to_jsonb(t)::text COLLATE \"C\"")
                            .format(sql.Identifier(name))).fetchall()
        state["table:" + name] = rows
    for (name,) in conn.execute("""SELECT sequencename FROM pg_sequences
            WHERE schemaname='public' ORDER BY sequencename""").fetchall():
        state["sequence:" + name] = conn.execute(
            sql.SQL("SELECT last_value,is_called FROM public.{}")
            .format(sql.Identifier(name))).fetchone()
    return state


def scoped_permissions(conn):
    # Stable named roles, not OIDs which can differ after restoration.
    return conn.execute("""SELECT r.rolname, p.proname, p.prosecdef,
        pg_get_userbyid(p.proowner),p.proconfig,
        has_function_privilege(r.oid,p.oid,'EXECUTE'),
        has_function_privilege(r.oid,p.oid,'EXECUTE WITH GRANT OPTION')
        FROM pg_roles r CROSS JOIN pg_proc p
        JOIN pg_namespace n ON n.oid=p.pronamespace
        WHERE n.nspname='public'
        AND r.rolname IN ('penny_mailbox_planner','penny_mailbox_collector')
        ORDER BY r.rolname,p.proname,pg_get_function_identity_arguments(p.oid)
        """).fetchall()


def postgres_tool(container, program, database, *, archive=None):
    # Use the same PostgreSQL image/version as CI, not the runner's client.
    if not re.fullmatch(r"[a-f0-9]{12,64}", container):
        raise ValueError("invalid disposable service container")
    if not re.fullmatch(r"penny_(upgrade_[0-9]{8}_[0-9]{6}|restore_[a-f0-9]{32})", database):
        raise ValueError("non-rehearsal database refused")
    if program == "pg_dump" and archive is None:
        args = ["--format=custom"]
    elif program == "pg_restore" and isinstance(archive, bytes) and 0 < len(archive) <= MAX_ARCHIVE:
        args = ["--exit-on-error", "--single-transaction"]
    else:
        raise ValueError("invalid archive operation")
    result = subprocess.run(
        ["docker", "exec", "-i", container, program, "--no-password",
         "--username=penny_test", "--dbname=" + database, *args],
        input=archive, capture_output=True, timeout=90, check=True)
    return result.stdout


def verify_archive(test, admin, source, dsn):
    container = os.environ.get("PENNY_TEST_POSTGRES_CONTAINER")
    if not container:
        if os.environ.get("GITHUB_ACTIONS") == "true":
            raise RuntimeError("CI backup rehearsal container missing")
        logger.info("Archive round trip not configured; upgrade-only local rehearsal")
        return
    if admin.info.dbname != "penny_test":
        raise RuntimeError("disposable admin required")
    target = "penny_restore_" + uuid4().hex
    with psycopg.connect(dsn) as conn:
        expected = rows_and_sequences(conn)
        expected_acl = scoped_permissions(conn)
    archive = postgres_tool(container, "pg_dump", source)
    if not 0 < len(archive) <= MAX_ARCHIVE:
        raise ValueError("unexpected archive size")
    admin.execute(sql.SQL("CREATE DATABASE {} TEMPLATE template0").format(sql.Identifier(target)))
    try:
        postgres_tool(container, "pg_restore", target, archive=archive)
        with psycopg.connect(make_conninfo(dsn, dbname=target)) as restored:
            test.assertEqual(rows_and_sequences(restored), expected)
            test.assertEqual(scoped_permissions(restored), expected_acl)
            test.assertEqual(restored.execute(
                "SELECT revoked FROM mailbox_work_permit WHERE task_id IS NULL"
            ).fetchall(), [(True,)])
            test.assertEqual(restored.execute("SELECT content FROM business_memory").fetchone(),
                             ("Verify results before repeating work.",))
            test.assertEqual(restored.execute("SELECT sum(cents) FROM vault_entry").fetchone()[0], 1250)
            restored.execute("SET LOCAL ROLE penny_mailbox_collector")
            with test.assertRaises(psycopg.errors.InsufficientPrivilege):
                with restored.transaction():
                    restored.execute("SELECT * FROM work_task")
        logger.info("Archive round trip passed: %s tables/sequences; SHA256 %s",
                    len(expected), hashlib.sha256(archive).hexdigest())
    except Exception:
        logger.exception("Disposable restore rehearsal failed")
        raise
    finally:
        admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target)))
