#!/bin/bash
# Calcule les images de la version finale (pleine résolution). Relancer = reprendre.
# usage : etancheite_finale.sh <python avec bpy>
cd "$(dirname "$0")/.."; D=rendus/etancheite-finale; mkdir -p $D; rm -f $D/*.encours
export REPRISE=1 COEURS=$(( $(nproc) / 2 ))
g(){ "$PY" -W ignore explications/etancheite_images.py -- $D 100 "$@" 2>&1 | grep -E "^fait|rror"; }
PY=$1
(g 48 brut bandes couche2 entree_tache coupe_sans coupe_avec; g 24 plongee) &
(g 48 primaire couche1 degats fini coupe_sans_sec coupe_avec_sec; g 24 plongee) &
wait; echo "images : $(ls $D/*.png | wc -l)/102"
