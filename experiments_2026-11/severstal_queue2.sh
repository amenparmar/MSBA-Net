#!/usr/bin/env bash
# Severstal: 2 more seeds (7, 123) for both models, same protocol (author 2026-11-21: "FIRST LETS RUN 1ST one")
cd "$(dirname "$0")"
export EPOCH_LOG=severstal_epochs.log PYTHONDONTWRITEBYTECODE=1
echo "$(date +%H:%M:%S) severstal2: start seeds 7,123" >> severstal.log
python -B severstal.py "D:/scratch/severstal" --models MSBANetR34 --seeds 7,123 >> severstal.stdout 2>&1 &
P1=$!
sleep 120
python -B severstal.py "D:/scratch/severstal" --models UNetR34 --seeds 7,123 >> severstal.stdout 2>&1 &
P2=$!
wait $P1 $P2
echo "$(date +%H:%M:%S) severstal2: ALL DONE" >> severstal.log
