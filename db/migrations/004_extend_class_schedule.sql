CREATE OR REPLACE PROCEDURE extend_class_schedule(
    p_days_ahead integer DEFAULT 90
)
LANGUAGE plpgsql
AS $$
DECLARE
    v record;
BEGIN
    IF p_days_ahead < 1 OR p_days_ahead > 365 THEN
        RAISE EXCEPTION 'Период должен быть от 1 до 365 дней';
    END IF;

    -- Не допускаем одновременного продления несколькими процессами.
    PERFORM pg_advisory_xact_lock(726184203);

    FOR v IN
        SELECT
            ct.class_type_id,
            tr.trainer_id,
            h.hall_id,
            tm.starts_at,
            tm.starts_at + make_interval(mins => ct.duration_min) AS ends_at,
            LEAST(
                h.capacity,
                10 + 5 * ((((d.day_no + sl.s + h.hall_id) % 3) + 3) % 3)
            ) AS capacity
        FROM generate_series(0, p_days_ahead) AS d(day_no)
        CROSS JOIN generate_series(0, 6) AS sl(s)
        CROSS JOIN halls h
        JOIN trainers tr
            ON tr.trainer_id =
                ((((d.day_no + sl.s + h.hall_id) % 8) + 8) % 8) + 1
        JOIN class_types ct
            ON ct.class_type_id =
                CASE
                    WHEN abs(d.day_no + sl.s) % 2 = 0
                        THEN ((tr.trainer_id - 1) % 6) + 1
                    ELSE (tr.trainer_id % 6) + 1
                END
        CROSS JOIN LATERAL (
            SELECT (
                (current_date + d.day_no)
                + make_interval(hours => 8 + 2 * sl.s)
            )::timestamptz AS starts_at
        ) tm
        ORDER BY tm.starts_at, h.hall_id
    LOOP
        -- Не создаём занятия на уже прошедшее время.
        IF v.starts_at <= now() THEN
            CONTINUE;
        END IF;

        -- Проверяем, свободны ли зал и тренер.
        IF NOT EXISTS (
            SELECT 1
            FROM classes c
            WHERE
                (
                    c.hall_id = v.hall_id
                    OR c.trainer_id = v.trainer_id
                )
                AND tstzrange(c.starts_at, c.ends_at)
                    && tstzrange(v.starts_at, v.ends_at)
        ) THEN
            INSERT INTO classes (
                class_type_id,
                trainer_id,
                hall_id,
                starts_at,
                ends_at,
                capacity
            )
            VALUES (
                v.class_type_id,
                v.trainer_id,
                v.hall_id,
                v.starts_at,
                v.ends_at,
                v.capacity
            );
        END IF;
    END LOOP;
END;
$$;
