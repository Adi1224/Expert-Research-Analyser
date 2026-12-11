"""Research job orchestration with an in-memory store.

The store is process-local and is lost on restart; replace it with a database-backed repository
when persistence is needed.
"""

from datetime import UTC, datetime
from threading import Lock
from uuid import UUID, uuid4

from app.schemas.research import ResearchJob, ResearchRequest, ResearchStatus
from app.services.analyser import Analyser


class ResearchService:
    def __init__(self, analyser: Analyser) -> None:
        self._analyser = analyser
        self._jobs: dict[UUID, ResearchJob] = {}
        self._lock = Lock()

    def create(self, request: ResearchRequest) -> ResearchJob:
        job = ResearchJob(
            id=uuid4(),
            topic=request.topic.strip(),
            depth=request.depth,
            status=ResearchStatus.PENDING,
            created_at=datetime.now(UTC),
        )
        try:
            report = self._analyser.analyse(job.topic, job.depth)
        except Exception as exc:  # record any analyser failure on the job
            job = job.model_copy(update={"status": ResearchStatus.FAILED, "error": str(exc)})
        else:
            job = job.model_copy(update={"status": ResearchStatus.COMPLETED, "report": report})
        with self._lock:
            self._jobs[job.id] = job
        return job

    def get(self, job_id: UUID) -> ResearchJob | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self) -> list[ResearchJob]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)
