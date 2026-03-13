from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import assets as assets_router
from app.api import distribution as distribution_router
from app.api import experiments as experiments_router
from app.api import health, media, opportunities, performance as performance_router
from app.api import pipelines, products, signals
from app.api import optimization as optimization_router
from app.api import strategy as strategy_router
from app.config import settings
from app.logging_config import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    yield


app = FastAPI(
    title="Autonomous Media Engine",
    description="Multi-agent media commerce operating system",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(signals.router, prefix="/api/signals", tags=["signals"])
app.include_router(products.router, prefix="/api/products", tags=["products"])
app.include_router(opportunities.router, prefix="/api/opportunities", tags=["opportunities"])
app.include_router(pipelines.router, prefix="/api/pipelines", tags=["pipelines"])
app.include_router(media.router, prefix="/api/media", tags=["media"])
app.include_router(strategy_router.router, prefix="/api/strategy", tags=["strategy"])
app.include_router(assets_router.router, prefix="/api/assets", tags=["assets"])
app.include_router(distribution_router.router, prefix="/api/distribution", tags=["distribution"])
app.include_router(optimization_router.router, prefix="/api/optimization", tags=["optimization"])
app.include_router(experiments_router.router, prefix="/api/experiments", tags=["experiments"])
app.include_router(performance_router.router, prefix="/api/performance", tags=["performance"])
