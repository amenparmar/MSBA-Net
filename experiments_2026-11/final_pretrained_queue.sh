#!/usr/bin/env bash
# 2026-11-19 (author: address the reviewer weaknesses; author: "no need to do pretrained unet, focus on our model"):
# after the candidates, select the pretrained MSBA-Net by NEU-Seg validation, then 5 seeds on both real datasets.
cd "$(dirname "$0")"
export EPOCH_LOG=pretrained_epochs.log PYTHONDONTWRITEBYTECODE=1
until grep -q "push: CANDIDATES DONE" pretrained.log; do sleep 30; done
read M E U < <(python -B select_winner.py 2>>pretrained.log)
echo "$(date +%H:%M:%S) final: selected $M with $E epochs (NEU-Seg)" >> pretrained.log
EARG=""; [ "$E" != "30" ] && EARG="$E"
python -B dev_v2.py neu "$M" 42,100,2026,7,123 $EARG >> pretrained.log 2>&1
echo "$(date +%H:%M:%S) final: NEU-Seg done" >> pretrained.log
python -B ksdd2.py "D:/scratch/kolektorsdd2" --seeds 42,100,2026,7,123 --models "$M" >> pretrained.log 2>&1
python -B ksdd2_postproc.py >> pretrained.log 2>&1
echo "$(date +%H:%M:%S) final: ALL DONE" >> pretrained.log
