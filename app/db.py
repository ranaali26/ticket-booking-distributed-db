"""Connection pool (through HAProxy) and transaction retry helper."""
import logging
import os
import random
import time
from collections import Counter

import psycopg
from psycopg_pool import ConnectionPool

DSN = os.getenv(
    "DATABASE_URL",
    "postgresql://root@localhost:26257/defaultdb?sslmode=disable&connect_timeout=3",
)

pool = ConnectionPool(
    DSN,
    min_size=6,  # round-robin spreads these over all three nodes
    max_size=20,
    max_lifetime=60,  # lets a recovered node get connections again
    check=ConnectionPool.check_connection,  # drop dead connections
    open=False,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(threadName)s] %(message)s")
log = logging.getLogger("tickets")
stats = Counter()  # exposed at GET /stats

# OperationalError also covers serialization failures (40001),
# ambiguous commits (40003) and pool timeouts.
RETRYABLE = (psycopg.OperationalError, psycopg.InterfaceError)


def open_pool():
    pool.open(wait=True, timeout=30)


def close_pool():
    pool.close()


def run_transaction(fn, max_retries=15, base_delay=0.05, max_delay=2.0, tag="-"):
    """Run fn(conn) in a transaction. fn must be safe to run more than once."""
    attempt = 0
    while True:
        try:
            with pool.connection() as conn:
                with conn.transaction():
                    return fn(conn)
        except RETRYABLE as e:
            attempt += 1
            if attempt > max_retries:
                log.error("gave up request=%s: %s", tag, e)
                raise
            delay = min(max_delay, base_delay * (2 ** attempt))
            delay = delay / 2 + random.uniform(0, delay / 2)  # jitter
            code = getattr(e, "sqlstate", None)
            stats["serialization_retries" if code == "40001" else "connection_retries"] += 1
            log.warning("retry %d/%d request=%s sqlstate=%s %s sleep=%.3fs",
                        attempt, max_retries, tag, code, type(e).__name__, delay)
            time.sleep(delay)
