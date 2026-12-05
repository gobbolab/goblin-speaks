#!/bin/bash

# Starts Goblin Speaks. Updates are manual: run `goblin-speaks update`.
DATA_DIR="/home/goblin/goblin-speaks"
EXEC="/opt/goblin-speaks/goblin-speaks"

cd "$DATA_DIR" || exit 1

if [ -x "$EXEC" ]; then
    echo "Starting application..."
    exec "$EXEC" run "$@"
else
    echo "Error: Executable not found at $EXEC."
    exit 1
fi
