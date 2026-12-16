"""Continuous bookings. Stop a node while this runs.
Usage: python tests/chaos_failover.py [seconds] [workers]"""
import os, sys, threading, time, uuid
from collections import Counter

import requests

API = os.getenv("API", "http://localhost:8000")
SECONDS = int(sys.argv[1]) if len(sys.argv) > 1 else 90
WORKERS = int(sys.argv[2]) if len(sys.argv) > 2 else 3

event = requests.post(f"{API}/events", json={"name": "chaos", "seats": 10000}).json()["event_id"]
acked, nodes, failures = {}, Counter(), []
end = time.time() + SECONDS


def worker(w):
    while time.time() < end:
        rid, start = str(uuid.uuid4()), time.time()
        for attempt in range(5):  # same request_id on every resend
            try:
                r = requests.post(f"{API}/events/{event}/bookings",
                                  json={"customer": f"w{w}", "request_id": rid}, timeout=60)
                r.raise_for_status()
                acked[rid] = r.json()["seat_no"]
                node = requests.get(f"{API}/node", timeout=60).json()["node_id"]
                nodes[node] += 1
                print(f"{time.strftime('%H:%M:%S')} OK seat={acked[rid]} node={node} {time.time() - start:.2f}s", flush=True)
                break
            except (requests.RequestException, KeyError) as e:
                print(f"{time.strftime('%H:%M:%S')} resend {attempt + 1}: {e}", flush=True)
                time.sleep(1)
        else:
            failures.append(rid)
        time.sleep(1)


threads = [threading.Thread(target=worker, args=(i,)) for i in range(WORKERS)]
for t in threads: t.start()
for t in threads: t.join()

lost = [r for r, seat in acked.items()
        if requests.get(f"{API}/bookings/{r}", timeout=60).json().get("seat_no") != seat]
print(f"acked={len(acked)} failed={len(failures)} lost={len(lost)} "
      f"duplicate_seats={len(acked) - len(set(acked.values()))} per_node={dict(nodes)}")
