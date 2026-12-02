-- Maker-only. Rehearse on an isolated clone. No login or permit is enabled.
BEGIN;
SET LOCAL search_path TO pg_catalog,public,pg_temp;
DO $prepare$
DECLARE r text;
BEGIN
 IF current_database()<>'penny' AND current_database() !~ '^penny_upgrade_[0-9]{8}_[0-9]{6}$'
 THEN RAISE EXCEPTION 'expected Penny or upgrade rehearsal database'; END IF;
 IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)
 THEN RAISE EXCEPTION 'trusted administrator required'; END IF;
 IF EXISTS(SELECT 1 FROM public.mailbox_work_permit)
 THEN RAISE EXCEPTION 'provision before staging permits'; END IF;
 FOREACH r IN ARRAY ARRAY['penny_mailbox_owner','penny_mailbox_planner'] LOOP
  IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r) THEN
   EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',r);
  END IF;
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r AND
    (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
   OR EXISTS(SELECT 1 FROM pg_auth_members m JOIN pg_roles x ON x.oid IN (m.member,m.roleid)
     WHERE x.rolname=r)
  THEN RAISE EXCEPTION 'unsafe pre-existing mailbox role: %',r; END IF;
 END LOOP;
 EXECUTE format('GRANT CONNECT ON DATABASE %I TO penny_mailbox_planner',current_database());
 EXECUTE format('ALTER ROLE penny_mailbox_planner IN DATABASE %I SET search_path TO public',current_database());
END;
$prepare$;

-- Refuse unsafe ambient grants below rather than change privileges of other apps.
GRANT USAGE ON SCHEMA public TO penny_mailbox_owner,penny_mailbox_planner;
GRANT CREATE ON SCHEMA public TO penny_mailbox_owner;
GRANT SELECT ON public.scheduler_control,public.inference_runtime,
 public.work_task,public.mailbox_work_permit TO penny_mailbox_owner;
GRANT UPDATE(singleton) ON public.scheduler_control,public.inference_runtime TO penny_mailbox_owner;
GRANT UPDATE(task_id,admitted_at,revoked) ON public.mailbox_work_permit TO penny_mailbox_owner;
GRANT INSERT ON public.work_task TO penny_mailbox_owner;
GRANT EXECUTE ON FUNCTION public.penny_bridge_rest_closed(boolean,bigint) TO penny_mailbox_owner;
ALTER FUNCTION public.penny_mailbox_plan() OWNER TO penny_mailbox_owner;
ALTER FUNCTION public.penny_mailbox_revoke_on_stop() OWNER TO penny_mailbox_owner;
REVOKE CREATE ON SCHEMA public FROM penny_mailbox_owner;
GRANT EXECUTE ON FUNCTION public.penny_mailbox_plan() TO penny_mailbox_planner;
GRANT SELECT,INSERT ON public.mailbox_work_permit TO penny_rehearsal;
GRANT UPDATE(revoked) ON public.mailbox_work_permit TO penny_rehearsal;

DO $audit$
DECLARE target oid:='penny_mailbox_planner'::regrole;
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
    OR (p.oid<>to_regprocedure('public.penny_mailbox_plan()') AND has_function_privilege(target,p.oid,'EXECUTE'))
    OR has_function_privilege(target,p.oid,'EXECUTE WITH GRANT OPTION')))
 OR NOT has_function_privilege(target,'public.penny_mailbox_plan()','EXECUTE')
 THEN RAISE EXCEPTION 'mailbox planner privilege audit refused'; END IF;
END;
$audit$;

SET LOCAL ROLE penny_mailbox_planner;
SELECT status FROM public.penny_mailbox_plan();
RESET ROLE;
COMMIT;
