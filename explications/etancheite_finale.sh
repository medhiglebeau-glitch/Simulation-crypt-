#!/bin/bash
# Calcule les images de la version finale (pleine résolution). Relancer = reprendre.
# usage : etancheite_finale.sh <python avec bpy>
cd "$(dirname "$0")/.."; D=rendus/etancheite-finale; mkdir -p $D; rm -f $D/*.encours
# La caméra est arrêtée dès l'image 84 : on calcule jusqu'à 85, puis on répète.
export IMAGES=1,86 REPRISE=1 COEURS=$(( $(nproc) / 2 ))
g(){ "$PY" -W ignore explications/etancheite_images.py -- $D 100 "$@" 2>&1 | grep -E "^fait|rror"; }
PY=$1
(g 48 avant brut bandes couche2 entree_tache coupe_sans coupe_avec; g 24 plongee) &
(g 48 primaire couche1 degats fini coupe_sans_sec coupe_avec_sec; g 24 plongee) &
wait; [ -f $D/plongee_085.png ] && for i in 86 87 88 89 90; do cp -n $D/plongee_085.png $D/plongee_0$i.png; done; echo "images : $(ls $D/*.png | wc -l)/103"
