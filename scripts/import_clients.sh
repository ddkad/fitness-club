#!/bin/bash
set -euo pipefail
set -a; source .env; set +a
PSQL="docker compose exec -T db psql -U $POSTGRES_USER -d $POSTGRES_DB -v ON_ERROR_STOP=1"

$PSQL -c "\copy clients_import (full_name, email, phone, birth_date) FROM STDIN WITH (FORMAT csv, HEADER true)" < data/clients_import.csv
$PSQL -c "SELECT * FROM fn_import_clients()"
$PSQL -c "SELECT row_id, full_name, status, error_message FROM clients_import ORDER BY row_id"
