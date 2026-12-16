-- Add your schema here
CREATE TABLE IF NOT EXISTS events (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name       STRING NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- A seat is free when booking_id is NULL
CREATE TABLE IF NOT EXISTS seats (
  event_id   UUID NOT NULL REFERENCES events (id),
  seat_no    INT  NOT NULL CHECK (seat_no > 0),
  booking_id UUID,
  PRIMARY KEY (event_id, seat_no)
);

-- id is the client's request_id, which makes booking idempotent
CREATE TABLE IF NOT EXISTS bookings (
  id           UUID PRIMARY KEY,
  event_id     UUID NOT NULL,
  seat_no      INT  NOT NULL,
  customer     STRING NOT NULL,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  cancelled_at TIMESTAMPTZ,
  FOREIGN KEY (event_id, seat_no) REFERENCES seats (event_id, seat_no),
  INDEX (event_id, seat_no)
);
