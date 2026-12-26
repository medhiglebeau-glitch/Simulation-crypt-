"""Images 3D de « Petit ou grand carreau ». N'enregistre jamais la maison.
    REPRISE=1 python scene.py <dossier> <% taille> <échantillons> <travail> [...]
travaux : ouverture vol_mur vol_salon vol_wc regle (animations, IMAGES=a,b,pas pour un extrait)
          fixes (états de chaque pièce + profondeur) formats
"""
import json, math, os, sys
import bpy, numpy as np
from mathutils import Vector, Euler
ICI = os.path.dirname(os.path.abspath(__file__)); RAC = os.path.join(ICI, "..", ".."); D = bpy.data
sys.path[:0] = [ICI, os.path.join(RAC, "outils")]; import etats, minutage as M
arg = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:]
DOS, PCT, SPP, TRAVAUX = os.path.abspath(arg[0]), int(arg[1]), int(arg[2]), arg[3:]; os.makedirs(DOS, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(RAC, "maison-glebeau.blend")); s = bpy.context.scene; r = s.render
r.threads_mode = 'FIXED'; r.threads = int(os.environ.get("COEURS", os.cpu_count())); r.image_settings.media_type = 'IMAGE'
def lin(h): return tuple((lambda c: c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4)(int(h[i:i+2], 16)/255) for i in (1, 3, 5))+(1,)
def montrer(o, oui): o.hide_render = o.hide_viewport = not oui
def simple(nom, c, rough=.6, metal=0):
    m = D.materials.new(nom); m.use_nodes = True; p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = lin(c); p.inputs["Roughness"].default_value = rough; p.inputs["Metallic"].default_value = metal; return m
def maille(nom, v, f, mat, col=None, lisse=False):
    me = D.meshes.new(nom); me.from_pydata(v, [], f); me.materials.append(mat)
    if lisse: me.shade_smooth()
    o = D.objects.new(nom, me); (col or COL).objects.link(o); return o
def boite(nom, a, b, mat, col=None):
    v = [(x, y, z) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])]
    return maille(nom, v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)], mat, col)
COL = D.collections.new("FORMATS"); s.collection.children.link(COL)
# ------------------------------------------------------------------ le carreau : une seule teinte, un seul joint (2,5 mm)
def carreau(l, h, axes=(0, 1), org=(0., 0.), c1="#bcbbb7", c2="#b7b6b2"):      # c1, c2 : plus foncés là où il y a plus de jour, pour le même gris à l'écran
    m = D.materials["CARRELAGE Grès 60x60 béton clair"].copy(); m.name = f"FORMAT {l*100:.0f}x{h*100:.0f} {axes}{org}"; t = m.node_tree; N = t.nodes
    b = next(n for n in N if n.type == 'TEX_BRICK'); b.offset = 0; b.squash = 1
    b.inputs["Brick Width"].default_value = l; b.inputs["Row Height"].default_value = h; b.inputs["Mortar Size"].default_value = .00125
    g = N.new("ShaderNodeNewGeometry"); sp = N.new("ShaderNodeSeparateXYZ"); c = N.new("ShaderNodeCombineXYZ"); t.links.new(g.outputs["Position"], sp.inputs[0])
    for k in (0, 1):
        q = N.new("ShaderNodeMath"); q.operation = 'SUBTRACT'; q.inputs[1].default_value = org[k]-10*(l, h)[k]; t.links.new(sp.outputs[axes[k]], q.inputs[0]); t.links.new(q.outputs[0], c.inputs[k])
    for li in list(t.links):
        if li.from_node.type == 'MAPPING': d = li.to_socket; t.links.remove(li); t.links.new(c.outputs[0], d)
    a = N["Mix"]; a.inputs[6].default_value = lin(c1); a.inputs[7].default_value = lin(c2); N["Mix.002"].inputs[7].default_value = lin("#45433f"); return m
G10 = carreau(.1, .1, org=(M.BX-.05, M.BY-.05)); G60 = carreau(.6, .6, org=(M.SAL_X[0], 0), c1="#a09f9b", c2="#9c9b97"); G120 = carreau(1.2, 1.2, org=(M.SAL_X[0], 0), c1="#a09f9b", c2="#9c9b97")
W20 = carreau(.2, .2, org=(M.WC_X[0], M.WC_Y[0])); W60 = carreau(.6, .6, org=(M.WC_X[0], M.WC_Y[0]))
MN = carreau(.6, .3, (0, 2), (M.DX[0], 0)); MO = carreau(.6, .3, (1, 2), (M.DY[1], 0))
BLEU, CHAPE = D.materials["CHANTIER Étanchéité liquide (SPEC)"], D.materials["CHANTIER Chape brute"].copy()
def foncer(m, v):
    t = m.node_tree; e_ = t.nodes["Principled BSDF"].inputs["Base Color"]; h = t.nodes.new("ShaderNodeHueSaturation"); h.inputs["Value"].default_value = v; t.links.new(e_.links[0].from_socket, h.inputs["Color"]); t.links.new(h.outputs[0], e_)
foncer(CHAPE, .55)
def mat(o, m): D.objects[o].data.materials[0] = m if not isinstance(m, str) else D.materials[m]
# ------------------------------------------------------------------ préparation des pièces
s.frame_set(90); etats.mettre("avant"); etats.mettre("fini", ["SALLE-DE-BAIN", "SALON"])
for n in ("SDB_Paroi_douche", "SDB_Colonne_douche", "SDB_Etagere_douche", "SDB_Douche_Caniveau", "SDB_Douche_Sol", "Salon_Tapis", "Buanderie_Avant_Carton", "Buanderie_Avant_Tuyau_PVC", "Buanderie_Avant_Rampant", "Buanderie_Avant_Panne", "Buanderie_Avant_Hublot"):
    montrer(D.objects[n], False)
x0, x1, y0, y1 = *M.DX, *M.DY; b = .05; V = [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)]+[(M.BX+i*b, M.BY+j*b, -M.PENTE) for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
RECEVEUR = maille("Receveur_4_pentes", V, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)], BLEU)
INOX, NOIR = simple("Bonde inox", "#c9ccce", .35, .5), simple("Trou bonde", "#08090a", .5)
boite("Bonde", (M.BX-.048, M.BY-.048, -.03), (M.BX+.048, M.BY+.048, -M.PENTE+.001), INOX)
for i in range(5):
    for j in range(5):
        n = 14; c = (M.BX+(i-2)*.016, M.BY+(j-2)*.016); maille("Trou", [(c[0]+.0052*math.cos(6.283*k/n), c[1]+.0052*math.sin(6.283*k/n), -M.PENTE+.0016) for k in range(n)], [tuple(range(n))], NOIR)
# les WC : une petite pièce de 1,20 x 1,80 m derrière le salon
PB, CO = D.materials["Peinture - Blanc chaud"], D.materials["Structure - Coupe des murs"]; (a0, a1), (c0, c1) = M.WC_X, M.WC_Y; e = .07
def cloison(p, q): boite("Cloison_WC", (*p, -.01), (*q, 2.7), PB); boite("Arase_WC", (*p, 2.7), (*q, 2.704), CO)
cloison((a0-e, c0-e), (a0, c1+e)); cloison((a0, c0-e), (3.399, c0)); cloison((a0, c1), (3.399, c1+e))
SOL_WC = boite("Sol_WC", (a0, c0, .0), (3.399, c1, .004), CHAPE); mat("Buanderie_Mur_Est", PB)
w = D.objects["SDB_WC_suspendu"]; bpy.context.view_layer.update()
def bornes(o): P = np.array([o.matrix_world@Vector(c) for c in o.bound_box]); return P.min(0), P.max(0)
lo, hi = bornes(w); print("WC d'origine", lo.round(2), hi.round(2)); ouest = hi[0] > 8.6      # adossé au mur est -> demi-tour
wc = w.copy(); wc.name = "WC_petite_piece"; COL.objects.link(wc); wc.matrix_world = w.matrix_world.copy(); ANG = float(os.environ.get("WCROT", "-90"))
wc.rotation_euler = Euler((0, 0, w.rotation_euler.z+math.radians(ANG))); bpy.context.view_layer.update(); lo, hi = bornes(wc)
wc.location += Vector((a0-lo[0]+.001, (c0+c1)/2-(lo[1]+hi[1])/2, .004)); 
mw = D.lights.new("Jour_WC", 'AREA'); mw.energy = 16; mw.size = .8; lw = D.objects.new("Jour_WC", mw); COL.objects.link(lw); lw.location = (2.5, 1.8, 2.45); lw.visible_camera = False
# ------------------------------------------------------------------ états
def etat(sol_douche="nu", murs="nu", salon="nu", wc_="nu"):
    RECEVEUR.data.materials[0] = {"nu": BLEU, "10": G10}[sol_douche]
    for o in ("SDB_Douche_Mur_Nord", "SDB_Douche_Mur_Ouest"): mat(o, BLEU if murs == "nu" else (MN if "Nord" in o else MO))
    for o, m in (("SDB_Mur_Nord", MN), ("SDB_Mur_Ouest", MO), ("SDB_Mur_Est", MO), ("SDB_Mur_Sud", MN)): mat(o, "CHANTIER Plaque hydrofuge" if murs == "nu" else m)
    for o in ("SDB_Sol", "SDB_Sol_partie_seche_nord", "Entree_Seuil_SDB"): mat(o, CHAPE)
    mat("Salon_Sol", {"nu": CHAPE, "60": G60, "120": G120}[salon]); SOL_WC.data.materials[0] = {"nu": CHAPE, "20": W20, "60": W60}[wc_]
# ------------------------------------------------------------------ caméras
cd = D.cameras.new("Cam_Formats"); cam = D.objects.new("Cam_Formats", cd); COL.objects.link(cam); cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36; cd.clip_start = .03; cam.rotation_mode = 'QUATERNION'
def vers(p, c): return (Vector(c)-Vector(p)).to_track_quat('-Z', 'Y')
CAMS = {"douche": ((7.12, 5.95, 1.95), (6.36, 7.50, .08), 21), "murs": ((7.95, 5.55, 1.45), (6.42, 8.05, 1.22), 20),
        "salon": ((9.15, 3.95, 1.6), (4.9, 1.75, .75), 21), "wc": ((3.34, 1.8, 1.95), (2.15, 1.8, .45), 17)}
DEC = {"wc": -.078}
def cadre(n, z=1.): p, c, l = CAMS[n]; return Vector(p), vers(p, c), l*z, DEC.get(n, 0.)
def poser(p, q, l, d=0.): cd.shift_x = d; cam.location = p; cam.rotation_quaternion = q; cd.lens = l; s.camera = cam
doux = lambda u: (lambda x: x*x*x*(x*(6*x-15)+10))(min(max(u, 0), 1))
def vol(a, b, haut, plonge, arrive=1.):
    """D'une pièce à l'autre : si haut, la caméra passe au-dessus des murs en regardant vers le bas."""
    (pa, qa, la, da), (pb, qb, lb, db) = a, b
    def f(u):
        u = min(max(u, 0), 1); k = doux(u/arrive); p = pa.lerp(pb, k); q = qa.slerp(qb, k); l = la+(lb-la)*k
        if haut:
            c = math.sin(math.pi*u)**2; p = p+Vector((0, 0, haut*c)); d = q@Vector((0, 0, -1)); h = Vector((d.x, d.y, 0)).normalized(); i0 = math.asin(max(-1, min(1, d.z)))
            i = i0+(-math.radians(plonge)-i0)*c; q = (h*math.cos(i)+Vector((0, 0, math.sin(i)))).to_track_quat('-Z', 'Y')
        return p, q, l, da+(db-da)*k
    return f
def rendre(nom, pct=None, spp=None):
    if os.environ.get("REPRISE"):
        if os.path.exists(f"{DOS}/{nom}.png") or os.path.exists(f"{DOS}/{nom}.exr"): return
        try: os.close(os.open(f"{DOS}/{nom}.encours", os.O_CREAT | os.O_EXCL))
        except FileExistsError: return
    bpy.context.view_layer.update(); spots(); r.resolution_percentage = pct or PCT; s.cycles.samples = spp or SPP; r.image_settings.file_format = 'PNG'; r.filepath = f"{DOS}/{nom}.png"; bpy.ops.render.render(write_still=True); print("fait", nom, flush=True)
def numeros(a, b): i = os.environ.get("IMAGES"); n = range(round(a*M.IPS), round(b*M.IPS)); return [k for k in n if k in range(*map(int, i.split(",")))] if i else n
def pose_flou(f, u, du):        # clés sur 3 images pour un vrai flou de bougé
    for k, fr in ((-1, 199), (0, 200), (1, 201)):
        poser(*f(u+k*du)); cam.keyframe_insert("location", frame=fr); cam.keyframe_insert("rotation_quaternion", frame=fr); cd.keyframe_insert("lens", frame=fr); cd.keyframe_insert("shift_x", frame=fr)
    s.frame_set(200)
def fixe(): cam.animation_data_clear(); cd.animation_data_clear(); r.use_motion_blur = False
def animer(nom, bornes_, f):
    r.use_motion_blur = os.environ.get('FLOU', '1') == '1'; n = (bornes_[1]-bornes_[0])*M.IPS
    for k in numeros(*bornes_): pose_flou(f, (k-bornes_[0]*M.IPS)/n, 1/n); rendre(f"v_{k:04d}")
    fixe()
s.cycles.max_bounces, s.cycles.diffuse_bounces, s.cycles.glossy_bounces = 5, 3, 3      # même réglage partout : pas de saut de lumière entre deux plans
TOIT = D.collections["TOIT (amovible)"]
def toit_invisible():
    for o in TOIT.all_objects: o.visible_camera = False
    p = CO.node_tree.nodes["Principled BSDF"]; p.inputs["Emission Color"].default_value = lin("#cfcac0"); p.inputs["Emission Strength"].default_value = .55     # dessus des murs : clair même toit fermé
def spots():          # leur dos noir se verrait d'en haut : visibles seulement quand la caméra est sous le plafond
    for n in ("Spots_SDB", "Spots_Salon"): D.objects[n].visible_camera = cam.matrix_world.translation.z < 2.49
def profondeur(nom):
    m = D.materials.get("Z") or D.materials.new("Z"); m.use_nodes = True; N = m.node_tree.nodes; N.clear(); c = N.new("ShaderNodeCameraData"); e_ = N.new("ShaderNodeEmission"); o = N.new("ShaderNodeOutputMaterial")
    m.node_tree.links.new(c.outputs["View Z Depth"], e_.inputs["Strength"]); m.node_tree.links.new(e_.outputs[0], o.inputs[0]); vl = bpy.context.view_layer; vl.material_override = m
    g = (s.view_settings.view_transform, s.view_settings.look, s.cycles.use_denoising, s.cycles.filter_width); s.cycles.use_denoising = False; s.cycles.filter_width = .01; s.cycles.use_adaptive_sampling = False
    im = r.image_settings; r.resolution_percentage = 100; s.cycles.samples = 1; im.file_format = 'OPEN_EXR'; im.color_depth = '32'; r.filepath = f"{DOS}/{nom}.exr"; bpy.ops.render.render(write_still=True)
    a = D.images.load(r.filepath); q = np.empty(a.size[0]*a.size[1]*4, np.float32); a.pixels.foreach_get(q); np.save(f"{DOS}/{nom}.npy", q.reshape(a.size[1], a.size[0], 4)[::-1, :, 0]); os.remove(r.filepath)
    vl.material_override = None; s.view_settings.view_transform, s.cycles.use_denoising, s.cycles.filter_width = g[0], g[2], g[3]; s.view_settings.look = g[1]; s.cycles.use_adaptive_sampling = True; im.file_format = 'PNG'; im.color_depth = '8'; print("fait", nom, flush=True)
def camera_json():
    d = {}
    for n in CAMS:
        poser(*cadre(n)); bpy.context.view_layer.update(); d[n] = dict(vue=[list(l) for l in cam.matrix_world.inverted()], f=cd.lens/36, dec=cd.shift_x)
    json.dump(d, open(f"{DOS}/cameras.json", "w"))
def cadrer_bord(pts, m=.015):
    from bpy_extras.object_utils import world_to_camera_view as wv
    bpy.context.view_layer.update(); c = [wv(s, cam, Vector(p)) for p in pts]; r.use_border = True; r.use_crop_to_border = False
    r.border_min_x, r.border_max_x = max(0, min(p.x for p in c)-m), min(1, max(p.x for p in c)+m); r.border_min_y, r.border_max_y = max(0, min(p.y for p in c)-m), min(1, max(p.y for p in c)+m)
# ------------------------------------------------------------------ la règle de 2 m, posée sur les 120x120
RX, RY, RA = 6.25, 2.75, math.radians(112)
def regle(z):
    o = D.objects.get("Regle_2m")
    if not o:
        o = boite("Regle_2m", (-1, -.045, 0), (1, .045, .022), simple("Règle alu", "#e9b400", .4)); 
        for x in range(-9, 10):
            g = boite("grad", (x/10-.002, .0 if x % 5 else -.03, .0221), (x/10+.002, .043, .0226), NOIR); g.parent = o
    o.location = (RX, RY, z); o.rotation_euler.z = RA; return o
# ------------------------------------------------------------------ les 4 formats vus de dessus, même échelle : 4 carrés de 1,20 m
def formats():
    c0_ = (-40., 0.); g = .10; boite("Fond", (-46, -6, -.05), (-34, 6, 0), simple("Fond formats", "#3a3c40", .8)); J = simple("Joint", "#45433f", .9)
    for (l, h), (i, j) in (((.1, .1), (0, 1)), ((.3, .6), (1, 1)), ((.6, .6), (0, 0)), ((1.2, 1.2), (1, 0))):
        ox, oy = c0_[0]+(i-1)*(1.2+g)+g/2, c0_[1]+(j-1)*(1.2+g)+g/2; m = carreau(l, h, org=(ox, oy), c1="#a7a6a2", c2="#a3a29e"); boite("Joints", (ox, oy, 0), (ox+1.2, oy+1.2, .008), J)
        for a in range(round(1.2/l)):
            for b_ in range(round(1.2/h)):
                q = boite("Carreau", (ox+a*l+.00125, oy+b_*h+.00125, 0), (ox+(a+1)*l-.00125, oy+(b_+1)*h-.00125, .010), m); bv = q.modifiers.new("b", 'BEVEL'); bv.width = .0012; bv.segments = 2
    cd.type = 'ORTHO'; cd.ortho_scale = 2.60*1920/1000; poser(Vector((c0_[0], c0_[1]-M_DEC, 6)), Vector((0, 0, -1)).to_track_quat('-Z', 'Y'), 50); rendre("formats", 100, 96); cd.type = 'PERSP'
M_DEC = (960-890)/1000*2.60*-1           # la grille est centrée à 890 px du haut
# ------------------------------------------------------------------ travaux
if "ouverture" in TRAVAUX:
    etat(); ouv = D.objects["Cam_Ouverture_salle-de-bain"]; n = (M.OUV[1]-M.OUV[0])*M.IPS; pb, qb, lb, _ = cadre("douche")
    def im(k):          # 0 à 3 s : le toit se soulève et on approche ; 3 à 5 s : plongée
        t = max(k, 0)/M.IPS; return min(1+49*(t/3) if t < 3 else 50+34*(t-3)/2, 84)
    def f(k):
        q = im(k); s.frame_set(int(q), subframe=q-int(q)); k_ = doux((q-52)/32); w_ = ouv.matrix_world; return w_.translation.lerp(pb, k_), w_.to_quaternion().slerp(qb, k_), ouv.data.lens*(1-k_)+lb*k_
    toits = [o for o in TOIT.all_objects if o.animation_data]+([D.objects["TOIT"]] if D.objects["TOIT"].animation_data and "TOIT" not in [o.name for o in TOIT.all_objects] else [])
    r.use_motion_blur = False
    for k in numeros(*M.OUV): poser(*f(k)); rendre(f"v_{k:04d}")
    s.frame_set(90)
if TRAVAUX == ["ouverture"]: sys.exit()
s.frame_set(90); bpy.context.view_layer.update(); toit_invisible()
Z = M.ZOOM
if "vol_mur" in TRAVAUX: etat("10"); animer("mur", M.VOL_MUR, vol(cadre("douche", Z["douche"]), cadre("murs"), 0, 0))
if "vol_salon" in TRAVAUX: etat("10", "30"); animer("salon", M.VOL_SALON, vol(cadre("murs", Z["murs"]), cadre("salon"), 3.2, 58))
if "vol_wc" in TRAVAUX: etat("10", "30", "120"); regle(.001); animer("wc", M.VOL_WC, vol(cadre("salon", Z["salon"]), cadre("wc"), 3.0, 58, .86))
if "fixes" in TRAVAUX or "essai" in TRAVAUX:
    P_, Q_ = (110, 72) if "fixes" in TRAVAUX else (PCT, SPP); camera_json()
    for c, e_, n in (("douche", ("nu",), "douche_nu"), ("douche", ("10",), "douche_10"), ("murs", ("10",), "murs_nu"), ("murs", ("10", "30"), "murs_30"), ("salon", ("10", "30"), "salon_nu"), ("salon", ("10", "30", "60"), "salon_60"),
                     ("salon", ("10", "30", "120"), "salon_120"), ("wc", ("10", "30", "120", "nu"), "wc_nu"), ("wc", ("10", "30", "120", "20"), "wc_20"), ("wc", ("10", "30", "120", "60"), "wc_60")):
        etat(*e_); poser(*cadre(c)); rendre(n, P_, Q_)
        if n.endswith("_nu") and not os.path.exists(f"{DOS}/z_{c}.npy"): profondeur("z_"+c)
if "spots" in TRAVAUX:          # reprise du spot de la salle de bain sur les plans fixes déjà calculés
    r.use_border = True; r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = .26, .43, .76, .84
    for e_, n in ((("10",), "murs_nu"), (("10", "30"), "murs_30")): etat(*e_); poser(*cadre("murs")); rendre(n+"_spot", PCT, SPP)
    r.use_border = False
if "regle" in TRAVAUX:
    etat("10", "30", "120"); poser(*cadre("salon")); cadrer_bord([(RX+a*math.cos(RA)*1.1+c, RY+a*math.sin(RA)*1.1+c, z) for a in (-1, 1) for c in (-.15, .15) for z in (0, .5)]); n = round((M.REGLE[1]-M.REGLE[0])*M.IPS)
    for j in range(n+1):
        u = j/n; regle(.001+.45*(1-u*u)); rendre(f"r_{j:02d}", PCT, SPP)
    r.use_border = False
if "formats" in TRAVAUX: formats()
