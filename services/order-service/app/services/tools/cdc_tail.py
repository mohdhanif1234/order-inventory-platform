import asyncio
import json
import sys

from aiokafka import AIOKafkaConsumer

from app.core.config import get_settings

TOPICS = ["orders_db.public.orders", "orders_db.public.order_items"]
OPS = {"c": "INSERT", "u": "UPDATE", "d": "DELETE", "r": "SNAPSHOT"}


async def main(from_start: bool) -> None:
    c = AIOKafkaConsumer(
        *TOPICS,
        bootstrap_servers=get_settings().kafka_bootstrap_servers,
        group_id=None,  # no committed offsets: a pure viewer
        auto_offset_reset="earliest" if from_start else "latest",
    )
    await c.start()
    print(f"tailing {TOPICS} (from_start={from_start}) ...")
    try:
        async for m in c:
            if m.value is None:
                print("TOMBSTONE", m.key)
                continue
            e = json.loads(m.value)
            row = e["after"] or e["before"]
            table = e["source"]["table"]
            note = row.get("status", "")
            if e["op"] == "u" and table == "orders":
                note = f'{e["before"]["status"]} -> {e["after"]["status"]} (v{e["after"]["version"]})'
            print(f'{OPS[e["op"]]:8} {table:11} p{m.partition} o{m.offset:<4} id={row["id"][:8]} {note}')
    finally:
        await c.stop()


if __name__ == "__main__":
    asyncio.run(main("--from-start" in sys.argv))