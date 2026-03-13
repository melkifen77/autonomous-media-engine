from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.pipelines.opportunity_pipeline import OpportunityPipeline
from app.schemas.pipelines import PipelineRunResult

router = APIRouter()


@router.post("/opportunity/run", response_model=PipelineRunResult)
async def run_opportunity_pipeline(db: AsyncSession = Depends(get_db)):
    pipeline = OpportunityPipeline(db)
    result = await pipeline.run()
    return result
