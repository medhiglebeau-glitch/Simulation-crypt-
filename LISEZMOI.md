# Maison Glebeau : décor 3D des vidéos

| Fichier | Rôle |
|---|---|
| `maison-glebeau.blend` | la maison, avec une caméra d'ouverture par pièce |
| `ouverture.py` | fabrique l'ouverture de 3 secondes |
| `polices/` | la police du titre (Inter, libre de droits) |
| `explications/` | vidéo étanchéité : images 3D (`etancheite_images.py`), puis montage, textes et durées (`etancheite_esquisse.py`, tableau `PLANS`) |
| `explications/chambre_*.py` | vidéo chambre avant / après : `chambre_images.py` (images 3D de chaque étape), puis `chambre_esquisse.py` (montage). Les étapes de chaque surface sont dans ses propriétés `etat_avant`, `etat_decape`… |
| `personnage/planche.png` | le carreleur. Il apparaît au montage : `explications/personnage.py`, et la ligne `ROLES` de chaque montage |
| `outils/etats.py` | passe chaque pièce dans un état : `avant` (d'après les photos du vrai chantier), `chantier` (brut, prêt à carreler) ou `fini` |
| `outils/construire_maison.py` | reconstruit la maison d'origine. **Il écrase le .blend** : ne le lance pas si tu as modifié la maison |

Il faut **Blender 5.2 ou plus récent** (gratuit, blender.org).

## 1. Faire une ouverture

```
python ouverture.py --piece salon --titre "Sol fissuré ?|On fait quoi ?"
```

- Avant le `|`, le texte est blanc. Après, il est orange. Sans `|`, la fin du titre passe en orange.
- Pièces : `salle-de-bain`, `salon`, `cuisine`, `entree`, `buanderie`, `terrasse`, `chambre`, `chambre-2`.
- La vidéo arrive dans `videos/ouverture-<piece>.mp4` (1080x1920, 30 i/s, sans audio).
- `--apercu` : seulement la première et la dernière image, pour vérifier le titre avant de lancer le calcul.
- `--qualite brouillon` : version rapide pour tester.
- Les images 3D sont gardées dans `rendus/`. **Refaire une vidéo avec un autre titre dans la même pièce est donc rapide.** Si tu modifies la maison, elles sont recalculées toutes seules.
- Un calcul interrompu reprend où il s'était arrêté.

Si Python n'est pas installé, ou si Blender n'est pas trouvé :
```
blender -b -P ouverture.py -- --piece salon --titre "Mon titre"
```

## 2. Ajouter une explication à la suite, dans la même pièce

L'ouverture dure 90 images. De 84 à 90, la caméra est arrêtée, et le titre s'efface.
**L'image 90 est le point de départ de ton explication.**

1. Ouvre `maison-glebeau.blend`, puis *Fichier > Enregistrer sous* : `explication-salon.blend`. L'original reste intact.
2. Dans la collection `CAMERAS`, choisis `Cam_Ouverture_salon`, puis *Vue > Caméras > Définir l'objet actif comme caméra*.
3. Va à l'image **90** : tu vois exactement la fin de l'ouverture. La lumière et le toit sont déjà en place et ne bougent plus.
4. Dans les propriétés de sortie, mets **Début = 91** et **Fin = 91 + durée x 30** (10 secondes : 391).
5. Anime ton explication à partir de l'image 91 : carreaux qui se posent, colle, flèches, textes…
   Pour bouger la caméra, pose d'abord une clé à l'image 90 (touche `I`), puis une autre plus loin.
   Ne touche pas aux clés 1 à 90.
6. Garde les réglages de couleur et de rendu du fichier. Dans *Sortie*, choisis *Vidéo*, MPEG-4, H.264, puis *Rendu > Rendre l'animation*.
7. Dans ton logiciel de montage, mets l'explication juste après l'ouverture, **sans transition**.

Garde toi aussi 150 px libres en haut et 250 px en bas pour tes textes.

## 3. Les surfaces à carreler

Chaque pièce a une collection `<PIECE> - A CARRELER`. Chaque sol et chaque mur y est un objet à part :
`Salon_Sol`, `SDB_Mur_Nord`, `SDB_Douche_Sol`, `Cuisine_Credence_Ouest`, `Terrasse_Sol`…

**Poser un carrelage :** sélectionne l'objet, onglet *Matériau*, puis choisis dans la liste un matériau `CARRELAGE …`
(grès 60x60, marbre 60x120, zellige, imitation bois, carreau de ciment…). Ils sont déjà à la taille réelle.

**Changer le format :** dans l'éditeur de nœuds, le bloc `FORMAT DU CARREAU` contient la largeur (`Brick Width`),
la hauteur (`Row Height`) et le demi-joint (`Mortar Size`), en mètres.

**Remplacer l'objet :** masque-le et mets le tien au même endroit. Le sol fini est à la hauteur 0.

État de départ (`avant`, d'après les photos du vrai chantier) :

| Pièce | Avant | Chantier |
|---|---|---|
| Salle de bain | baignoire, faïence blanche 15x15, sol vinyle brun | plaque hydrofuge, chape, douche étanchée en bleu |
| Salon, entrée | carrelage 33x33 crème et terre cuite, murs jaunes, cheminée | chape brute, plaques de plâtre |
| Cuisine | meubles bleus, hotte maçonnée, solives blanches, sol vinyle | ancien carrelage 20x20, plaques de plâtre |
| Chambre | murs orange, sol gris | voir les propriétés `etat_...` |
| Chambre 2 | murs ocre, tomettes rouges, reprise au ciment | pas encore d'étapes |
| Buanderie | moellons, dalle usée, pan de bois, échelle | dalle béton, parpaings |
| Terrasse | dalle béton | dalle béton |

Pour changer d'état, dans l'éditeur de texte de Blender : ouvre `outils/etats.py`, ajoute à la fin
`mettre("chantier", ["SALON"])`, puis *Exécuter*. Sans liste de pièces, toute la maison change.

## 4. Montrer un avant / après

Les trois états sont dans le même fichier : lance `mettre("avant")` ou `mettre("fini")` de `outils/etats.py` (voir le tableau au-dessus).
Le carrelage prévu pour chaque surface est noté dans ses *Propriétés personnalisées*, ligne `finition`.

## 5. Le toit et les plafonds

- `TOIT` porte tout le toit : bouge-le, ou masque la collection `TOIT (amovible)`.
- Les plafonds sont transparents vus d'en haut et normaux vus d'en bas. C'est voulu.

## 6. Un chantier réel : photos + animation 3D
Dossier `chantiers/wc-natte/` : la caméra 3D est calée sur les photos, l'animation se pose sur le vrai sol.
Les photos (`photos/photo1..3.jpg`) et les textures ne sont pas publiées sur GitHub : à garder à part.
1. `calibrer.py` : retrouve la caméra et les cotes de la pièce (joints 60x30, coins des murs) -> `calibration.json`.
2. `textures.py` : redresse les sols des photos et fabrique les sillons de colle.
3. `calculer.sh <python> <dossier> <échelle %> <échantillons> <images/s>` : images 3D (relancer = reprendre). Minutage dans `deroule.py`.
4. `montage.py <dossier images> <dossier plongée maison> <sortie.mp4>` : textes et durées dans `PLANS`.

### Chambre : ragréage puis carrelage imitation bois
Dossier `chantiers/chambre-lames/`. Tout ce qui est plat (ragréage, colle, lames, joints) est posé en perspective sur la photo, seuls les outils sont calculés en 3D : environ 10 minutes au lieu de 6 heures.
`calibrer.py`, puis `textures.py`, puis `outils3d.py -- <dossier>` (python avec bpy), puis `montage.py <dossier> <dossier plongée maison> <sortie.mp4>`. Minutage dans `deroule.py`, textes dans `PLANS`.

## 7. « Petit ou grand carreau » (`chantiers/choix-formats/`)

Vidéo de 55 s, sans audio, tournée dans la maison (douche, murs, salon, petits WC).

    chantiers/choix-formats/calculer.sh <python avec bpy> rendus/choix-formats
    python chantiers/choix-formats/montage.py rendus/choix-formats videos/choix-formats.mp4

- `minutage.py` : tous les temps et les cotes. `scene.py` : la 3D. `montage.py` : pose des carreaux, eau, titres.
- Relancer `calculer.sh` reprend là où il s'est arrêté ; pour refaire une image, l'effacer d'abord.
- Pour contrôler quelques instants sans tout monter : `TEST=1,5.5,42 python montage.py <dossier> planche.png`.
- Changer un titre ou un texte ne demande que le montage, pas de nouveau calcul 3D.
