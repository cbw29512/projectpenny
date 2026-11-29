"""Private sticker quality rubric and exact artifact verification."""
from hashlib import sha256
from .sticker_sheet import render_sticker_sheet

CRITERIA=("legibility","branding","originality","privacy","completeness")


def read_locked(conn,task_id,now):
    """Caller holds scheduler lock; never infer approval from valid SVG."""
    row=conn.execute("""SELECT c.result_sha256,o.result,a.content,a.content_sha256,
        t.state,o.status AS outcome_status
        FROM workshop_sticker_candidate c
        JOIN work_task t ON t.id=c.task_id
        JOIN workshop_task w ON w.task_id=t.id
        JOIN task_outcome o ON o.task_id=t.id
        LEFT JOIN workshop_sticker_artifact a ON a.task_id=t.id
        WHERE c.task_id=%s AND t.member_id IS NULL AND
        starts_with(t.idempotency_key,'workshop:'||w.opportunity_id||':sticker:')""",
        (task_id,)).fetchone()
    if row is None:
        return None
    if row["content"] is None:
        return {"status":"not_staged","artifact":None}
    if (row["state"]!="succeeded" or row["outcome_status"]!="succeeded"
            or row["result"] is None
            or sha256(row["result"].encode()).hexdigest()!=row["result_sha256"]
            or sha256(row["content"].encode()).hexdigest()!=row["content_sha256"]
            or render_sticker_sheet(row["result"])!=row["content"]):
        return {"status":"integrity_error","artifact":None}
    return {"status":"private_prototype","artifact":{
        "format_version":"sticker-svg-v1","content":row["content"],
        "content_sha256":row["content_sha256"]}}
