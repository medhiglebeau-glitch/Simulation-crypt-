#!/bin/bash
# Toutes les images 3D. Relancer = reprendre. usage : calculer.sh <python avec bpy> <dossier>
cd "$(dirname "$0")"; PY=$1; D=$2; mkdir -p "$D"; rm -f "$D"/*.encours; export REPRISE=1 COEURS=$(( $(nproc) / 2 ))
g(){ nice -n 5 "$PY" -W ignore scene.py "$D" "$@" 2>&1 | grep --line-buffered -E "^fait|rror"; }
(g 110 40 spots fixes; g 70 8 vol_mur vol_wc vol_salon; g 85 10 ouverture) &
(g 110 16 regle; g 100 40 formats; g 85 10 ouverture; g 70 8 vol_salon vol_wc) &
wait; echo "images : $(ls "$D"/*.png | wc -l)"
