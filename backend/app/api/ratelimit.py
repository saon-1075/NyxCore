"""Shared rate-limiter instance used across all routers."""
from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

# For a local desktop app every request comes from 127.0.0.1, so this is
# effectively a per-app throttle that prevents runaway UI loops.
limiter = Limiter(key_func=get_remote_address, default_limits=[])
