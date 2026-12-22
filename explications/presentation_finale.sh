#!/bin/bash
# Images de la présentation en pleine résolution. Relancer = reprendre.
# usage : presentation_finale.sh <python avec bpy>
cd "$(dirname "$0")/.."; D=rendus/presentation-finale; mkdir -p $D; rm -f $D/*.encours; PY=$1
export REPRISE=1 COEURS=$(( $(nproc) / 2 ))
g(){ "$PY" -W ignore explications/presentation_images.py -- $D "$@" 2>&1 | grep -E "^fait|rror"; }
(g 100 48 haut_brut sdb_brut; g 100 24 toit) &
(g 60 32 salon_fini cuisine_fini haut_fini; g 100 24 toit) &
wait; cp -n rendus/etancheite-finale/fini.png $D/sdb_fini.png; echo "images : $(ls $D/*.png | wc -l)/111"
