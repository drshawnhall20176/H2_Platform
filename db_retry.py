"""
db_retry.py -- run a scheduled job once more when the database connection drops mid-run (Nov 29).

Audit, Nov 29: 3 capture-closing-lines runs and 1 settle-results run failed overnight with "SSL connection has been
closed unexpectedly" (the hosted Postgres drops idle or long connections now and then). Both jobs are safe to repeat
-- they re-read and overwrite what they write -- so a dropped connection gets a short pause and one fresh attempt
instead of a lost run. Any other error is raised as before.
"""
from __future__ import annotations

import time
from typing import Callable

DROPPED = ("SSL connection has been closed", "server closed the connection", "connection already closed",
           "could not receive data from server", "terminating connection", "Connection reset by peer")


def is_dropped(exc: BaseException) -> bool:
    return type(exc).__name__ in ("OperationalError", "InterfaceError") and any(m in str(exc) for m in DROPPED)


def run(main: Callable[[], int], tries: int = 2, pause: float = 20.0, sleep: Callable = time.sleep) -> int:
    for i in range(tries):
        try:
            return main()
        except Exception as exc:                                # noqa: BLE001
            if i == tries - 1 or not is_dropped(exc):
                raise
            print(f"[db_retry] the database connection dropped ({str(exc).splitlines()[0][:80]}); "
                  f"trying again in {pause:.0f}s", flush=True)
            _reset_pools()
            sleep(pause)
    return 1


def _reset_pools() -> None:
    """Forget pooled connections so the next attempt opens fresh ones."""
    try:
        import betlog as B
        pool = getattr(B, "_PG_POOL", None)
        if isinstance(pool, list):
            pool.clear()
    except Exception:                                           # noqa: BLE001
        pass
