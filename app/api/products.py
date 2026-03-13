from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.product import NormalizedProduct, ProductCluster
from app.schemas.products import NormalizedProductRead, ProductClusterRead

router = APIRouter()


@router.get("", response_model=list[NormalizedProductRead])
async def list_products(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(NormalizedProduct)
        .order_by(NormalizedProduct.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/clusters", response_model=list[ProductClusterRead])
async def list_clusters(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    query = (
        select(ProductCluster)
        .order_by(ProductCluster.product_count.desc())
        .offset(offset)
        .limit(limit)
    )
    result = await db.execute(query)
    return result.scalars().all()
