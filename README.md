# Distributed Ticket Booking (CockroachDB v23.1)

3 CockroachDB nodes, HAProxy, and a FastAPI app using psycopg 3.

## Start
    docker compose up -d
    docker compose exec -T roach1 ./cockroach sql --insecure < db/schema.sql
    docker compose exec -T roach1 ./cockroach sql --insecure < db/seed.sql
    docker compose exec -T roach1 ./cockroach sql --insecure < db/split.sql
    pip install -r app/requirements.txt
    uvicorn api:app --app-dir app

PowerShell: use `Get-Content db/schema.sql | docker compose exec -T roach1 ./cockroach sql --insecure`.

API docs: http://localhost:8000/docs, DB Console: http://localhost:8081, HAProxy: http://localhost:8404

## Tests (second terminal)
    python tests/force_retry.py
    python tests/stress_concurrency.py
    python tests/chaos_failover.py 90 3

During the chaos test run `docker compose stop roach2`, wait 30s, then `docker compose start roach2`.
For the load screenshots: `python tests/chaos_failover.py 120 30`.

`--insecure` is for local coursework only.
