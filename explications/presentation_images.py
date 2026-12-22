"""Images (surtout de la maison FINIE) pour la vidéo de présentation. N'enregistre jamais la maison.
    blender -b -P explications/presentation_images.py -- <dossier> <% taille> <échantillons> <plan> [...]
plans : toit (105 images), haut_brut, sdb_brut (chantier avant étanchéité), haut_fini, ou une pièce suivie de _fini (salon_fini, cuisine_fini, salle-de-bain_fini...)
"""
import os, sys
import bpy
ICI = os.path.dirname(os.path.abspath(__file__)); D = bpy.data
arg = sys.argv[sys.argv.index("--")+1:]; DOS = os.path.abspath(arg[0]); os.makedirs(DOS, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(ICI, "..", "maison-glebeau.blend"))
s = bpy.context.scene; r = s.render; r.use_motion_blur = False; r.resolution_percentage = int(arg[1]); s.cycles.samples = int(arg[2])
r.threads_mode = 'FIXED'; r.threads = int(os.environ.get("COEURS", os.cpu_count())); r.image_settings.media_type = 'IMAGE'; r.image_settings.file_format = 'PNG'
def photo(cam, f, sans_toit, nom):
    # REPRISE=1 : saute les images déjà faites ; plusieurs calculs se partagent le travail
    if os.environ.get("REPRISE"):
        if os.path.exists(os.path.join(DOS, nom+".png")): return
        try: os.close(os.open(os.path.join(DOS, nom+".encours"), os.O_CREAT | os.O_EXCL))
        except FileExistsError: return
    s.frame_set(int(f), subframe=f-int(f)); D.collections["TOIT (amovible)"].hide_render = sans_toit; s.camera = D.objects["Cam_Ouverture_"+cam]
    r.filepath = os.path.join(DOS, nom+".png"); bpy.ops.render.render(write_still=True); print("fait", nom, flush=True)
if {"haut_brut", "sdb_brut", "toit"} & set(arg[3:]):      # chantier, douche pas encore étanchée
    for n in ("SDB_Douche_Sol", "SDB_Douche_Mur_Nord", "SDB_Douche_Mur_Ouest"): D.objects[n].data.materials[0] = D.materials["CHANTIER Chape brute" if "Sol" in n else "CHANTIER Plaque hydrofuge"]
    D.objects["SDB_Bandes_etancheite"].hide_render = True
    if "sdb_brut" in arg: photo("salle-de-bain", 90, False, "sdb_brut")
    if "haut_brut" in arg: photo("salon", 1, True, "haut_brut")
    if "toit" in arg:                       # le toit se soulève : 3,5 s, de l'image 1 à l'image 38 de l'ouverture
        r.use_motion_blur = True
        for n in range(*map(int, os.environ.get("IMAGES", "0,105").split(","))): photo("salon", 1+37*n/105, False, f"toit_{n:03d}")
        r.use_motion_blur = False
for o in D.objects:
    if "finition" in o: o.data.materials[0] = D.materials[o["finition"]]
    if o.name.startswith("Ampoule_"): o.hide_render = True
for c in D.collections:
    if c.name.endswith(" - Chantier"): c.hide_render = True
D.collections["FINITIONS (cachées)"].hide_render = False
for p in arg[3:]:
    if p.endswith("_brut") or p == "toit": continue
    n = p.removesuffix("_fini"); haut = n == "haut"
    photo("salon" if haut else n, 1 if haut else 90, haut, p)
