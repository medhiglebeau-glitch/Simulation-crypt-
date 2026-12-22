"""Images 3D de l'esquisse « étanchéité ». N'enregistre jamais la maison.
    blender -b -P explications/etancheite_images.py -- <dossier> <% taille> <échantillons> <plan> [<plan>...]
plans : fini brut primaire bandes couche1 couche2 coupe_sans coupe_avec plongee
        coupe_sans_sec coupe_avec_sec (sans eau)  degats entree_tache (ce qui arrive sans étanchéité)
"""
import json, math, os, sys
import bpy
from mathutils import Vector
ICI = os.path.dirname(os.path.abspath(__file__)); D = bpy.data
arg = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:]
DOS, PCT, SPP, PLANS = os.path.abspath(arg[0]), int(arg[1]), int(arg[2]), arg[3:]
os.makedirs(DOS, exist_ok=True)

def lin(h): return tuple((lambda c: c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4)(int(h[i:i+2], 16)/255) for i in (1, 3, 5))+(1,)
def teinte(base, nom, a, b, bornes=None):
    m = D.materials[base].copy(); m.name = nom
    r = next(n for n in m.node_tree.nodes if n.type == 'VALTORGB').color_ramp.elements
    r[0].color, r[1].color = lin(a), lin(b)
    if bornes: r[0].position, r[1].position = bornes
    return m
def simple(nom, c, rough=.6, alpha=1, emi=0):
    m = D.materials.new(nom); m.use_nodes = True; p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = lin(c); p.inputs["Roughness"].default_value = rough; p.inputs["Alpha"].default_value = alpha
    p.inputs["Emission Color"].default_value = lin(c); p.inputs["Emission Strength"].default_value = emi; return m
def boite(nom, a, b, mat, col):
    v = [(x, y, z) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])]
    me = D.meshes.new(nom); me.from_pydata(v, [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]); me.materials.append(mat)
    o = D.objects.new(nom, me); col.objects.link(o); return o
def rendre(s, nom):
    # REPRISE=1 : saute les images déjà faites, et permet à plusieurs calculs de se partager le travail
    if os.environ.get("REPRISE"):
        if os.path.exists(os.path.join(DOS, nom+".png")): return
        try: os.close(os.open(os.path.join(DOS, nom+".encours"), os.O_CREAT | os.O_EXCL))
        except FileExistsError: return
    r = s.render; r.threads_mode = 'FIXED'; r.threads = int(os.environ.get("COEURS", os.cpu_count())); r.resolution_percentage = PCT; s.cycles.samples = SPP; r.image_settings.media_type = 'IMAGE'; r.image_settings.file_format = 'PNG'
    r.filepath = os.path.join(DOS, nom+".png"); bpy.ops.render.render(write_still=True, scene=s.name); print("fait", nom, flush=True)

# ---------------------------------------------------------------- la douche
def douche():
    bpy.ops.wm.open_mainfile(filepath=os.path.join(ICI, "..", "maison-glebeau.blend"))
    s = bpy.context.scene; s.frame_set(90); s.render.use_motion_blur = False
    cd = D.cameras.new("Cam_Etancheite"); cam = D.objects.new("Cam_Etancheite", cd); D.collections["CAMERAS"].objects.link(cam)
    cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36; cd.lens = 22; cd.clip_start = .05
    cam.location = (7.85, 5.35, 1.5); cam.rotation_euler = (Vector((6.3, 8.0, 1.12))-cam.location).to_track_quat('-Z', 'Y').to_euler()
    s.camera = cam
    spec = D.materials["CHANTIER Étanchéité liquide (SPEC)"]
    mats = dict(primaire=teinte(spec.name, "Primaire", "#c99a8c", "#dcb8ab"), couche1=teinte(spec.name, "SPEC 1re couche", "#cdb3aa", "#86b6ca", (.38, .56)), couche2=spec, bande=simple("Bande d'étanchéité", "#e9e6dc", .9))
    x, yn, y0, x1 = 5.74+.0102, 8.32-.0102, 6.62, 7.0; e = .0022; l = .07; c = D.collections["SALLE-DE-BAIN - Chantier"]
    B = [boite("Bande", *q, mats["bande"], c) for q in [   # épaisseurs différentes : pas de faces confondues
        ((x, yn-e, 0), (x+l, yn, 2.5)), ((x, yn-l, 0), (x+e, yn, 2.5)),                        # angle vertical
        ((x, y0, -.012), (x+e*1.3, yn, l)), ((x, yn-e*1.3, -.012), (x1-.002, yn, l)),                         # pied des murs
        ((x1-l, yn-e*1.6, 0), (x1-.001, yn, 2.5)), ((x, y0+.001, 0), (x+e*1.6, y0+l, 2.5)),                      # limites de la zone
        ((x, 7.45-.17, 1.02), (x+e, 7.45+.17, 1.18)), ((x, 7.45-.08, 2.07), (x+e, 7.45+.08, 2.23))]]   # sorties d'eau
    # bande au sol le long des murs : suit la pente du receveur
    me = D.meshes.new("Bande_sol"); me.from_pydata([(x, y0, .002), (x+l, y0, .002), (x+l, yn-.18, -.0155), (x, yn-.18, -.0155)], [], [(0, 1, 2, 3)]); me.materials.append(mats["bande"])
    o = D.objects.new("Bande_sol", me); c.objects.link(o); B.append(o)
    D.objects["SDB_Bandes_etancheite"].hide_render = True
    zone = [D.objects[n] for n in ("SDB_Douche_Sol", "SDB_Douche_Mur_Nord", "SDB_Douche_Mur_Ouest")]
    def etat(nom):
        for o in zone:
            o.data.materials[0] = {"brut": D.materials["CHANTIER Chape brute" if "Sol" in o.name else "CHANTIER Plaque hydrofuge"], "bandes": mats["primaire"]}.get(nom) or mats[nom]
        for o in B:
            o.hide_render = nom in ("brut", "primaire"); o.data.materials[0] = mats[nom] if nom.startswith("couche") else mats["bande"]
    for p in [p for p in PLANS if p in ("brut", "primaire", "bandes", "couche1", "couche2")]: etat(p); rendre(s, p)
    if "plongee" in PLANS:
        etat("brut"); s.camera = D.objects["Cam_Ouverture_salle-de-bain"]; s.render.use_motion_blur = True
        for f in range(*map(int, os.environ.get("IMAGES", "1,91").split(","))): s.frame_set(f); rendre(s, f"plongee_{f:03d}")
    if {"fini", "degats", "entree_tache"} & set(PLANS):
        s.frame_set(90); s.camera = cam; s.render.use_motion_blur = False
        for o in D.collections["SALLE-DE-BAIN - A CARRELER"].objects: o.data.materials[0] = D.materials[o["finition"]]
        D.collections["SALLE-DE-BAIN - Chantier"].hide_render = True; D.objects["Ampoule_SDB"].hide_render = True
        fi = D.collections["FINITIONS (cachées)"]; fi.hide_render = False
        for o in fi.objects: o.hide_render = "SDB" not in o.name
        if "fini" in PLANS: rendre(s, "fini")
        if "degats" in PLANS: degats(s, c); rendre(s, "degats")
        if "entree_tache" in PLANS: tache_entree(s, cam); rendre(s, "entree_tache")

# ---------------------------------------------------------------- les dégâts
class Noeuds:
    """Salit un matériau existant : mélange une couleur par-dessus la sienne."""
    def __init__(s, mat, nom): s.m = mat.copy(); s.m.name = nom; s.t = s.m.node_tree; s.p = s.t.nodes["Principled BSDF"]; s.uv = s.n("TexCoord").outputs["UV"]
    def n(s, t, **k):
        nd = s.t.nodes.new("ShaderNode"+t)
        for a, v in k.items(): setattr(nd, a, v)
        return nd
    def math(s, op, a, b=0.0):
        nd = s.n("Math", operation=op)
        for i, x in enumerate((a, b)):
            if isinstance(x, (int, float)): nd.inputs[i].default_value = x
            else: s.t.links.new(x, nd.inputs[i])
        return nd.outputs[0]
    def bruit(s, ech, det=5):
        nd = s.n("TexNoise"); nd.inputs["Scale"].default_value = ech; nd.inputs["Detail"].default_value = det; s.t.links.new(s.uv, nd.inputs["Vector"]); return nd.outputs[0]
    def pente(s, x, a, b):
        nd = s.n("MapRange", interpolation_type='SMOOTHSTEP'); s.t.links.new(x, nd.inputs[0]); nd.inputs[1].default_value = a; nd.inputs[2].default_value = b; return nd.outputs[0]
    def axes(s): nd = s.n("SeparateXYZ"); s.t.links.new(s.uv, nd.inputs[0]); return nd.outputs[0], nd.outputs[1]
    def salir(s, fac, coul):
        e = s.p.inputs["Base Color"]; m = s.n("Mix", data_type='RGBA'); m.inputs[7].default_value = lin(coul)
        if e.is_linked: s.t.links.new(e.links[0].from_socket, m.inputs[6])
        else: m.inputs[6].default_value = e.default_value
        s.t.links.new(fac, m.inputs[0]); s.t.links.new(m.outputs[2], e)
def degats(s, c):
    import random; rg = random.Random(5)
    for nom in ("SDB_Douche_Mur_Nord", "SDB_Douche_Mur_Ouest", "SDB_Douche_Sol"):
        o = D.objects[nom]; k = Noeuds(o.data.materials[0], "Dégâts "+nom); u, v = k.axes()
        joint = next(n for n in k.t.nodes if n.type == 'TEX_BRICK').outputs["Fac"]
        bas = 1.0 if "Sol" in nom else k.pente(k.math('ADD', v, k.math('MULTIPLY', k.bruit(1.6), -1.1)), 1.0, -.1)
        moisi = k.math('MULTIPLY', k.pente(k.bruit(7), .42, .60), bas)
        k.salir(k.math('MULTIPLY', moisi, .45), "#5b5a3c"); k.salir(k.math('MULTIPLY', k.math('MULTIPLY', joint, bas), .95), "#17180f")
        k.salir(k.math('MULTIPLY', k.pente(k.bruit(38, 2), .62, .68), moisi), "#14150e"); o.data.materials[0] = k.m
    c2 = D.collections["LUMIERES"]; trou = simple("Colle mouillée", "#5d564b", .5); car = D.materials[D.objects["SDB_Douche_Mur_Nord"]["finition"]]
    x, y = 5.74+.0105, 8.32-.0105
    for i, j in ((3, 3), (4, 3), (4, 4), (3, 4), (5, 3), (4, 5), (8, 1), (8, 2)):       # carreaux tombés, mur nord
        boite("Trou", (5.74+i*.1+.002, y-.0012, -.02+j*.1+.002), (5.74+i*.1+.098, y, -.02+j*.1+.098), trou, c2)
    for i, j in ((9, 4), (10, 4), (10, 5), (11, 4), (10, 3)):
        boite("Trou", (x, 6.62+i*.1+.002, -.02+j*.1+.002), (x+.0012, 6.62+i*.1+.098, -.02+j*.1+.098), trou, c2)
    vert = simple("Carreau tombé", "#7fa898", .15)
    for i in range(11):
        o = boite("Carreau_tombe", (-.048, -.048, 0), (.048, .048, .009), vert if i % 3 else trou, c2)
        o.location = (rg.uniform(5.95, 6.75), rg.uniform(7.45, 8.05), .004+.006*(i % 3)); o.rotation_euler = (rg.uniform(-.12, .12), rg.uniform(-.12, .12), rg.uniform(0, 3))
def tache_entree(s, cam):
    """Le mur de l'entrée, juste derrière la douche."""
    D.collections["ENTREE - Chantier"].hide_render = True
    for o in D.collections["ENTREE - A CARRELER"].objects:
        if "finition" in o: o.data.materials[0] = D.materials[o["finition"]]
    D.objects["Entree_Plinthes"].hide_render = False
    o = D.objects["Entree_Mur_Est"]; k = Noeuds(o.data.materials[0], "Mur humide"); u, v = k.axes()
    d = k.math('SQRT', k.math('ADD', k.math('POWER', k.math('MULTIPLY', k.math('SUBTRACT', u, .85), 1.15), 2.0), k.math('POWER', k.math('MULTIPLY', v, .85), 2.0)))
    d = k.math('ADD', d, k.math('MULTIPLY', k.math('SUBTRACT', k.bruit(2.2, 7), .5), 1.1))
    k.salir(k.math('MULTIPLY', k.pente(d, 1.12, .95), .42), "#a88f5e"); k.salir(k.math('MULTIPLY', k.math('MULTIPLY', k.pente(d, 1.10, 1.04), k.pente(d, .93, 1.04)), .55), "#7c6238")
    k.salir(k.math('MULTIPLY', k.math('MULTIPLY', k.pente(d, .85, .35), k.pente(k.bruit(26, 4), .52, .62)), .9), "#23241a"); o.data.materials[0] = k.m
    cam.location = (3.72, 6.0, 1.45); cam.rotation_euler = (Vector((5.62, 7.35, .95))-cam.location).to_track_quat('-Z', 'Y').to_euler()

# ---------------------------------------------------------------- la coupe du mur
def coupe(avec, eau=True):
    bpy.ops.wm.read_factory_settings(use_empty=True); s = bpy.context.scene; c = s.collection
    s.render.engine = 'CYCLES'; s.cycles.use_denoising = True; s.render.resolution_x, s.render.resolution_y = 1080, 1920; s.view_settings.view_transform = 'AgX'
    w = D.worlds.new("w"); s.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = lin("#dfe4e6"); w.node_tree.nodes["Background"].inputs[1].default_value = .7
    P, K, T, J, SP, EAU, H2 = (simple(*a) for a in [("plaque", "#93b09d", .9), ("colle", "#8d8a84", .95), ("carreau", "#ece7dc", .2), ("joint", "#b9b2a4", .9), ("spec", "#2f7fae", .4), ("eau", "#1287e8", .15, 1, .5), ("humide", "#3f6b78", .5)])
    y1 = 1.5; h = 3.1; e = .07 if avec else 0
    boite("plaque", (0, 0, 0), (.55, y1, h), P, c)
    if avec: boite("spec", (.55, -.004, 0), (.55+e, y1, h), SP, c)
    a, b, j = .55+e, .75+e, .09; boite("colle", (a, 0, 0), (b, y1, h), K, c); ep = .34
    for i in range(3):
        z = i*1.04
        boite("carreau", (b, 0, z), (b+ep, .72, z+.95), T, c); boite("carreau", (b, .81, z), (b+ep, y1, z+.95), T, c)
        if i < 2: boite("joint", (b, .002, z+.95), (b+ep-.03, y1, z+1.04), J, c)
    boite("joint", (b, .72, 0), (b+ep-.03, .81, h-.07), J, c)
    def tube(pts, r, mat, fleche=True):
        cu = D.curves.new("t", 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.use_fill_caps = True; sp = cu.splines.new('POLY'); sp.points.add(len(pts)-1)
        for q, p in zip(sp.points, pts): q.co = (*p, 1)
        cu.materials.append(mat); c.objects.link(D.objects.new("t", cu))
        if fleche:
            d = (Vector(pts[-1])-Vector(pts[-2])).normalized(); me = D.meshes.new("f"); n = 24; q = d.orthogonal().normalized(); q2 = d.cross(q); o = Vector(pts[-1])
            V = [o+(q*math.cos(t)+q2*math.sin(t))*r*2.6 for t in [2*math.pi*k/n for k in range(n)]]+[o+d*r*5]
            me.from_pydata(V, [], [(k, (k+1) % n, n) for k in range(n)]+[tuple(range(n))[::-1]]); me.materials.append(mat); c.objects.link(D.objects.new("f", me))
    xf = b+ep; y = -.035
    for z in (.995, 2.035) if eau else ():
        tube([(xf+.55, y, z+.32), (xf+.12, y, z+.05), (xf-.02, y, z), (a+(.12 if avec else .02), y, z)], .028, EAU, avec)
        if avec: tube([(a+.045, y, z-.05), (a+.045, y, z-.55)], .028, EAU)
        else:
            tube([(a, y, z), (.30, y, z-.12), (.24, y, z-.45)], .028, EAU)
            n = 48; V = [(.30+.21*math.cos(t)*(1+.12*math.sin(3*t)), -.004, z-.28+.42*math.sin(t)*(1+.1*math.sin(4*t+1))) for t in [2*math.pi*k/n for k in range(n)]]
            me = D.meshes.new("tache"); me.from_pydata(V, [], [tuple(range(n))]); me.materials.append(H2); c.objects.link(D.objects.new("tache", me))
    cd = D.cameras.new("c"); cam = D.objects.new("c", cd); c.objects.link(cam); cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36; cd.lens = 57
    cam.location = (3.3, -7.2, 2.6); cam.rotation_euler = (Vector((.72, .3, 1.82))-cam.location).to_track_quat('-Z', 'Y').to_euler(); s.camera = cam
    for loc, en, t in (((4, -4, 5), 420, 2.5), ((-4, -5, 3), 160, 3)):
        l = D.lights.new("l", 'AREA'); l.energy = en; l.size = t; o = D.objects.new("l", l); c.objects.link(o); o.location = loc; o.rotation_euler = (Vector((.5, 0, 1.5))-o.location).to_track_quat('-Z', 'Y').to_euler()
    from bpy_extras.object_utils import world_to_camera_view as wv
    bpy.context.view_layer.update()
    pts = {"Plaque": (.27, 0, .25), "Étanchéité": (.55+e/2, 0, 1.72), "Colle": ((a+b)/2, 0, .25), "Joint": (b+ep-.03, .4, .995), "Carreau": (b+ep, .4, .45)}
    if not avec: pts.pop("Étanchéité")
    nom = ("coupe_avec" if avec else "coupe_sans")+("" if eau else "_sec")
    json.dump({k: (lambda q: (q.x, 1-q.y))(wv(s, cam, Vector(v))) for k, v in pts.items()}, open(os.path.join(DOS, nom+".json"), "w"))
    rendre(s, nom)
if any(not p.startswith("coupe") for p in PLANS): douche()
if "coupe_sans" in PLANS: coupe(False)
if "coupe_avec" in PLANS: coupe(True)
if "coupe_sans_sec" in PLANS: coupe(False, False)
if "coupe_avec_sec" in PLANS: coupe(True, False)
