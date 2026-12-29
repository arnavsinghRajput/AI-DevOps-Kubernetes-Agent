from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api.health import router
from app.api.investigation import router as investigation_router
from app.core.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting AI Kubernetes Agent")
    yield
    logger.info("Stopping AI Kubernetes Agent")


app = FastAPI(title="AI Kubernetes Agent", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_headers=["Authorization"],
    allow_methods=["GET", "POST"],
)
app.include_router(router)
app.include_router(investigation_router)
