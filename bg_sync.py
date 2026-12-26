import asyncio
from logging_config import logger

_task = None

async def _loop():
    while True:
        await asyncio.sleep(30)
        try:
            import main as m
            fn = getattr(m, "_wrapped_sync_matches", None) or getattr(m, "sync_matches", None)
            if fn:
                await fn()
                logger.info("[BG SYNC] матчи обновлены")
        except Exception as e:
            logger.info(f"[BG SYNC] ошибка: {e}")

async def start_bg_sync():
    global _task
    if _task is None or _task.done():
        _task = asyncio.create_task(_loop())
