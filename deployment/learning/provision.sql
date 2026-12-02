-- Deliberate Maker-only deployment step, NOT an automatic migration.
-- Apply migration 089 first. Rehearse in a protected clone before live use.
BEGIN;
SET LOCAL search_path TO pg_catalog,public,pg_temp;
DO $prepare$
DECLARE r text;
BEGIN
 IF current_database()<>'penny' AND current_database() !~ '^penny_upgrade_[0-9]{8}_[0-9]{6}$'
 THEN RAISE EXCEPTION 'expected Penny or named upgrade rehearsal database'; END IF;
 IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname=current_user)
 THEN RAISE EXCEPTION 'trusted database administrator required'; END IF;
 IF EXISTS(SELECT 1 FROM public.learning_planner_permit)
 THEN RAISE EXCEPTION 'revoke existing permit before provisioning'; END IF;
 FOREACH r IN ARRAY ARRAY['penny_learning_owner','penny_learning_planner'] LOOP
  IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r) THEN
   EXECUTE format('CREATE ROLE %I NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS',r);
  END IF;
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r AND
       (rolcanlogin OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
   OR EXISTS(SELECT 1 FROM pg_auth_members m JOIN pg_roles x ON x.oid IN (m.member,m.roleid)
       WHERE x.rolname=r)
  THEN RAISE EXCEPTION 'unsafe pre-existing planner role: %',r; END IF;
 END LOOP;
 -- Retain effective TEMP for the three existing live roles only.
 -- PUBLIC TEMP would otherwise defeat the isolated planner's effective audit.
 FOREACH r IN ARRAY ARRAY['penny_rehearsal','penny_inference','penny_kiosk'] LOOP
  IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname=r)
     AND has_database_privilege(r,current_database(),'TEMP') THEN
   EXECUTE format('GRANT TEMP ON DATABASE %I TO %I',current_database(),r);
  END IF;
 END LOOP;
 EXECUTE format('REVOKE TEMP ON DATABASE %I FROM PUBLIC',current_database());
 EXECUTE format('GRANT CONNECT ON DATABASE %I TO penny_learning_planner',current_database());
 EXECUTE format('ALTER ROLE penny_learning_planner IN DATABASE %I SET search_path TO public',current_database());
END;
$prepare$;

-- Match the production hardening already applied to the legacy trigger helpers.
REVOKE EXECUTE ON FUNCTION public.vault_append_only(),public.vault_check_reversal() FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO penny_learning_owner,penny_learning_planner;
GRANT CREATE ON SCHEMA public TO penny_learning_owner;
GRANT SELECT ON public.scheduler_control,public.inference_runtime,
 public.learning_planner_permit,public.work_task,public.experiment_learning,
 public.business_experiment_event,public.business_opportunity TO penny_learning_owner;
-- Row locking needs UPDATE on at least one column, not whole-table UPDATE.
GRANT UPDATE (singleton) ON public.scheduler_control,public.inference_runtime,
 public.learning_planner_permit TO penny_learning_owner;
GRANT INSERT ON public.work_task,public.experiment_learning TO penny_learning_owner;
GRANT EXECUTE ON FUNCTION public.penny_bridge_rest_closed(boolean,bigint) TO penny_learning_owner;
ALTER FUNCTION public.penny_learning_plan() OWNER TO penny_learning_owner;
REVOKE CREATE ON SCHEMA public FROM penny_learning_owner;
GRANT EXECUTE ON FUNCTION public.penny_learning_plan() TO penny_learning_planner;

-- Existing trusted operator, not the planner, can arm and revoke.
GRANT SELECT,INSERT,UPDATE,DELETE ON public.learning_planner_permit TO penny_rehearsal;

DO $audit$
DECLARE target oid:='penny_learning_planner'::regrole;
BEGIN
 IF has_schema_privilege(target,'public','CREATE')
  OR has_database_privilege(target,current_database(),'CREATE,TEMP')
  OR EXISTS(SELECT 1 FROM pg_namespace n WHERE n.nspname NOT IN ('public','information_schema')
    AND NOT starts_with(n.nspname,'pg_') AND has_schema_privilege(target,n.oid,'USAGE,CREATE'))
  OR EXISTS(SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='public' AND CASE WHEN c.relkind='S' THEN
      c.relowner=target OR has_sequence_privilege(target,c.oid,'USAGE,SELECT,UPDATE')
    WHEN c.relkind IN ('r','p','v','m','f') THEN
      c.relowner=target OR has_table_privilege(target,c.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
      OR has_any_column_privilege(target,c.oid,'SELECT,INSERT,UPDATE,REFERENCES')
    ELSE false END)
  OR EXISTS(SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public' AND (p.proowner=target OR
      (p.oid<>to_regprocedure('public.penny_learning_plan()') AND has_function_privilege(target,p.oid,'EXECUTE'))
      OR has_function_privilege(target,p.oid,'EXECUTE WITH GRANT OPTION')))
  OR NOT has_function_privilege(target,'public.penny_learning_plan()','EXECUTE')
 THEN RAISE EXCEPTION 'effective planner privilege audit refused'; END IF;
END;
$audit$;

-- No permit exists and the restricted role cannot log in yet.
SET LOCAL ROLE penny_learning_planner;
SELECT status FROM public.penny_learning_plan();
RESET ROLE;
COMMIT;
