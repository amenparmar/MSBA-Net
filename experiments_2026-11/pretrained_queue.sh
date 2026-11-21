#!/usr/bin/env bash
# Author option (b), 2026-11-19: MSBA-Net with ImageNet-pretrained ResNet-34 encoder on the two real datasets,
# same protocols as all other runs (NEU-Seg 30 epochs, KolektorSDD2 40 epochs; seeds 42, 100, 2026).
cd "$(dirname "$0")"
export EPOCH_LOG=pretrained_epochs.log PYTHONDONTWRITEBYTECODE=1
echo "$(date +%H:%M:%S) pretrained: start" >> pretrained.log
python -B dev_v2.py neu MSBANetR34 42,100,2026 >> pretrained.log 2>&1
python -B ksdd2.py "D:/scratch/kolektorsdd2" --seeds 42,100,2026 --models MSBANetR34 >> pretrained.log 2>&1
python -B ksdd2_postproc.py >> pretrained.log 2>&1
echo "$(date +%H:%M:%S) pretrained: ALL DONE" >> pretrained.log
