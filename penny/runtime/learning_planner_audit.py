"""Read-only effective privilege audit for the local public-schema planner."""
import logging

logger = logging.getLogger(__name__)
LOGIN = "penny_learning_planner"
OWNER = "penny_learning_owner"


def verify_planner_login(conn):
    """Preserve the exact learning-only privilege contract."""
    return _verify_scoped_login(conn, LOGIN, OWNER, "public.penny_learning_plan()")


def verify_discovery_login(conn):
    """Discovery is an independent login and cannot invoke learning."""
    return _verify_scoped_login(conn, "penny_discovery_planner",
                                "penny_discovery_owner", "public.penny_discovery_plan()")


def _verify_scoped_login(conn, login_name, owner_name, routine):
    """Audit fixed trusted lane descriptors, never model/caller supplied SQL."""
    try:
        # Explicitly support the current NucBox public-schema deployment.
        # No general relaxation of the dedicated-schema runtime auditor.
        row = conn.execute("""SELECT current_user,session_user,current_database(),
            current_schemas(false),r.rolcanlogin,
            r.rolsuper OR r.rolcreaterole OR r.rolcreatedb OR r.rolreplication OR r.rolbypassrls,
            EXISTS(SELECT 1 FROM pg_auth_members m WHERE m.member=r.oid),
            has_database_privilege(r.oid,d.oid,'CREATE,TEMP'),
            r.oid=d.datdba,has_schema_privilege(r.oid,'public','USAGE'),
            has_schema_privilege(r.oid,'public','CREATE')
            FROM pg_roles r CROSS JOIN pg_database d
            WHERE r.rolname=current_user AND d.datname=current_database()""").fetchone()
        if not row:
            return False
        user,session,db,path,login,privileged,member,db_write,owns,usage,create=row
        if (user!=login_name or session!=login_name or db!="penny"
                or list(path) not in (["public"],["pg_catalog","public"])
                or not login or not usage or any((privileged,member,db_write,owns,create))):
            return False
        extra = conn.execute("""SELECT EXISTS(SELECT 1 FROM pg_namespace n
            WHERE n.nspname NOT IN ('public','information_schema')
            AND NOT starts_with(n.nspname,'pg_')
            AND has_schema_privilege(current_user,n.oid,'USAGE,CREATE'))""").fetchone()[0]
        if extra:
            return False
        relation = conn.execute("""SELECT EXISTS(SELECT 1 FROM pg_class c
            JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public'
            AND CASE WHEN c.relkind='S' THEN
                has_sequence_privilege(current_user,c.oid,'USAGE,SELECT,UPDATE')
            WHEN c.relkind IN ('r','p','v','m','f') THEN
                has_table_privilege(current_user,c.oid,
                    'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
                OR has_any_column_privilege(current_user,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
            ELSE false END)""").fetchone()[0]
        if relation:
            return False
        routines=conn.execute("""SELECT p.oid=to_regprocedure(%s)::oid,
            p.prosecdef,p.proconfig,o.rolname,
            o.rolcanlogin OR o.rolsuper OR o.rolcreaterole OR o.rolcreatedb OR o.rolreplication OR o.rolbypassrls,
            EXISTS(SELECT 1 FROM pg_auth_members m WHERE m.member=o.oid),
            has_function_privilege(current_user,p.oid,'EXECUTE WITH GRANT OPTION')
            FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
            JOIN pg_roles o ON o.oid=p.proowner
            WHERE n.nspname='public' AND has_function_privilege(current_user,p.oid,'EXECUTE')""",(routine,)).fetchall()
        return routines == [(True,True,["search_path=pg_catalog, public, pg_temp"],
                             owner_name,False,False,False)]
    except Exception as exc:
        logger.error("Planner login audit failed (%s)",type(exc).__name__)
        raise
