#!/bin/bash
set -euo pipefail

DB="$1"
CLIENTS="${2:-0}"
BEFORE="${3:-40}"
AFTER="${4:-14}"

export PGUSER="${POSTGRES_USER:-postgres}"
DIR="$(cd "$(dirname "$0")" && pwd)"
PSQL="psql -X -q -v ON_ERROR_STOP=1"

# Создает роль в БД и назначаем пароль ему
$PSQL -d postgres -v app_user="$APP_DB_USER" -v app_pwd="$APP_DB_PASSWORD" <<'SQL'
SELECT format(
    'CREATE ROLE %I LOGIN PASSWORD %L',
    :'app_user',
    :'app_pwd'
)
WHERE NOT EXISTS (
    SELECT 1
    FROM pg_roles
    WHERE rolname = :'app_user'
)
\gexec

SELECT format(
    'ALTER ROLE %I WITH LOGIN PASSWORD %L',
    :'app_user',
    :'app_pwd'
)
\gexec
SQL

exists=$(psql -X -tA -d postgres -c "SELECT 1 FROM pg_database WHERE datname = '$DB'")
if [ "$exists" != "1" ]; then
    createdb "$DB"
fi

$PSQL -d postgres -c "ALTER DATABASE \"$DB\" SET timezone = 'Europe/Moscow'"

# вызываем скрипты из sql
for f in 01_schema 02_reference_data 03_functions_triggers 04_seed_procedure; do
    $PSQL -d "$DB" -f "$DIR/sql/$f.sql"
done

# вызываем скрипты из migrations
for f in "$DIR"/migrations/*.sql; do
    $PSQL -d "$DB" -f "$f"
done

$PSQL -d "$DB" -f "$DIR/sql/05_views.sql"
$PSQL -d "$DB" -f "$DIR/sql/06_batch_import.sql"
$PSQL -d "$DB" -v app_user="$APP_DB_USER" -f "$DIR/sql/07_grants.sql"

if (( CLIENTS > 0 )); then
    $PSQL -d "$DB" \
        -v clients="$CLIENTS" \
        -v before="$BEFORE" \
        -v after="$AFTER" <<'SQL'
CALL seed_data(
    :'clients'::integer,
    :'before'::integer,
    :'after'::integer
);
SQL
fi

$PSQL -d "$DB" -c "ANALYZE"
echo "База $DB готова"


