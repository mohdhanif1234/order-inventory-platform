import asyncio
import logging

from aiokafka import AIOKafkaConsumer, ConsumerRecord

from app.core.config import get_settings
from app.db.session import SessionFactory, engine
from app.handlers import PoisonMessage, process_message

s = get_settings()
logging.basicConfig(level=s.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(s.app_name)


async def handle(msg: ConsumerRecord) -> None:
    for attempt in range(1, s.max_attempts + 1):
        try:
            result = await process_message(SessionFactory, msg.value)
            logger.info("%s topic=%s partition=%d offset=%d key=%s",
                        result, msg.topic, msg.partition, msg.offset, msg.key.decode() if msg.key else None)
            return
        except PoisonMessage as exc:
            logger.error("skipping poison message at %s[%d]@%d: %s",
                         msg.topic, msg.partition, msg.offset, exc)
            return  # Week 5: send to a DLQ instead of dropping
        except Exception:
            logger.exception("attempt %d/%d failed at offset %d", attempt, s.max_attempts, msg.offset)
            if attempt == s.max_attempts:
                raise  # crash WITHOUT committing -> redelivered after restart
            await asyncio.sleep(min(2**attempt, 30))


async def run() -> None:
    consumer = AIOKafkaConsumer(
        *s.kafka_topics,
        bootstrap_servers=s.kafka_bootstrap_servers,
        group_id=s.kafka_group_id,
        client_id=s.app_name,
        enable_auto_commit=False,      # we commit only after the work is done
        auto_offset_reset="earliest",  # a brand-new group starts from the beginning
    )
    await consumer.start()
    logger.info("consuming %s as group '%s'", s.kafka_topics, s.kafka_group_id)
    try:
        async for msg in consumer:
            await handle(msg)
            await consumer.commit()    # at-least-once: commit after success
    finally:
        await consumer.stop()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())