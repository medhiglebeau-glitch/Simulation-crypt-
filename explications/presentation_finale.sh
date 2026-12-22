#!/bin/bash
# Images de la présentation en pleine résolution. Relancer = reprendre.
# usage : presentation_finale.sh <python avec bpy>
cd "$(dirname "$0")/.."; D=rendus/presentation-finale; mkdir -p $D; rm -f $D/*.encours; PY=$1
export REPRISE=1 COEURS=$(( $(nproc) / 2 ))
g(){ "$PY" -W ignore explications/presentation_images.py -- $D "$@" 2>&1 | grep -E "^fait|rror"; }
(g 100 48 haut_avant salon_avant cuisine_avant salle-de-bain_avant chambre_avant; g 100 24 toit) &
(g 100 48 chambre-2_avant buanderie_avant terrasse_avant; g 60 32 salon_fini cuisine_fini salle-de-bain_fini haut_fini; g 100 24 toit) &
wait; echo "images : $(ls $D/*.png | wc -l)/117"
