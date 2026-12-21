#!/bin/bash
set -euo pipefail

bash /db/bootstrap.sh "$POSTGRES_DB" 300 40 14
bash /db/bootstrap.sh fitness_test 0 0 0
