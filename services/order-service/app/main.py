import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import health, orders
from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.db.session import engine
from app.events.publisher import KafkaPublisher, NoopPublisher

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(settings.app_name)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    publisher = KafkaPublisher(settings.kafka_bootstrap_servers, settings.kafka_client_id)
    await publisher.start()
    app.state.publisher = publisher
    logger.info("starting %s (%s), kafka=%s", settings.app_name, settings.environment,
                settings.kafka_bootstrap_servers)
    yield
    await publisher.stop()
    await engine.dispose()
    logger.info("shutdown complete")


app = FastAPI(title="Order Service", version="0.2.0", lifespan=lifespan)
app.state.publisher = NoopPublisher()  # replaced by lifespan; keeps tests Kafka-free
app.include_router(health.router)
app.include_router(orders.router)


@app.exception_handler(DomainError)
async def domain_error_handler(_: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message})