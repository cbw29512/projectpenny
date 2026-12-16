"""Dashboard views; product review states and worker states remain distinct."""
from dataclasses import dataclass, field


@dataclass
class DashboardItem:
    job_id: str
    title: str
    state: str
    status: str
    detail: str = ""
    task_id: str = ""
    thumbnail: str = ""
    updated_at: str = ""
    worker_status: str = ""
    progress: object = None
    failure_note: str = ""
    replacement_job_ids: list = field(default_factory=list)


@dataclass
class Dashboard:
    review: list = field(default_factory=list)
    working: list = field(default_factory=list)
    attention: list = field(default_factory=list)
    finished: list = field(default_factory=list)
    unreadable: int = 0
    board_note: str = ""
    other: list = field(default_factory=list)
