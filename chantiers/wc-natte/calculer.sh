#!/bin/bash
# Calcule toutes les images 3D. Relancer = reprendre.
# usage : calculer.sh <python avec bpy> <dossier> <échelle %> <échantillons> <images par seconde>
cd "$(dirname "$0")"; PY=$1; D=$2; ECH=$3; N=$4; mkdir -p "$D"; rm -f "$D"/*.encours; export REPRISE=1 COEURS=$(( $(nproc) / 2 )) IPSRENDU=$5
g(){ "$PY" -W ignore images.py -- "$D" "$ECH" "$N" "$1" 2>&1 | grep -E "^fait|rror"; }
(g A; g B; g C) & (g C; g B; g A) & wait; echo "images : $(ls "$D"/*.png | wc -l)"
