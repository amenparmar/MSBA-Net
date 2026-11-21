#!/usr/bin/env bash
# Severstal (author downloaded it 2026-11-20): pretrained MSBA-Net vs pretrained U-Net with the same encoder and
# training, seeds 42, 100, 2026, 30 epochs (protocol fixed in severstal.py before any Severstal result was seen).
cd "$(dirname "$0")"
export EPOCH_LOG=severstal_epochs.log PYTHONDONTWRITEBYTECODE=1
echo "$(date +%H:%M:%S) severstal: decoding" >> severstal.log
python -B -c "import severstal as S; S.load('D:/scratch/severstal'); print('decoded')" >> severstal.stdout 2>&1
echo "$(date +%H:%M:%S) severstal: decoded; training both models in parallel" >> severstal.log
python -B severstal.py "D:/scratch/severstal" --models MSBANetR34 --seeds 42,100,2026 >> severstal.stdout 2>&1 &
sleep 120
python -B severstal.py "D:/scratch/severstal" --models UNetR34 --seeds 42,100,2026 >> severstal.stdout 2>&1 &
wait
echo "$(date +%H:%M:%S) severstal: ALL DONE" >> severstal.log
