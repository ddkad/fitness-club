BEGIN;

ALTER TABLE
    classes
ADD
    COLUMN status varchar(10) NOT NULL DEFAULT 'scheduled';

ALTER TABLE
    classes
ADD
    CONSTRAINT classes_status_check CHECK (status IN ('scheduled', 'cancelled'));

CREATE
OR REPLACE FUNCTION fn_check_booking() RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE v_class classes % ROWTYPE;

v_taken integer;

BEGIN IF NEW.status = 'cancelled' THEN RETURN NEW;

END IF;

IF TG_OP = 'UPDATE' THEN IF OLD.status <> 'cancelled'
AND OLD.class_id = NEW.class_id
AND OLD.client_id = NEW.client_id THEN RETURN NEW;

END IF;

END IF;

SELECT
    * INTO v_class
FROM
    classes
WHERE
    class_id = NEW.class_id FOR
UPDATE
;

IF v_class.status = 'cancelled' THEN RAISE EXCEPTION 'Занятие % отменено',
NEW.class_id;

END IF;

SELECT
    count(*) INTO v_taken
FROM
    bookings
WHERE
    class_id = NEW.class_id
    AND status <> 'cancelled'
    AND booking_id IS DISTINCT
FROM
    NEW.booking_id;

IF v_taken >= v_class.capacity THEN RAISE EXCEPTION 'На занятие % нет свободных мест',
NEW.class_id;

END IF;

IF EXISTS (
    SELECT
        1
    FROM
        bookings b
        JOIN classes c ON c.class_id = b.class_id
    WHERE
        b.client_id = NEW.client_id
        AND b.status <> 'cancelled'
        AND b.booking_id IS DISTINCT
    FROM
        NEW.booking_id
        AND tstzrange(c.starts_at, c.ends_at) && tstzrange(v_class.starts_at, v_class.ends_at)
) THEN RAISE EXCEPTION 'У клиента % уже есть занятие в это время',
NEW.client_id;

END IF;

RETURN NEW;

END $$;

CREATE
OR REPLACE FUNCTION fn_cancel_class(p_class integer) RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ DECLARE v_status text;

v_start timestamptz;

v_cnt integer;

BEGIN
SELECT
    status,
    starts_at INTO v_status,
    v_start
FROM
    classes
WHERE
    class_id = p_class FOR
UPDATE
;

IF NOT FOUND THEN RAISE EXCEPTION 'Занятие % не найдено',
p_class USING ERRCODE = 'no_data_found';

END IF;

IF v_status = 'cancelled' THEN RAISE EXCEPTION 'Занятие уже отменено';

END IF;

IF v_start <= now() THEN RAISE EXCEPTION 'Нельзя отменить прошедшее или начавшееся занятие';

END IF;

UPDATE
    classes
SET
    status = 'cancelled'
WHERE
    class_id = p_class;

UPDATE
    bookings
SET
    status = 'cancelled'
WHERE
    class_id = p_class
    AND status = 'booked';

GET DIAGNOSTICS v_cnt = ROW_COUNT;

RETURN v_cnt;

END $$;

ALTER TABLE
    classes DROP CONSTRAINT classes_hall_no_overlap,
    DROP CONSTRAINT classes_trainer_no_overlap;

ALTER TABLE
    classes
ADD
    CONSTRAINT classes_hall_no_overlap EXCLUDE USING gist (
        hall_id WITH =,
        tstzrange(starts_at, ends_at) WITH &&
    )
WHERE
    (status <> 'cancelled'),
ADD
    CONSTRAINT classes_trainer_no_overlap EXCLUDE USING gist (
        trainer_id WITH =,
        tstzrange(starts_at, ends_at) WITH &&
    )
WHERE
    (status <> 'cancelled');

COMMIT;