"""100 booking requests (plus 10 duplicates) race for 20 seats."""
import os, uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import psycopg
import requests

API = os.getenv("API", "http://localhost:8000")
DSN = os.getenv("DATABASE_URL", "postgresql://root@localhost:26257/defaultdb?sslmode=disable")

event = requests.post(f"{API}/events", json={"name": "stress", "seats": 20}).json()["event_id"]
ids = [str(uuid.uuid4()) for _ in range(100)]
jobs = list(enumerate(ids)) + list(enumerate(ids[:10]))
jobs.sort()  # each duplicate runs next to its original


def book(job):
    i, rid = job
    r = requests.post(f"{API}/events/{event}/bookings",
                      json={"customer": f"user_{i}", "request_id": rid}, timeout=120)
    return rid, r.status_code, r.json()


with ThreadPoolExecutor(max_workers=50) as ex:
    results = list(ex.map(book, jobs))

print("status codes:", Counter(code for _, code, _ in results))
print("server stats:", requests.get(f"{API}/stats").json())

with psycopg.connect(DSN) as conn:
    total, distinct = conn.execute(
        "SELECT count(*), count(DISTINCT seat_no) FROM bookings "
        "WHERE event_id = %s AND cancelled_at IS NULL", (event,)).fetchone()

won = {}
for rid, code, body in results:
    if code == 200:
        won.setdefault(rid, set()).add(body["seat_no"])

assert all(code in (200, 409) for _, code, _ in results), "unexpected errors"
assert total == distinct == 20, (total, distinct)
assert len(won) == 20 and all(len(s) == 1 for s in won.values())
print("PASS: 20 bookings, 20 distinct seats, no duplicates")
