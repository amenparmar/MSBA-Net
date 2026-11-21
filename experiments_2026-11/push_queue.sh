#!/usr/bin/env bash
# Author 2026-11-19: "try pushing the number further with whatever method you think is suitable".
# Candidates on NEU-Seg, seeds 42 and 100, chosen by VALIDATION mIoU only (test read once afterwards):
#   R34 x 60 epochs | R50 x 30 epochs | R50 x 60 epochs   (reference: R34 x 30 epochs, already run)
cd "$(dirname "$0")"
export EPOCH_LOG=pretrained_epochs.log PYTHONDONTWRITEBYTECODE=1
until grep -q "pretrained: ALL DONE" pretrained.log; do sleep 30; done
echo "$(date +%H:%M:%S) push: start" >> pretrained.log
python -B dev_v2.py neu MSBANetR34 42,100 60 >> pretrained.log 2>&1
python -B dev_v2.py neu MSBANetR50 42,100 >> pretrained.log 2>&1
python -B dev_v2.py neu MSBANetR50 42,100 60 >> pretrained.log 2>&1
echo "$(date +%H:%M:%S) push: CANDIDATES DONE" >> pretrained.log
