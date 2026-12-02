-- Maker only. Rehearse on disposable clone; never enable LOGIN here.
BEGIN;
SET LOCAL search_path TO pg_catalog,public,pg_temp;
DO $prepare$
DECLARE r text:='penny_mailbox_collector';
BEGIN
 IF current_database()<>'penny' AND current_database() !~ '^penny_upgrade_[0-9]{8}_[0-9]{6}$'
 THEN RAISE EXCEPTION 'expected Penny or upgrade rehearsal database'; END IF;
 IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)
 THEN RAISE EXCEPTION 'trusted administrator required'; END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='penny_mailbox_owner'
   AND NOT (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
 THEN RAISE EXCEPTION 'provision restricted mailbox owner first'; END IF;
 IF EXISTS(SELECT 1 FROM pg_auth_members m JOIN pg_roles x ON x.oid IN (m.member,m.roleid)
   WHERE x.rolname='penny_mailbox_owner')
 THEN RAISE EXCEPTION 'unsafe mailbox owner membership'; END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r) THEN
  EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',r);
 END IF;
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r AND
    (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
 OR EXISTS(SELECT 1 FROM pg_auth_members m JOIN pg_roles x ON x.oid IN (m.member,m.roleid)
    WHERE x.rolname=r)
 THEN RAISE EXCEPTION 'unsafe pre-existing collector role'; END IF;
 EXECUTE format('GRANT CONNECT ON DATABASE %I TO penny_mailbox_collector',current_database());
 EXECUTE format('ALTER ROLE penny_mailbox_collector IN DATABASE %I SET search_path TO public',current_database());
END;
$prepare$;

GRANT USAGE ON SCHEMA public TO penny_mailbox_collector;
GRANT SELECT(task_id,status,result,compute_seconds) ON public.task_outcome TO penny_mailbox_owner;
GRANT CREATE ON SCHEMA public TO penny_mailbox_owner;
ALTER FUNCTION public.penny_mailbox_collect(uuid,text) OWNER TO penny_mailbox_owner;
REVOKE CREATE ON SCHEMA public FROM penny_mailbox_owner;
REVOKE ALL ON FUNCTION public.penny_mailbox_collect(uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.penny_mailbox_collect(uuid,text) TO penny_mailbox_collector;

-- Effective permissions, including inherited PUBLIC grants. Abort rather
-- than modifying shared database permissions used by other services.
DO $audit$
DECLARE target oid:='penny_mailbox_collector'::regrole;
BEGIN
 IF has_schema_privilege(target,'public','CREATE')
 OR has_database_privilege(target,current_database(),'CREATE,TEMP')
 OR EXISTS(SELECT 1 FROM pg_namespace n WHERE n.nspname NOT IN ('public','information_schema')
   AND NOT starts_with(n.nspname,'pg_') AND has_schema_privilege(target,n.oid,'USAGE,CREATE'))
 OR EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='public' AND CASE WHEN c.relkind='S' THEN
    c.relowner=target OR has_sequence_privilege(target,c.oid,'USAGE,SELECT,UPDATE')
   WHEN c.relkind IN ('r','p','v','m','f') THEN c.relowner=target
    OR has_table_privilege(target,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
    OR has_any_column_privilege(target,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
   ELSE false END)
 OR EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
   WHERE n.nspname='public' AND (p.proowner=target
    OR (p.oid<>to_regprocedure('public.penny_mailbox_collect(uuid,text)') AND has_function_privilege(target,p.oid,'EXECUTE'))
    OR has_function_privilege(target,p.oid,'EXECUTE WITH GRANT OPTION')))
 OR NOT has_function_privilege(target,'public.penny_mailbox_collect(uuid,text)','EXECUTE')
 THEN RAISE EXCEPTION 'mailbox collector privilege audit refused'; END IF;
END;
$audit$;

SET LOCAL ROLE penny_mailbox_collector;
SELECT count(*) FROM public.penny_mailbox_collect('00000000-0000-0000-0000-000000000000',repeat('0',64));
RESET ROLE;
COMMIT;
