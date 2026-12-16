# Add your api code here
"""Ticket booking API."""
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from psycopg import OperationalError, errors
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from db import close_pool, log, open_pool, run_transaction, stats


@asynccontextmanager
async def lifespan(app):
    open_pool()
    yield
    close_pool()


app = FastAPI(title="Tickets", lifespan=lifespan)


@app.exception_handler(OperationalError)
def unavailable(request, exc):
    return JSONResponse({"detail": "database unavailable, retry with the same request_id"}, 503)


@app.get("/stats")
def get_stats():
    return dict(stats)


class NewEvent(BaseModel):
    name: str = Field(min_length=1)
    seats: int = Field(gt=0, le=10000)
    request_id: UUID = Field(default_factory=uuid4)


class NewBooking(BaseModel):
    customer: str = Field(min_length=1)
    seat_no: int | None = None  # None means next free seat
    request_id: UUID = Field(default_factory=uuid4)


def query(conn, sql, params=()):
    return conn.cursor(row_factory=dict_row).execute(sql, params)


def find_booking(conn, booking_id):
    return query(conn, "SELECT * FROM bookings WHERE id = %s", (booking_id,)).fetchone()


@app.get("/node")
def node():
    """Shows which database node served this request."""
    return run_transaction(
        lambda c: query(c, "SELECT crdb_internal.node_id() AS node_id").fetchone()
    )


@app.post("/events")
def create_event(body: NewEvent):
    def tx(conn):
        new = query(
            conn,
            "INSERT INTO events (id, name) VALUES (%s, %s) "
            "ON CONFLICT (id) DO NOTHING RETURNING id",
            (body.request_id, body.name),
        ).fetchone()
        if new:  # a repeated request skips this
            conn.execute(
                "INSERT INTO seats (event_id, seat_no) "
                "SELECT %s::UUID, generate_series(1, %s::INT)",
                (body.request_id, body.seats),
            )
        return {"event_id": body.request_id}

    return run_transaction(tx)


@app.get("/events/{event_id}/seats")
def available_seats(event_id: UUID):
    rows = run_transaction(
        lambda c: query(
            c,
            "SELECT seat_no FROM seats WHERE event_id = %s "
            "AND booking_id IS NULL ORDER BY seat_no",
            (event_id,),
        ).fetchall()
    )
    return {"available": [r["seat_no"] for r in rows]}


@app.post("/events/{event_id}/bookings")
def book(event_id: UUID, body: NewBooking):
    def tx(conn):
        old = find_booking(conn, body.request_id)
        if old:  # retry of a request that already committed
            same = (
                old["event_id"] == event_id
                and old["customer"] == body.customer
                and body.seat_no in (None, old["seat_no"])
            )
            if not same:
                raise HTTPException(409, "request_id already used")
            stats["idempotent_hits"] += 1
            log.info("idempotent hit request=%s", body.request_id)
            return old

        # lock the seat so competing writers queue on it
        sql = "SELECT seat_no FROM seats WHERE event_id = %s AND booking_id IS NULL"
        params = [event_id]
        if body.seat_no is not None:
            sql += " AND seat_no = %s"
            params.append(body.seat_no)
        seat = query(conn, sql + " ORDER BY seat_no LIMIT 1 FOR UPDATE", params).fetchone()
        if not seat:
            raise HTTPException(409, "seat not available")
        conn.execute(
            "UPDATE seats SET booking_id = %s WHERE event_id = %s AND seat_no = %s",
            (body.request_id, event_id, seat["seat_no"]),
        )

        return query(
            conn,
            "INSERT INTO bookings (id, event_id, seat_no, customer) "
            "VALUES (%s, %s, %s, %s) RETURNING *",
            (body.request_id, event_id, seat["seat_no"], body.customer),
        ).fetchone()

    try:
        return run_transaction(tx, tag=body.request_id)
    except errors.UniqueViolation:  # same request_id sent twice at once
        return run_transaction(tx, tag=body.request_id)


@app.get("/bookings/{booking_id}")
def get_booking(booking_id: UUID):
    row = run_transaction(lambda c: find_booking(c, booking_id))
    if not row:
        raise HTTPException(404, "booking not found")
    return row


@app.delete("/bookings/{booking_id}")
def cancel(booking_id: UUID):
    def tx(conn):
        row = find_booking(conn, booking_id)
        if not row:
            raise HTTPException(404, "booking not found")
        if row["cancelled_at"] is None:
            conn.execute("UPDATE bookings SET cancelled_at = now() WHERE id = %s", (booking_id,))
            conn.execute(
                "UPDATE seats SET booking_id = NULL "
                "WHERE event_id = %s AND seat_no = %s AND booking_id = %s",
                (row["event_id"], row["seat_no"], booking_id),
            )
        return find_booking(conn, booking_id)

    return run_transaction(tx)
