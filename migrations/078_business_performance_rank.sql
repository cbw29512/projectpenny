BEGIN;
-- A stable business identity is its original experiment. Subsequent trials
-- join only by explicit reviewed lineage, never by matching names.
CREATE TABLE business_rank_lineage (
 opportunity_id uuid PRIMARY KEY REFERENCES business_opportunity(id),
 root_id uuid NOT NULL REFERENCES business_opportunity(id),
 reviewer_id uuid NOT NULL,
 recorded_at bigint NOT NULL,
 CHECK(opportunity_id<>root_id)
);
CREATE TRIGGER business_rank_lineage_immutable BEFORE UPDATE OR DELETE ON business_rank_lineage
FOR EACH ROW EXECUTE FUNCTION vault_append_only();
REVOKE ALL ON business_rank_lineage FROM PUBLIC;
CREATE VIEW business_performance_rank WITH (security_barrier=true) AS
WITH trials AS (
 SELECT coalesce(l.root_id,b.id) AS root_id,b.id,b.created_at,
   e.recorded_at,e.measured_count,b.target,e.action
 FROM business_opportunity b
 LEFT JOIN business_rank_lineage l ON l.opportunity_id=b.id
 LEFT JOIN business_experiment_event e ON e.opportunity_id=b.id AND e.action='measured'
), totals AS (
 SELECT root_id,count(*) FILTER (WHERE measured_count>=target) AS score,
   count(*) FILTER (WHERE measured_count<target) AS missed,
   count(*) AS trials,
   max(recorded_at) FILTER (WHERE measured_count>=target) AS last_success
 FROM trials GROUP BY root_id
)
SELECT t.root_id,b.title,t.score,t.missed,t.trials,t.last_success,b.created_at
FROM totals t JOIN business_opportunity b ON b.id=t.root_id;
REVOKE ALL ON business_performance_rank FROM PUBLIC;
COMMIT;
