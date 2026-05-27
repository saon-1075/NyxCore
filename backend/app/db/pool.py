"""
asyncpg connection-pool singleton.

Usage
-----
At startup (lifespan):
    await create_pool(dsn)

In store methods:
    pool = get_pool()
    async with pool.acquire() as conn:
        await conn.execute(...)

At shutdown:
    await close_pool()
"""
from __future__ import annotations

import asyncpg

_pool: asyncpg.Pool | None = None


async def create_pool(dsn: str, *, min_size: int = 2, max_size: int = 10) -> asyncpg.Pool:
    """Create the module-level pool.  Call once at startup."""
    global _pool
    _pool = await asyncpg.create_pool(dsn, min_size=min_size, max_size=max_size)
    return _pool


async def close_pool() -> None:
    """Gracefully close the pool.  Call at shutdown."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


def get_pool() -> asyncpg.Pool:
    """Return the active pool.  Raises RuntimeError if not yet created."""
    if _pool is None:
        raise RuntimeError("DB pool not initialised — call create_pool() first")
    return _pool
