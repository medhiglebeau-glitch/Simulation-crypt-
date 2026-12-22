# Maison Glebeau : décor 3D des vidéos

| Fichier | Rôle |
|---|---|
| `maison-glebeau.blend` | la maison, avec une caméra d'ouverture par pièce |
| `ouverture.py` | fabrique l'ouverture de 3 secondes |
| `polices/` | la police du titre (Inter, libre de droits) |
| `explications/` | vidéo étanchéité : images 3D (`etancheite_images.py`), puis montage, textes et durées (`etancheite_esquisse.py`, tableau `PLANS`) |
| `explications/chambre_*.py` | vidéo chambre avant / après : `chambre_images.py` (images 3D de chaque étape), puis `chambre_esquisse.py` (montage). Les étapes de chaque surface sont dans ses propriétés `etat_avant`, `etat_decape`… |
| `personnage/planche.png` | le carreleur. Il apparaît au montage : `explications/personnage.py`, et la ligne `ROLES` de chaque montage |
| `outils/construire_maison.py` | reconstruit la maison d'origine. **Il écrase le .blend** : ne le lance pas si tu as modifié la maison |

Il faut **Blender 5.2 ou plus récent** (gratuit, blender.org).

## 1. Faire une ouverture

```
python ouverture.py --piece salon --titre "Sol fissuré ?|On fait quoi ?"
```

- Avant le `|`, le texte est blanc. Après, il est orange. Sans `|`, la fin du titre passe en orange.
- Pièces : `salle-de-bain`, `salon`, `cuisine`, `entree`, `garage`, `terrasse`, `chambre`.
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

État de départ :

| Pièce | Sol | Murs |
|---|---|---|
| Salle de bain | chape brute, douche étanchée en bleu | plaque hydrofuge, douche étanchée |
| Salon, entrée | chape brute, traces de colle | plaques de plâtre, bandes à joint |
| Cuisine | **ancien carrelage 20x20**, carreaux fêlés ou déposés | ancienne crédence, plaques de plâtre |
| Garage | dalle béton | parpaings |
| Terrasse | dalle béton | muret en parpaings |
| Chambre | ancien sol gris | anciens murs orange (avant travaux) |

## 4. Montrer un avant / après

La version finie est dans le fichier :
- le mobilier est dans `FINITIONS (cachées)` : réactive la collection (écran et appareil photo) ;
- le carrelage prévu pour chaque surface est noté dans ses *Propriétés personnalisées*, ligne `finition` ;
- masque les collections `<PIECE> - Chantier` pour enlever le matériel.

## 5. Le toit et les plafonds

- `TOIT` porte tout le toit : bouge-le, ou masque la collection `TOIT (amovible)`.
- Les plafonds sont transparents vus d'en haut et normaux vus d'en bas. C'est voulu.
