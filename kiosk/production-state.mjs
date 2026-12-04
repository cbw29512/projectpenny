// Read-only production projection, no network or scheduler writes.
export function projectProduction(snapshot, now, log = message => { if (typeof console !== "undefined") console.warn(message); }) {
  const lanes = {backlog:[],ready:[],running:[],review:[],rework:[],blocked:[],done:[],unverified:[],unknown:[]};
  const invalid = connection => ({connection,lanes,admittedCount:null,plannedCount:null,verifiedCount:null});
  const record = x => x !== null && typeof x === "object" && !Array.isArray(x);
  const integer = x => Number.isSafeInteger(x) && x >= 0;
  const str = x => typeof x === "string" && x.trim().length > 0 && x.length <= 160;
  const sha = x => typeof x === "string" && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(x);
  const nullable = (x, check) => x === null || check(x);
  try {
    // Fail closed rather than silently dropping invalid cards.
    if (!record(snapshot) || snapshot.schema_version !== 1 || !integer(now) ||
        !integer(snapshot.sampled_at) || !Array.isArray(snapshot.tasks) ||
        (snapshot.backlog !== null && !Array.isArray(snapshot.backlog)) || snapshot.tasks.length > 200 ||
        (snapshot.backlog?.length ?? 0) > 200) throw Error("Invalid snapshot");
    const age = now - snapshot.sampled_at;
    if (age > 45 || age < -2) return invalid("stale");
    const ids = new Set(), planned = new Set();
    const map = new Map([["triage","backlog"],["todo","backlog"],["scheduled","backlog"],
      ["ready","ready"],["running","running"],["review","review"],["changes_requested","rework"],
      ["rework","rework"],["blocked","blocked"],["failed","blocked"]]);
    // Validate the entire snapshot before populating display lanes.
    for (const t of snapshot.tasks) {
      if (!record(t) || ![t.board,t.id,t.title,t.assignee,t.status].every(str) ||
          !nullable(t.started_at, v => integer(v) && v <= snapshot.sampled_at) ||
          !nullable(t.deadline_at, integer) ||
          (t.started_at !== null && t.deadline_at !== null && t.deadline_at < t.started_at) ||
          !nullable(t.artifact_count, integer) || !nullable(t.revision, sha)) throw Error("Invalid task metadata");
      const key = JSON.stringify([t.board,t.id]);
      if (ids.has(key)) throw Error("Duplicate task");
      ids.add(key);
      if (t.qc !== null && (!record(t.qc) || !str(t.qc.reviewer) ||
          !sha(t.qc.revision) || !["pass","fail","blocked"].includes(t.qc.verdict) ||
          !integer(t.qc.reviewed_at) || t.qc.reviewed_at > snapshot.sampled_at ||
          !str(t.qc.evidence_ref))) throw Error("Invalid QC metadata");
    }
    for (const p of (snapshot.backlog ?? [])) {
      if (!record(p) || !str(p.id) || !str(p.title) || planned.has(p.id)) throw Error("Invalid planned item");
      planned.add(p.id);
    }
    for (const t of snapshot.tasks) {
      // The adapter must authenticate reviewer identity; this is a second guard.
      const matched = t.qc !== null && t.revision !== null && t.qc.revision === t.revision &&
        t.qc.reviewer.trim().toLowerCase() !== t.assignee.trim().toLowerCase();
      const verdict = matched ? t.qc.verdict : null;
      const terminal = ["done","completed"].includes(t.status);
      let lane = terminal ? (verdict === "pass" ? "done" : "unverified") : (map.get(t.status) ?? "unknown");
      if (terminal || t.status === "review") {
        if (verdict === "fail") lane = "rework";
        if (verdict === "blocked") lane = "blocked";
      }
      lanes[lane].push({board:t.board,id:t.id,title:t.title,assignee:t.assignee,status:t.status,
        started_at:t.started_at,deadline_at:t.deadline_at,artifact_count:t.artifact_count,
        revision:t.revision,qc_verdict:verdict,admitted:true});
    }
    for (const p of (snapshot.backlog ?? [])) lanes.backlog.push({id:p.id,title:p.title,admitted:false});
    return {connection:"connected",lanes,admittedCount:snapshot.tasks.length,
      plannedCount:snapshot.backlog?.length ?? null,verifiedCount:lanes.done.length};
  } catch (error) {
    // Never display partially validated records or log private input data.
    for (const lane of Object.values(lanes)) lane.length = 0;
    try { log("Production snapshot rejected: invalid metadata"); } catch { /* logging must not prevent safe fallback */ }
    return invalid("unavailable");
  }
}
