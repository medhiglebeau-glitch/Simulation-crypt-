#!/usr/bin/env python3
"""Ouverture 3 s des vidéos EURL Glebeau (1080x1920, 30 i/s, sans audio).

    python ouverture.py --piece salon --titre "Mon titre"
    python ouverture.py --piece salon --titre "Sol fissuré ?|On fait quoi ?"

Le texte avant « | » est blanc, le texte après est orange.
Voir LISEZMOI.md pour le détail.
"""
import argparse, glob, json, os, shutil, subprocess, sys, unicodedata

ICI = os.path.dirname(os.path.abspath(__file__))
MAISON = os.path.join(ICI, "maison-glebeau.blend")
POLICE = os.path.join(ICI, "polices", "Inter-ExtraBold.otf")
PIECES = ["salle-de-bain", "salon", "cuisine", "entree", "buanderie", "terrasse", "chambre", "chambre-2"]
ALIAS = {"sdb": "salle-de-bain", "salle-bain": "salle-de-bain", "bain": "salle-de-bain", "douche": "salle-de-bain", "sejour": "salon"}

L, H, IPS, DUREE = 1080, 1920, 30, 90
MARGE_HAUT, MARGE_BAS, MARGE_COTE = 150, 250, 70      # zones laissées libres (px)
BLANC, ORANGE = (1, 1, 1, 1), (1.0, 0.50, 0.08, 1)
TAILLE_MAX, TAILLE_MIN, INTERLIGNE, LIGNES_MAX = 112, 60, 1.14, 4
FONDU = (83, 90)      # le titre s'efface : la dernière image est nette pour enchaîner


def piece(txt):
    t = unicodedata.normalize("NFD", txt.lower()).encode("ascii", "ignore").decode()
    t = "-".join(t.replace("_", " ").replace("-", " ").split())
    t = ALIAS.get(t, t)
    if t not in PIECES:
        raise argparse.ArgumentTypeError(f"pièce inconnue « {txt} ». Choix : {', '.join(PIECES)}")
    return t


def lire_arguments(argv):
    a = argparse.ArgumentParser(prog="ouverture.py", description="Crée l'ouverture de 3 secondes.")
    a.add_argument("--piece", type=piece, required=True, help=", ".join(PIECES))
    a.add_argument("--titre", required=True, help="« | » sépare le blanc de l'orange")
    a.add_argument("--sortie", help="fichier .mp4 (défaut : videos/ouverture-<piece>.mp4)")
    a.add_argument("--apercu", action="store_true", help="seulement 2 images PNG : la première (avec titre) et la dernière")
    a.add_argument("--qualite", choices=["finale", "brouillon"], default="finale")
    a.add_argument("--refaire", action="store_true", help="recalcule les images 3D même si elles existent")
    r = a.parse_args(argv)
    if not r.titre.replace("|", "").strip():
        a.error("le titre est vide")
    return r


def trouver_blender():
    pistes = [os.environ.get("BLENDER"), shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender"]
    pistes += sorted(glob.glob(r"C:\Program Files\Blender Foundation\Blender *\blender.exe"), reverse=True)
    return next((p for p in pistes if p and os.path.exists(p)), None)


# ---------------------------------------------------------------- images 3D
def activer_gpu(bpy, scene):
    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for t in ("OPTIX", "CUDA", "METAL", "HIP", "ONEAPI"):
            try:
                prefs.compute_device_type = t
            except TypeError:
                continue
            prefs.get_devices()
            cartes = [d for d in prefs.devices if d.type == t]
            if cartes:
                for d in prefs.devices:
                    d.use = d.type == t
                scene.cycles.device = 'GPU'
                return print(f"Calcul sur la carte graphique ({cartes[0].name})")
    except KeyError:
        pass
    print("Pas de carte graphique compatible : calcul sur le processeur (plus long)")


def calculer_images(bpy, args, numeros):
    """Rend les images manquantes. Elles sont gardées : changer le titre est immédiat."""
    dossier = os.path.join(ICI, "rendus", args.piece + ("" if args.qualite == "finale" else "-brouillon"))
    os.makedirs(dossier, exist_ok=True)
    st = os.stat(MAISON)
    marque, etat = os.path.join(dossier, "maison.json"), {"date": st.st_mtime, "taille": st.st_size}
    ancien = json.load(open(marque)) if os.path.exists(marque) else None
    if args.refaire or ancien != etat:       # la maison a changé : images périmées
        for f in glob.glob(os.path.join(dossier, "[0-9][0-9][0-9][0-9].png")):
            os.remove(f)
    with open(marque, "w") as f:
        json.dump(etat, f)
    chemin = lambda n: os.path.join(dossier, f"{n:04d}.png")
    manque = [n for n in numeros if not os.path.exists(chemin(n))]
    if not manque:
        print("Images 3D déjà calculées, je les réutilise.")
        return chemin
    bpy.ops.wm.open_mainfile(filepath=MAISON)
    s = bpy.context.scene
    s.camera = bpy.data.objects["Cam_Ouverture_" + args.piece]
    s.render.image_settings.media_type = 'IMAGE'
    s.render.image_settings.file_format = 'PNG'
    s.render.use_file_extension = False
    if args.qualite == "brouillon":
        s.render.resolution_percentage = 50
        s.cycles.samples = 12
    activer_gpu(bpy, s)
    for i, n in enumerate(manque, 1):
        print(f"Image {i}/{len(manque)}", flush=True)
        s.frame_set(n)
        s.render.filepath = chemin(n) + ".tmp"
        bpy.ops.render.render(write_still=True)
        os.replace(chemin(n) + ".tmp", chemin(n))      # jamais d'image à moitié écrite
    return chemin


# ---------------------------------------------------------------- titre
def couper(mots, largeur, mesure):
    lignes, cour = [], ""
    for m in mots:
        essai = (cour + " " + m).strip()
        if cour and mesure(essai) > largeur:
            lignes.append(cour); cour = m
        else:
            cour = essai
    return lignes + [cour] if cour else lignes


def composer_titre(titre):
    """-> taille, [(ligne, couleur)], la plus grande taille qui tient dans la zone."""
    import blf
    police = blf.load(POLICE)
    if "|" in titre:
        blanc, orange = [t.split() for t in titre.split("|", 1)]
    else:                                   # sans « | » : la fin du titre en orange
        mots = titre.split(); k = (len(mots) + 1) // 2
        blanc, orange = mots[:k], mots[k:]
    for t in range(TAILLE_MAX, TAILLE_MIN - 1, -2):
        blf.size(police, t)
        mesure = lambda x: blf.dimensions(police, x)[0]
        place = L - 2 * MARGE_COTE
        lignes = [(x, BLANC) for x in couper(blanc, place, mesure)] + [(x, ORANGE) for x in couper(orange, place, mesure)]
        if len(lignes) <= LIGNES_MAX and all(mesure(x) <= place for x, _ in lignes):
            return t, lignes
    sys.exit("Titre trop long : raccourcis-le (environ 60 caractères au maximum).")


def voile(bpy):
    """Dégradé sombre en haut de l'image : le titre reste lisible sur fond clair."""
    import numpy as np
    chemin = os.path.join(ICI, "rendus", "voile.png")
    im = bpy.data.images.new("voile", L, H, alpha=True)
    y = np.linspace(0, 1, H)                # 0 = bas
    a = np.clip((y - .56) / .30, 0, 1); a = a * a * (3 - 2 * a) * .62
    px = np.zeros((H, L, 4), np.float32); px[..., 3] = a[:, None]
    im.pixels.foreach_set(px.ravel()); im.filepath_raw = chemin; im.file_format = 'PNG'; im.save()
    return chemin


def monter(bpy, args, chemin, numeros):
    taille, lignes = composer_titre(args.titre)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = L, H, 100
    s.render.fps, s.frame_start, s.frame_end = IPS, 1, DUREE
    s.view_settings.view_transform = 'Standard'
    st = s.sequence_editor_create().strips
    if args.apercu:
        for n in numeros:
            st.new_image("image", chemin(n), 1, n, fit_method='FIT').frame_final_duration = 1
    else:
        img = st.new_image("maison", chemin(1), 1, 1, fit_method='FIT')
        for n in numeros[1:]:
            img.elements.append(os.path.basename(chemin(n)))
        img.frame_final_duration = DUREE
    v = st.new_image("voile", voile(bpy), 2, 1, fit_method='FIT')
    v.frame_final_duration = DUREE; v.blend_type = 'ALPHA_OVER'
    fondus = [v]
    police = bpy.data.fonts.load(POLICE)
    for i, (txt, coul) in enumerate(lignes):
        t = st.new_effect(name=f"titre {i+1}", type='TEXT', channel=3 + i, frame_start=1, length=DUREE)
        t.text, t.font, t.font_size, t.color = txt, police, taille, coul
        t.alignment_x, t.anchor_x, t.anchor_y = 'CENTER', 'CENTER', 'TOP'
        t.location = (.5, 1 - (MARGE_HAUT + 20 + i * taille * INTERLIGNE) / H)
        t.use_shadow, t.shadow_color, t.shadow_blur, t.shadow_offset = True, (0, 0, 0, .75), .25, .04
        t.blend_type = 'ALPHA_OVER'
        fondus.append(t)
    for b in fondus:
        for f, val in ((FONDU[0], 1), (FONDU[1], 0)):
            b.blend_alpha = val; b.keyframe_insert("blend_alpha", frame=f)
    im = s.render.image_settings
    dossier = os.path.join(ICI, "videos"); os.makedirs(dossier, exist_ok=True)
    if args.apercu:
        im.media_type, im.file_format = 'IMAGE', 'PNG'
        for n in numeros:
            s.frame_set(n)
            s.render.filepath = os.path.join(dossier, f"apercu-{args.piece}-{n:02d}.png")
            bpy.ops.render.render(write_still=True)
            print("Aperçu :", s.render.filepath)
        return
    sortie = os.path.abspath(args.sortie or os.path.join(dossier, f"ouverture-{args.piece}.mp4"))
    if not sortie.lower().endswith(".mp4"):
        sortie += ".mp4"
    os.makedirs(os.path.dirname(sortie), exist_ok=True)
    im.media_type, im.file_format = 'VIDEO', 'FFMPEG'
    ff = s.render.ffmpeg
    ff.format, ff.codec, ff.constant_rate_factor, ff.audio_codec = 'MPEG4', 'H264', 'HIGH', 'NONE'
    ff.ffmpeg_preset, ff.gopsize = 'GOOD', 15
    s.render.use_file_extension = False
    s.render.filepath = sortie
    bpy.ops.render.render(animation=True)
    print("Vidéo prête :", sortie)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    args = lire_arguments(argv)
    try:
        import bpy
    except ImportError:                     # lancé avec Python : on passe par Blender
        b = trouver_blender()
        if not b:
            sys.exit("Blender introuvable. Installe Blender 5.2 ou plus récent (blender.org),\n"
                     "ou indique son chemin dans la variable d'environnement BLENDER.")
        sys.exit(subprocess.call([b, "-b", "--python-exit-code", "1", "-P", os.path.abspath(__file__), "--", *argv]))
    if bpy.app.version < (5, 2):
        sys.exit(f"Blender {bpy.app.version_string} est trop ancien : il faut la version 5.2 ou plus récente.")
    composer_titre(args.titre)              # un titre trop long est signalé avant le calcul
    numeros = [1, DUREE] if args.apercu else list(range(1, DUREE + 1))
    chemin = calculer_images(bpy, args, numeros)
    monter(bpy, args, chemin, numeros)


if __name__ == "__main__":
    main()
