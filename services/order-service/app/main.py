import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api import health
from app.core.config import get_settings
from app.db.session import engine

from fastapi import Request
from fastapi.responses import JSONResponse

from app.api import orders
from app.core.exceptions import DomainError

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(settings.app_name)

@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    logger.info("starting %s (%s)", settings.app_name, settings.environment)
    yield
    await engine.dispose()
    logger.info("shutdown complete")




app = FastAPI(title="Order Service", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(orders.router)

@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})