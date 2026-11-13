CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE clients (
    client_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name varchar(100) NOT NULL CHECK (length(trim(full_name)) >= 3),
    email varchar(100) NOT NULL UNIQUE CHECK (email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    phone varchar(20) NOT NULL UNIQUE CHECK (phone ~ '^\+?[0-9]{10,15}$'),
    registered_at date NOT NULL DEFAULT current_date
);

CREATE TABLE client_profiles (
    client_id integer PRIMARY KEY REFERENCES clients (client_id) ON DELETE CASCADE ON UPDATE CASCADE,
    birth_date date NOT NULL CHECK (birth_date >= DATE '1900-01-01'),
    emergency_contact varchar(100),
    health_notes text
);

CREATE TABLE membership_types (
    type_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(60) NOT NULL UNIQUE,
    duration_days integer NOT NULL CHECK (duration_days > 0),
    price numeric(10, 2) NOT NULL CHECK (price > 0),
    visits_limit integer CHECK (
        visits_limit IS NULL
        OR visits_limit > 0
    )
);

CREATE TABLE memberships (
    membership_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id integer NOT NULL REFERENCES clients (client_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    type_id integer NOT NULL REFERENCES membership_types (type_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    start_date date NOT NULL,
    end_date date NOT NULL,
    CONSTRAINT memberships_dates_check CHECK (end_date >= start_date),
    CONSTRAINT memberships_no_overlap EXCLUDE USING gist (
        client_id WITH =,
        daterange(start_date, end_date, '[]') WITH &&
    )
);

CREATE TABLE payments (
    payment_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    membership_id integer NOT NULL UNIQUE REFERENCES memberships (membership_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    amount numeric(10, 2) NOT NULL CHECK (amount > 0),
    method varchar(20) NOT NULL CHECK (method IN ('card', 'cash', 'transfer')),
    paid_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE trainers (
    trainer_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name varchar(100) NOT NULL CHECK (length(trim(full_name)) >= 3),
    phone varchar(20) NOT NULL UNIQUE CHECK (phone ~ '^\+?[0-9]{10,15}$'),
    hired_at date NOT NULL DEFAULT current_date
);

CREATE TABLE class_types (
    class_type_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(60) NOT NULL UNIQUE,
    duration_min integer NOT NULL CHECK (
        duration_min BETWEEN 15
        AND 180
    )
);

CREATE TABLE trainer_class_types (
    trainer_id integer NOT NULL REFERENCES trainers (trainer_id) ON DELETE CASCADE ON UPDATE CASCADE,
    class_type_id integer NOT NULL REFERENCES class_types (class_type_id) ON DELETE CASCADE ON UPDATE CASCADE,
    PRIMARY KEY (trainer_id, class_type_id)
);

CREATE TABLE halls (
    hall_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name varchar(60) NOT NULL UNIQUE,
    capacity integer NOT NULL CHECK (capacity > 0)
);

CREATE TABLE classes (
    class_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    class_type_id integer NOT NULL REFERENCES class_types (class_type_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    trainer_id integer NOT NULL REFERENCES trainers (trainer_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    hall_id integer NOT NULL REFERENCES halls (hall_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    starts_at timestamptz NOT NULL,
    ends_at timestamptz NOT NULL,
    capacity integer NOT NULL CHECK (capacity > 0),
    CONSTRAINT classes_time_check CHECK (ends_at > starts_at),
    CONSTRAINT classes_hall_no_overlap EXCLUDE USING gist (
        hall_id WITH =,
        tstzrange(starts_at, ends_at) WITH &&
    ),
    CONSTRAINT classes_trainer_no_overlap EXCLUDE USING gist (
        trainer_id WITH =,
        tstzrange(starts_at, ends_at) WITH &&
    )
);

CREATE TABLE bookings (
    booking_id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    client_id integer NOT NULL REFERENCES clients (client_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    class_id integer NOT NULL REFERENCES classes (class_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    membership_id integer NOT NULL REFERENCES memberships (membership_id) ON DELETE RESTRICT ON UPDATE CASCADE,
    status varchar(10) NOT NULL DEFAULT 'booked' CHECK (
        status IN ('booked', 'attended', 'missed', 'cancelled')
    ),
    booked_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT bookings_client_class_unique UNIQUE (client_id, class_id)
);

CREATE INDEX idx_bookings_class ON bookings (class_id);

CREATE INDEX idx_bookings_membership ON bookings (membership_id);

CREATE TABLE audit_log (
    audit_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_name text NOT NULL,
    operation char(1) NOT NULL CHECK (operation IN ('I', 'U', 'D')),
    record_id text NOT NULL,
    changed_at timestamptz NOT NULL DEFAULT now(),
    changed_by text NOT NULL DEFAULT session_user,
    old_data jsonb,
    new_data jsonb
);

CREATE INDEX idx_audit_table_time ON audit_log (table_name, changed_at);