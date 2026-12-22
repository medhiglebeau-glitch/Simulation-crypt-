#!/bin/bash
# Images de la vidéo chambre en pleine résolution. Relancer = reprendre.
# usage : chambre_finale.sh <python avec bpy>
cd "$(dirname "$0")/.."; D=rendus/chambre-finale; mkdir -p $D; rm -f $D/*.encours; PY=$1
export REPRISE=1 COEURS=$(( $(nproc) / 2 ))      # caméra arrêtée dès l'image 84
g(){ "$PY" -W ignore explications/chambre_images.py -- $D 100 "$@" 2>&1 | grep -E "^fait|rror"; }
[ -f $D/reperes.npz ] || R=reperes
(g 40 $R avant decape poutres isole placo; g 24 plongee) &
(g 40 fini2 fini stratifie souscouche peint bandes; g 24 plongee) &
wait; echo "images : $(ls $D/*.png | wc -l)/95"
