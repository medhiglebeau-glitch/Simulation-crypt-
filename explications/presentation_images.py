"""Images (surtout de la maison FINIE) pour la vidéo de présentation. N'enregistre jamais la maison.
    blender -b -P explications/presentation_images.py -- <dossier> <% taille> <échantillons> <plan> [...]
plans : toit (105 images), ou une vue suivie de _avant ou _fini : haut_avant, haut_fini, salon_avant, cuisine_fini, chambre-2_avant...
"""
import os, sys
import bpy
ICI = os.path.dirname(os.path.abspath(__file__)); D = bpy.data
sys.path.insert(0, os.path.join(ICI, "..", "outils")); import etats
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
def cadre(n): return ("salon", 1, True) if n == "haut" else (n, 90, False)
AV = [p for p in arg[3:] if p.endswith("_avant")]; FI = [p for p in arg[3:] if p.endswith("_fini")]
if AV or "toit" in arg:
    etats.mettre("avant")
    for p in AV: photo(*cadre(p.removesuffix("_avant")), p)
    if "toit" in arg:                       # le toit se soulève : 3,5 s, de l'image 1 à l'image 38 de l'ouverture
        r.use_motion_blur = True
        for n in range(*map(int, os.environ.get("IMAGES", "0,105").split(","))): photo("salon", 1+37*n/105, False, f"toit_{n:03d}")
        r.use_motion_blur = False
if FI:
    etats.mettre("fini")
    for p in FI: photo(*cadre(p.removesuffix("_fini")), p)
