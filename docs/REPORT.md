# Distributed Ticket Booking System
Distributed Database Systems, Fall 2026. Dr. Hatem. TAs: Eng Zeina Sherif, Aly Sewelam.
**Team:**
- Rana Mohamed Hassan (23012097)
- Kerillos Fayez Shafiq Khalil (23012103)
- Mahmoud Ahmed Mahmoud (23011508)
- Abdullah Ahmed Nabil (23011353)
- Omar Kamal Mohamed (23011381)

## 1. Architecture
Client → FastAPI (psycopg 3 pool) → HAProxy (round-robin, readiness checks) → roach1, roach2, roach3.
Three nodes because Raft needs a majority: with 3 replicas, one node can fail.

## 2. ERD
```mermaid
erDiagram
    EVENTS ||--o{ SEATS : has
    SEATS ||--o{ BOOKINGS : "booked over time"
    EVENTS { uuid id PK
             string name
             timestamptz created_at }
    SEATS { uuid event_id PK, FK
            int seat_no PK
            uuid booking_id "NULL when free" }
    BOOKINGS { uuid id PK "client request_id"
               uuid event_id FK
               int seat_no FK
               string customer
               timestamptz created_at
               timestamptz cancelled_at }
```

## 3. Distribution choices
UUID keys avoid a sequential-ID hotspot. Seats are keyed by (event_id, seat_no), so one event's seats are stored together. The trade-off is that a very popular event can still be a hotspot. Tables are split and scattered to spread leaseholders.

## 4. Failure handling
- Serializable isolation; 40001 and connection errors rerun the whole transaction with exponential backoff and jitter.
- The booking ID is the client's request_id, written in the same transaction as the seat. A resend returns the original booking.
- SELECT ... FOR UPDATE makes writers queue on a seat.
- The pool discards dead connections; HAProxy removes unready nodes and closes their sessions.

## 5. Results
| Test | Expected | Observed |
|---|---|---|
| Forced retry | n=2, at least one 40001 | n=2, one 40001 retry |
| 110 requests, 20 seats | 20 bookings, 0 duplicates | 20 bookings, 0 duplicates, 8 retries, 8 idempotent hits |
| Node stopped mid-traffic | 0 lost, 0 failed | 250 acknowledged, 0 lost, 0 failed, 0 duplicate seats |
| Node killed mid-traffic | 0 lost, 0 failed | 2,786 acknowledged, 0 lost, 0 failed, 0 duplicate seats |
| Node utilization | traffic on all 3 nodes | node 1: 1,062, node 2: 1,114, node 3: 610 |

The utilization figures come from the node-kill run. While `roach2` was down, the remaining two nodes still formed a Raft majority, so bookings could continue.

Screenshots to be added.

## 6. Limitations
No authentication or TLS; one API process and one HAProxy (both single points of failure).
