"""PostgreSQL-backed FSM storage for aiogram 3."""
import json

from aiogram.fsm.storage.base import BaseStorage, StorageKey
import db


def _key(key: StorageKey) -> str:
    # Include all aiogram isolation fields to avoid collisions across chats/bots.
    return json.dumps({
        "bot_id": key.bot_id,
        "chat_id": key.chat_id,
        "user_id": key.user_id,
        "thread_id": key.thread_id,
        "business_connection_id": key.business_connection_id,
        "destiny": key.destiny,
    }, sort_keys=True, separators=(",", ":"))


class PostgresStorage(BaseStorage):
    """FSM state/data saqlanadi; process restartidan keyin ham qayta olinadi."""

    async def set_state(self, key: StorageKey, state=None) -> None:
        value = state.state if hasattr(state, "state") else state
        async with db.POOL.acquire() as conn:
            await conn.execute(
                """INSERT INTO fsm_storage(storage_key,state,data)
                   VALUES($1,$2,'{}'::jsonb)
                   ON CONFLICT(storage_key) DO UPDATE
                   SET state=EXCLUDED.state, updated_at=NOW()""",
                _key(key), value,
            )

    async def get_state(self, key: StorageKey):
        async with db.POOL.acquire() as conn:
            return await conn.fetchval(
                "SELECT state FROM fsm_storage WHERE storage_key=$1", _key(key)
            )

    async def set_data(self, key: StorageKey, data: dict) -> None:
        if not isinstance(data, dict):
            raise TypeError("FSM data dict bo‘lishi kerak")
        encoded = json.dumps(data, ensure_ascii=False)
        async with db.POOL.acquire() as conn:
            if not data:
                # FSMContext.clear() avval state=None, keyin data={} qiladi.
                # Bo‘sh va faol bo‘lmagan yozuvlarni DB da yig‘ib qo‘ymaymiz.
                await conn.execute(
                    "DELETE FROM fsm_storage WHERE storage_key=$1 AND state IS NULL",
                    _key(key),
                )
                await conn.execute(
                    "UPDATE fsm_storage SET data='{}'::jsonb,updated_at=NOW() WHERE storage_key=$1",
                    _key(key),
                )
                return
            await conn.execute(
                """INSERT INTO fsm_storage(storage_key,state,data)
                   VALUES($1,NULL,$2::jsonb)
                   ON CONFLICT(storage_key) DO UPDATE
                   SET data=EXCLUDED.data, updated_at=NOW()""",
                _key(key), encoded,
            )

    async def get_data(self, key: StorageKey) -> dict:
        async with db.POOL.acquire() as conn:
            value = await conn.fetchval(
                "SELECT data FROM fsm_storage WHERE storage_key=$1", _key(key)
            )
        if value is None:
            return {}
        if isinstance(value, str):
            value = json.loads(value)
        return dict(value)

    async def close(self) -> None:
        # DB pool bot.py tomonidan boshqariladi; bu yerda yopilmaydi.
        return None
