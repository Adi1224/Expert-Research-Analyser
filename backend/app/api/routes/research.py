from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_research_service
from app.schemas.research import ResearchJob, ResearchRequest
from app.services.research import ResearchService

router = APIRouter(prefix="/research", tags=["research"])

Service = Annotated[ResearchService, Depends(get_research_service)]


@router.post("", response_model=ResearchJob, status_code=status.HTTP_201_CREATED)
def create_research(request: ResearchRequest, service: Service) -> ResearchJob:
    return service.create(request)


@router.get("", response_model=list[ResearchJob])
def list_research(service: Service) -> list[ResearchJob]:
    return service.list()


@router.get("/{job_id}", response_model=ResearchJob)
def get_research(job_id: UUID, service: Service) -> ResearchJob:
    job = service.get(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Research job not found")
    return job
