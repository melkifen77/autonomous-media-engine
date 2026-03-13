from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.signal import RawSignal, SignalSource
from app.schemas.signals import RawSignalRead

router = APIRouter()


@router.get("", response_model=list[RawSignalRead])
async def list_signals(
    source: SignalSource | None = None,
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = select(RawSignal).order_by(RawSignal.collected_at.desc())
    if source:
        query = query.where(RawSignal.source == source)
    query = query.offset(offset).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/count")
async def count_signals(
    source: SignalSource | None = None,
    db: AsyncSession = Depends(get_db),
):
    query = select(func.count()).select_from(RawSignal)
    if source:
        query = query.where(RawSignal.source == source)
    total = (await db.execute(query)).scalar()
    return {"count": total}
