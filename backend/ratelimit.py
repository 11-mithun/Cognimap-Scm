import os
from slowapi import Limiter
from slowapi.util import get_remote_address
from config import get_settings

_s = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=[_s.rate_default], enabled=_s.rate_enabled and os.environ.get("RATE_ENABLED", "true") != "false")
AUTH, COPILOT = _s.rate_auth, _s.rate_copilot
