from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.crawl_job import CrawlJob


class CrawlJobRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_job(self, url_id: int, status: str = "queued") -> CrawlJob:
        job = CrawlJob(url_id=url_id, status=status)
        self.db.add(job)
        self.db.flush()
        return job

    def mark_started(self, job: CrawlJob) -> CrawlJob:
        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        self.db.add(job)
        self.db.flush()
        return job

    def mark_success(self, job: CrawlJob) -> CrawlJob:
        job.status = "done"
        job.finished_at = datetime.now(timezone.utc)
        self.db.add(job)
        self.db.flush()
        return job

    def mark_failed(self, job: CrawlJob, error_message: str) -> CrawlJob:
        job.status = "failed"
        job.finished_at = datetime.now(timezone.utc)
        job.error_message = error_message
        job.retry_count += 1
        self.db.add(job)
        self.db.flush()
        return job
