
CREATE TABLE clients_import (
    row_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name text,
    email text,
    phone text,
    birth_date text,
    status varchar(10) NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'imported', 'error')),
    error_message text
);

CREATE
OR REPLACE FUNCTION fn_import_clients() RETURNS TABLE (imported integer, failed integer) LANGUAGE plpgsql AS $$ DECLARE r record;

v_ok integer := 0;

v_bad integer := 0;

BEGIN FOR r IN
SELECT
    *
FROM
    clients_import
WHERE
    status = 'new'
ORDER BY
    row_id LOOP BEGIN PERFORM fn_register_client(
        trim(r.full_name),
        lower(trim(r.email)),
        regexp_replace(trim(r.phone), '[\s()-]', '', 'g'),
        trim(r.birth_date) :: date
    );

UPDATE
    clients_import
SET
    status = 'imported',
    error_message = NULL
WHERE
    row_id = r.row_id;

v_ok := v_ok + 1;

EXCEPTION
WHEN OTHERS THEN
UPDATE
    clients_import
SET
    status = 'error',
    error_message = SQLERRM
WHERE
    row_id = r.row_id;

v_bad := v_bad + 1;

END;

END LOOP;

imported := v_ok;

failed := v_bad;

RETURN NEXT;

END $$;