"""Images 3D de la vidéo « chambre avant / après ». N'enregistre jamais la maison.
    blender -b -P explications/chambre_images.py -- <dossier> <% taille> <échantillons> <plan> [...]
plans : avant decape poutres placo bandes peint souscouche fini (même cadrage), avant2 fini2 (autre angle),
        plongee (90 images), haut (vue de haut sans toit), reperes (où se trouve chaque pixel dans la pièce)
"""
import os, sys
import bpy
import numpy as np
from mathutils import Vector
ICI = os.path.dirname(os.path.abspath(__file__)); D = bpy.data
arg = sys.argv[sys.argv.index("--")+1:]; DOS = os.path.abspath(arg[0]); PLANS = arg[3:]; os.makedirs(DOS, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(ICI, "..", "maison-glebeau.blend"))
s = bpy.context.scene; r = s.render; r.use_motion_blur = False; r.resolution_percentage = int(arg[1]); s.cycles.samples = int(arg[2])
r.threads_mode = 'FIXED'; r.threads = int(os.environ.get("COEURS", os.cpu_count())); r.image_settings.media_type = 'IMAGE'; r.image_settings.file_format = 'PNG'
CAM = D.objects["Cam_Ouverture_chambre"]
c2 = D.cameras.new("Cam_Chambre_2"); CAM2 = D.objects.new("Cam_Chambre_2", c2); D.collections["CAMERAS"].objects.link(CAM2)
c2.sensor_fit = 'VERTICAL'; c2.sensor_height = 36; c2.lens = 16; c2.shift_y = -.02; c2.clip_start = .05
CAM2.location = (12.95, 4.0, 1.5); CAM2.rotation_euler = (Vector((16.2, -.6, 1.2))-CAM2.location).to_track_quat('-Z', 'Y').to_euler()
def rendre(nom, cam):
    # REPRISE=1 : saute les images déjà faites ; plusieurs calculs se partagent le travail
    if os.environ.get("REPRISE"):
        if os.path.exists(os.path.join(DOS, nom+".png")): return
        try: os.close(os.open(os.path.join(DOS, nom+".encours"), os.O_CREAT | os.O_EXCL))
        except FileExistsError: return
    s.camera = cam; r.filepath = os.path.join(DOS, nom+".png"); bpy.ops.render.render(write_still=True); print("fait", nom, flush=True)
# objets présents à chaque étape
VIEUX = {o.name: o for o in D.collections["CHAMBRE - Chantier"].objects}; NEUF = {o.name: o for o in D.collections["FINITIONS (cachées)"].objects}; OUTILS = {o.name: o for o in D.collections["CHAMBRE - Outils (cachés)"].objects}
def etat(e):
    for o in D.objects:
        if "etat_"+e in o: o.data.materials[0] = D.materials[o["etat_"+e]]
    fini, avant = e == "fini", e == "avant"; peint = e in ("peint", "souscouche", "fini")
    D.collections["FINITIONS (cachées)"].hide_render = D.collections["FINITIONS (cachées)"].hide_viewport = False
    D.collections["CHAMBRE - Outils (cachés)"].hide_render = D.collections["CHAMBRE - Outils (cachés)"].hide_viewport = False
    voir = {}
    for n, o in NEUF.items(): voir[o] = n.startswith("Chambre_Fenetre") and peint or n.startswith("Chambre_Prises") and peint or n == "Chambre_Plinthes" and fini
    for n, o in VIEUX.items(): voir[o] = not peint if "fenetre" in n else avant
    for o in OUTILS.values(): voir[o] = False      # rangés : l'animation les couperait en deux
    for o, v in voir.items(): o.hide_render = o.hide_viewport = not v
s.frame_set(90)
for p in PLANS:
    if p in ("plongee", "reperes", "haut"): continue
    e = p.removesuffix("2"); etat(e); rendre(p, CAM2 if p != e else CAM)
if "reperes" in PLANS:      # position et objet vus par chaque pixel : sert à animer les travaux au montage
    etat("fini"); s.camera = CAM; bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get(); L, H = 540, 960
    M = CAM.matrix_world; f = [M @ v for v in CAM.data.view_frame(scene=s)]; oeil = M.translation; hd, bd, bg, hg = f
    pos = np.zeros((H, L, 3), np.float32); num = np.full((H, L), -1, np.int16); noms = {}
    for y in range(H):
        a, b = hg.lerp(bg, (y+.5)/H), hd.lerp(bd, (y+.5)/H)
        for x in range(L):
            ok, q, _, _, o, _ = s.ray_cast(dg, oeil, (a.lerp(b, (x+.5)/L)-oeil).normalized())
            if ok: pos[y, x] = q; num[y, x] = noms.setdefault(o.name, len(noms))
    P = CAM.calc_matrix_camera(dg, x=L, y=H) @ M.inverted()
    np.savez_compressed(os.path.join(DOS, "reperes.npz"), pos=pos, num=num, noms=np.array(list(noms)), proj=np.array(P)); print("fait reperes")
if "haut" in PLANS: etat("avant"); s.frame_set(1); D.collections["TOIT (amovible)"].hide_render = True; rendre("haut", CAM); D.collections["TOIT (amovible)"].hide_render = False
if "plongee" in PLANS:
    etat("avant"); r.use_motion_blur = True
    for n in range(*map(int, os.environ.get("IMAGES", "1,85").split(","))): s.frame_set(n); rendre(f"plongee_{n:03d}", CAM)
