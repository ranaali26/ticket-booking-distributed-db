-- add insertions for your sample data here
INSERT INTO events (id, name)
VALUES ('11111111-1111-1111-1111-111111111111', 'Demo Concert')
ON CONFLICT (id) DO NOTHING;

INSERT INTO seats (event_id, seat_no)
SELECT '11111111-1111-1111-1111-111111111111', generate_series(1, 50)
ON CONFLICT (event_id, seat_no) DO NOTHING;
