
CREATE
OR REPLACE FUNCTION fn_audit() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ DECLARE v_old jsonb;

v_new jsonb;

BEGIN IF TG_OP <> 'INSERT' THEN v_old := to_jsonb(OLD);

END IF;

IF TG_OP <> 'DELETE' THEN v_new := to_jsonb(NEW);

END IF;

INSERT INTO
    audit_log (
        table_name,
        operation,
        record_id,
        changed_by,
        old_data,
        new_data
    )
VALUES
    (
        TG_TABLE_NAME,
        left(TG_OP, 1),
        COALESCE(v_new, v_old) ->> TG_ARGV [0],
        session_user,
        v_old,
        v_new
    );

RETURN NULL;

END $$;

CREATE TRIGGER trg_audit_clients
AFTER
INSERT
    OR
UPDATE
    OR DELETE ON clients FOR EACH ROW EXECUTE FUNCTION fn_audit('client_id');

CREATE TRIGGER trg_audit_memberships
AFTER
INSERT
    OR
UPDATE
    OR DELETE ON memberships FOR EACH ROW EXECUTE FUNCTION fn_audit('membership_id');

CREATE TRIGGER trg_audit_bookings
AFTER
INSERT
    OR
UPDATE
    OR DELETE ON bookings FOR EACH ROW EXECUTE FUNCTION fn_audit('booking_id');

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

CREATE TRIGGER trg_bookings_check BEFORE
INSERT
    OR
UPDATE
    OF status,
    class_id,
    client_id ON bookings FOR EACH ROW EXECUTE FUNCTION fn_check_booking();

CREATE
OR REPLACE FUNCTION fn_check_class() RETURNS trigger LANGUAGE plpgsql AS $$ DECLARE v_hall_capacity integer;

v_taken integer;

BEGIN IF NOT EXISTS (
    SELECT
        1
    FROM
        trainer_class_types
    WHERE
        trainer_id = NEW.trainer_id
        AND class_type_id = NEW.class_type_id
) THEN RAISE EXCEPTION 'Тренер % не ведёт занятия выбранного вида',
NEW.trainer_id;

END IF;

SELECT
    capacity INTO v_hall_capacity
FROM
    halls
WHERE
    hall_id = NEW.hall_id;

IF NEW.capacity > v_hall_capacity THEN RAISE EXCEPTION 'Вместимость занятия (%) больше вместимости зала (%)',
NEW.capacity,
v_hall_capacity;

END IF;

IF TG_OP = 'UPDATE' THEN
SELECT
    count(*) INTO v_taken
FROM
    bookings
WHERE
    class_id = NEW.class_id
    AND status <> 'cancelled';

IF v_taken > 0
AND (
    NEW.starts_at <> OLD.starts_at
    OR NEW.ends_at <> OLD.ends_at
    OR NEW.class_type_id <> OLD.class_type_id
) THEN RAISE EXCEPTION 'Нельзя менять время или вид занятия, на которое уже есть записи; отмените занятие';

END IF;

IF NEW.capacity < v_taken THEN RAISE EXCEPTION 'Нельзя уменьшить вместимость до %: уже есть % записей',
NEW.capacity,
v_taken;

END IF;

END IF;

RETURN NEW;

END $$;

CREATE TRIGGER trg_classes_check BEFORE
INSERT
    OR
UPDATE
    ON classes FOR EACH ROW EXECUTE FUNCTION fn_check_class();

CREATE
OR REPLACE FUNCTION fn_active_membership(p_client integer, p_date date) RETURNS integer LANGUAGE sql STABLE AS $$
SELECT
    membership_id
FROM
    memberships
WHERE
    client_id = p_client
    AND p_date BETWEEN start_date
    AND end_date $$;

CREATE
OR REPLACE FUNCTION fn_membership_used(p_membership integer) RETURNS integer LANGUAGE sql STABLE AS $$
SELECT
    count(*) :: integer
FROM
    bookings
WHERE
    membership_id = p_membership
    AND status <> 'cancelled' $$;

CREATE
OR REPLACE FUNCTION fn_register_client(
    p_full_name text,
    p_email text,
    p_phone text,
    p_birth_date date,
    p_emergency text DEFAULT NULL
) RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ DECLARE v_id integer;

BEGIN IF p_birth_date > current_date THEN RAISE EXCEPTION 'Дата рождения не может быть в будущем';

END IF;

INSERT INTO
    clients (full_name, email, phone)
VALUES
    (trim(p_full_name), lower(trim(p_email)), p_phone) RETURNING client_id INTO v_id;

INSERT INTO
    client_profiles (client_id, birth_date, emergency_contact)
VALUES
    (v_id, p_birth_date, p_emergency);

RETURN v_id;

END $$;

CREATE
OR REPLACE FUNCTION fn_buy_membership(
    p_client integer,
    p_type integer,
    p_start date,
    p_method text
) RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ DECLARE v_type membership_types % ROWTYPE;

v_start date := COALESCE(p_start, current_date);

v_id integer;

BEGIN IF NOT EXISTS (
    SELECT
        1
    FROM
        clients
    WHERE
        client_id = p_client
) THEN RAISE EXCEPTION 'Клиент % не найден',
p_client USING ERRCODE = 'no_data_found';

END IF;

SELECT
    * INTO v_type
FROM
    membership_types
WHERE
    type_id = p_type;

IF NOT FOUND THEN RAISE EXCEPTION 'Вид абонемента % не найден',
p_type USING ERRCODE = 'no_data_found';

END IF;

IF v_start < current_date THEN RAISE EXCEPTION 'Дата начала абонемента не может быть в прошлом';

END IF;

BEGIN
INSERT INTO
    memberships (client_id, type_id, start_date, end_date)
VALUES
    (
        p_client,
        p_type,
        v_start,
        v_start + v_type.duration_days - 1
    ) RETURNING membership_id INTO v_id;

EXCEPTION
WHEN exclusion_violation THEN RAISE EXCEPTION 'У клиента уже есть абонемент, пересекающийся по датам';

END;

INSERT INTO
    payments (membership_id, amount, method)
VALUES
    (v_id, v_type.price, p_method);

RETURN v_id;

END $$;

CREATE
OR REPLACE FUNCTION fn_book_class(p_client integer, p_class integer) RETURNS integer LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ DECLARE v_class classes % ROWTYPE;

v_mem integer;

v_limit integer;

v_id integer;

BEGIN IF NOT EXISTS (
    SELECT
        1
    FROM
        clients
    WHERE
        client_id = p_client
) THEN RAISE EXCEPTION 'Клиент % не найден',
p_client USING ERRCODE = 'no_data_found';

END IF;

SELECT
    * INTO v_class
FROM
    classes
WHERE
    class_id = p_class;

IF NOT FOUND THEN RAISE EXCEPTION 'Занятие % не найдено',
p_class USING ERRCODE = 'no_data_found';

END IF;

IF v_class.starts_at <= now() THEN RAISE EXCEPTION 'Занятие уже началось или прошло';

END IF;

v_mem := fn_active_membership(p_client, v_class.starts_at :: date);

IF v_mem IS NULL THEN RAISE EXCEPTION 'У клиента нет действующего абонемента на дату занятия';

END IF;

PERFORM 1
FROM
    memberships
WHERE
    membership_id = v_mem FOR
UPDATE
;

IF EXISTS (
    SELECT
        1
    FROM
        bookings
    WHERE
        client_id = p_client
        AND class_id = p_class
        AND status <> 'cancelled'
) THEN RAISE EXCEPTION 'Клиент уже записан на это занятие';

END IF;

SELECT
    t.visits_limit INTO v_limit
FROM
    memberships m
    JOIN membership_types t ON t.type_id = m.type_id
WHERE
    m.membership_id = v_mem;

IF v_limit IS NOT NULL
AND fn_membership_used(v_mem) >= v_limit THEN RAISE EXCEPTION 'Лимит занятий по абонементу исчерпан';

END IF;

INSERT INTO
    bookings (client_id, class_id, membership_id, status)
VALUES
    (p_client, p_class, v_mem, 'booked') ON CONFLICT (client_id, class_id) DO
UPDATE
SET
    status = 'booked',
    membership_id = EXCLUDED.membership_id,
    booked_at = now() RETURNING booking_id INTO v_id;

RETURN v_id;

END $$;

CREATE
OR REPLACE FUNCTION fn_cancel_booking(p_booking integer) RETURNS void LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ DECLARE v_status text;

v_start timestamptz;

BEGIN
SELECT
    b.status,
    c.starts_at INTO v_status,
    v_start
FROM
    bookings b
    JOIN classes c ON c.class_id = b.class_id
WHERE
    b.booking_id = p_booking FOR
UPDATE
    OF b;

IF NOT FOUND THEN RAISE EXCEPTION 'Запись % не найдена',
p_booking USING ERRCODE = 'no_data_found';

END IF;

IF v_status <> 'booked' THEN RAISE EXCEPTION 'Отменить можно только активную запись (сейчас статус: %)',
v_status;

END IF;

IF v_start <= now() THEN RAISE EXCEPTION 'Занятие уже началось, отмена невозможна';

END IF;

UPDATE
    bookings
SET
    status = 'cancelled'
WHERE
    booking_id = p_booking;

END $$;

CREATE
OR REPLACE FUNCTION fn_mark_booking(p_booking integer, p_status text) RETURNS void LANGUAGE plpgsql SECURITY DEFINER
SET
    search_path = public AS $$ DECLARE v_status text;

v_start timestamptz;

BEGIN IF p_status NOT IN ('attended', 'missed') THEN RAISE EXCEPTION 'Допустимые статусы отметки: attended, missed';

END IF;

SELECT
    b.status,
    c.starts_at INTO v_status,
    v_start
FROM
    bookings b
    JOIN classes c ON c.class_id = b.class_id
WHERE
    b.booking_id = p_booking FOR
UPDATE
    OF b;

IF NOT FOUND THEN RAISE EXCEPTION 'Запись % не найдена',
p_booking USING ERRCODE = 'no_data_found';

END IF;

IF v_status <> 'booked' THEN RAISE EXCEPTION 'Отметить можно только активную запись (сейчас статус: %)',
v_status;

END IF;

IF v_start > now() THEN RAISE EXCEPTION 'Отметить посещение можно только после начала занятия';

END IF;

UPDATE
    bookings
SET
    status = p_status
WHERE
    booking_id = p_booking;

END $$;