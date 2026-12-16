"""Validated filesystem access for the authenticated review server."""
from pathlib import Path

from penny_originals.owner_review import load_package
from penny_originals.revision_contract import JOB_ID


class ReviewRepository:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)

    @property
    def single(self):
        return (self.root / "review.json").is_file()

    def package(self, job_id=None):
        if self.single:
            package = self.root
        else:
            if not isinstance(job_id, str) or not JOB_ID.fullmatch(job_id):
                raise ValueError("A valid review job ID is required")
            package = self.root / job_id
            if package.is_symlink() or not package.is_dir():
                raise ValueError("Unknown review job")
        record = load_package(package / "review.json")
        if job_id is not None and job_id != record["job_id"]:
            raise ValueError("Review directory and job ID disagree")
        return package, record
