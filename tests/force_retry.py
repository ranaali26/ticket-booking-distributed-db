"""Force a real 40001: two transactions read the same row, then both write it."""
import sys, threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "app"))
from db import close_pool, open_pool, run_transaction, stats

open_pool()
run_transaction(lambda c: c.execute("CREATE TABLE IF NOT EXISTS retry_demo (id INT PRIMARY KEY, n INT)"))
run_transaction(lambda c: c.execute("UPSERT INTO retry_demo VALUES (1, 0)"))
barrier = threading.Barrier(2)


def worker():
    first = True

    def increment(conn):
        nonlocal first
        n = conn.execute("SELECT n FROM retry_demo WHERE id = 1").fetchone()[0]
        if first:
            first = False
            barrier.wait(timeout=10)
        conn.execute("UPDATE retry_demo SET n = %s WHERE id = 1", (n + 1,))

    run_transaction(increment, tag="force-retry")


threads = [threading.Thread(target=worker) for _ in range(2)]
for t in threads: t.start()
for t in threads: t.join()
n = run_transaction(lambda c: c.execute("SELECT n FROM retry_demo WHERE id = 1").fetchone()[0])
print(f"n={n} (expected 2), stats={dict(stats)}")
assert n == 2 and stats["serialization_retries"] >= 1
close_pool()
