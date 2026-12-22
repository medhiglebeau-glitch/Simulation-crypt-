"""Construit maison-glebeau.blend de zéro (Blender 5.2 LTS ou plus récent).

    blender -b -P outils/construire_maison.py
    (ou : python outils/construire_maison.py   si le module bpy est installé)

ATTENTION : écrase maison-glebeau.blend. À ne relancer que pour repartir
de la maison d'origine. Unités : mètres. X = est, Y = nord, Z = haut.
"""
import math, os, random, sys
from contextlib import contextmanager
import bpy, bmesh
import numpy as np
from mathutils import Matrix, Vector

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SORTIE = os.path.join(RACINE, "maison-glebeau.blend")
random.seed(44); np.random.seed(44)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.name = "Maison Glebeau"
bpy.context.preferences.edit.keyframe_new_interpolation_type = 'LINEAR'

# ------------------------------------------------------------------ dimensions
LX, LY, H = 12.36, 8.32, 2.50      # intérieur
E, HM = 0.30, 2.70                 # épaisseur murs ext., arase des murs
XA, XC, XD, YB = 3.40, 5.62, 8.74, 4.80   # faces ouest/sud des cloisons
C = 0.12                           # épaisseur cloisons
SOL_EXT = -0.12
HX0, HX1, HY0, HY1 = LX+E, 17.06, -1.10, 4.70    # chambre (aile est) : intérieur
JX0, JX1, JY0, JY1 = 0, 4.42, -6.10, -E    # chambre 2 (aile sud-ouest) : intérieur

# ------------------------------------------------------------------ collections
COL = {}
def collection(nom, parent=None, couleur='NONE'):
    c = bpy.data.collections.new(nom)
    (parent or sc.collection).children.link(c)
    c.color_tag = couleur
    COL[nom] = c
    return c

collection("TOIT (amovible)", couleur='COLOR_01')
collection("STRUCTURE")
PIECES = ["SALLE-DE-BAIN", "SALON", "CUISINE", "ENTREE", "BUANDERIE", "TERRASSE", "CHAMBRE", "CHAMBRE-2"]
for p in PIECES:
    r = collection(p, couleur='COLOR_04')
    collection(p + " - A CARRELER", r, 'COLOR_02')
    collection(p + " - Mobilier", r)
collection("PLAFONDS")
collection("JARDIN")
collection("LUMIERES")
collection("CAMERAS", couleur='COLOR_05')
collection("MODELES (cachés)")

CIBLE = ["STRUCTURE"]
@contextmanager
def dans(nom):
    CIBLE.append(nom)
    try: yield
    finally: CIBLE.pop()

CAPTURE = []
def lier(ob):
    COL[CIBLE[-1]].objects.link(ob)
    if CAPTURE: CAPTURE[-1].append(ob)
    return ob

@contextmanager
def groupe(nom, origine=None):
    """Tout ce qui est créé dedans devient un seul objet nommé `nom`."""
    CAPTURE.append([])
    try: yield
    finally: obs = CAPTURE.pop()
    bm = bmesh.new(); mats = []
    uvn = bm.loops.layers.uv.new("UVMap")
    for o in obs:
        me = o.data; idx = []
        for m in me.materials:
            if m not in mats: mats.append(m)
            idx.append(mats.index(m))
        n = len(bm.faces)
        me.transform(o.matrix_basis)
        bm.from_mesh(me)
        bm.faces.ensure_lookup_table()
        for f in bm.faces[n:]:
            f.material_index = idx[f.material_index] if idx else 0
    if origine is None:
        xs = [v.co for v in bm.verts]
        origine = ((min(v.x for v in xs)+max(v.x for v in xs))/2,
                   (min(v.y for v in xs)+max(v.y for v in xs))/2, min(v.z for v in xs))
    bm.transform(Matrix.Translation(-Vector(origine)))
    me = bpy.data.meshes.new(nom); bm.to_mesh(me); bm.free()
    for m in mats: me.materials.append(m)
    for o in obs:
        d = o.data; bpy.data.objects.remove(o); bpy.data.meshes.remove(d)
    ob = bpy.data.objects.new(nom, me); ob.location = origine
    return lier(ob)

# ------------------------------------------------------------------ matériaux
def lin(h):
    """'#rrggbb' -> linéaire RGBA"""
    v = [int(h[i:i+2], 16)/255 for i in (1, 3, 5)]
    return tuple(c/12.92 if c <= .04045 else ((c+.055)/1.055)**2.4 for c in v) + (1,)

class Mat:
    def __init__(s, nom):
        s.m = bpy.data.materials.new(nom); s.m.use_nodes = True
        s.t = s.m.node_tree; s.p = s.t.nodes["Principled BSDF"]
        s.out = s.t.nodes["Material Output"]
    def n(s, typ, **kw):
        nd = s.t.nodes.new("ShaderNode" + typ)
        for k, v in kw.items(): setattr(nd, k, v)
        return nd
    def l(s, a, b): s.t.links.new(a, b)
    def val(s, nd, **kw):
        for k, v in kw.items(): nd.inputs[k.replace('_', ' ')].default_value = v
        return nd
    def coord(s, sortie="Object", echelle=(1, 1, 1)):
        mp = s.n("Mapping"); mp.inputs["Scale"].default_value = echelle
        s.l(s.n("TexCoord").outputs[sortie], mp.inputs["Vector"]); return mp.outputs[0]
    def bruit(s, vec, scale, detail=4, rough=.55, w=None):
        nd = s.n("TexNoise"); s.val(nd, Scale=scale, Detail=detail, Roughness=rough)
        if vec is not None: s.l(vec, nd.inputs["Vector"])
        if w is not None: nd.noise_dimensions = '4D'; s.l(w, nd.inputs["W"])
        return nd.outputs[0]
    def rampe(s, fac, stops):
        r = s.n("ValToRGB"); e = r.color_ramp.elements
        while len(e) < len(stops): e.new(.5)
        for el, (p, c) in zip(e, stops): el.position = p; el.color = lin(c) if isinstance(c, str) else c
        s.l(fac, r.inputs[0]); return r.outputs[0]
    def melange(s, fac, a, b, mode='MIX'):
        m = s.n("Mix", data_type='RGBA', blend_type=mode)
        for i, x in ((0, fac), (6, a), (7, b)):
            if isinstance(x, (int, float, tuple)): m.inputs[i].default_value = x
            elif isinstance(x, str): m.inputs[i].default_value = lin(x)
            else: s.l(x, m.inputs[i])
        return m.outputs[2]
    def relief(s, h, force=.2, dist=.01, normal=None):
        b = s.n("Bump"); s.val(b, Strength=force, Distance=dist); s.l(h, b.inputs["Height"])
        if normal is not None: s.l(normal, b.inputs["Normal"])
        s.l(b.outputs[0], s.p.inputs["Normal"]); return b.outputs[0]
    def base(s, c, rough=.5, metal=0):
        if isinstance(c, str): s.p.inputs["Base Color"].default_value = lin(c)
        else: s.l(c, s.p.inputs["Base Color"])
        s.val(s.p, Roughness=rough, Metallic=metal); return s

def uni(nom, c, rough=.5, metal=0, grain=0, sheen=0, coat=0):
    m = Mat(nom).base(c, rough, metal)
    if grain: m.relief(m.bruit(m.coord(), 1/grain, 3), .25, grain*.4)
    if sheen: m.val(m.p, **{"Sheen_Weight": sheen})
    if coat: m.val(m.p, **{"Coat_Weight": coat, "Coat_Roughness": .08})
    return m.m

def bois(nom, a, b, axe=0, rough=.45):
    m = Mat(nom); e = [14, 14, 14]; e[axe] = 1.1
    v = m.coord("Object", e)
    f = m.bruit(v, 1.6, 6, .62)
    m.base(m.rampe(f, [(.3, a), (.7, b)]), rough); m.relief(f, .12, .004); return m.m

def carreau(nom, l, h, joint, c1, c2, cj, rough=.35, decal=0.0, veines=0, echelle_veines=3,
            relief=0, bosse=0, coat=0, bois_=False, tons=("#7d6348", "#e2c7a0")):
    """Carrelage en taille réelle : les UV des surfaces à carreler sont en mètres."""
    m = Mat(nom); uv = m.coord("UV")
    b = m.n("TexBrick", offset=decal, offset_frequency=2, squash=1.0, label="FORMAT DU CARREAU")
    m.val(b, Scale=1, Mortar_Size=joint/2, Mortar_Smooth=.15, Brick_Width=l, Row_Height=h)
    b.inputs["Color1"].default_value = (0, 0, 0, 1); b.inputs["Color2"].default_value = (1, 1, 1, 1)
    b.inputs["Mortar"].default_value = (.5, .5, .5, 1); m.l(uv, b.inputs["Vector"])
    alea = m.n("SeparateColor"); m.l(b.outputs["Color"], alea.inputs[0]); alea = alea.outputs[0]
    w = m.n("Math", operation='MULTIPLY'); m.l(alea, w.inputs[0]); w.inputs[1].default_value = 37
    if bois_:
        f = m.bruit(m.coord("UV", (1.2, 16, 1)), 1.5, 7, .62, w.outputs[0])
        tex = m.rampe(f, [(.28, c1), (.72, c2)])
        tex = m.melange(.28, tex, m.rampe(alea, [(0, tons[0]), (1, tons[1])]))
    else:
        tex = m.melange(alea, c1, c2)
        if veines:
            f = m.bruit(uv, echelle_veines, 8, .6, w.outputs[0])
            tex = m.melange(veines, tex, m.rampe(f, [(.3, "#8c877e"), (.5, "#ffffff"), (.75, "#cfc8bc")]), 'MULTIPLY')
    m.base(m.melange(b.outputs["Fac"], tex, cj), rough)
    r = m.n("MapRange"); m.l(b.outputs["Fac"], r.inputs[0])
    r.inputs[3].default_value = rough; r.inputs[4].default_value = .9
    m.l(r.outputs[0], m.p.inputs["Roughness"])
    inv = m.n("Math", operation='SUBTRACT'); inv.inputs[0].default_value = 1; m.l(b.outputs["Fac"], inv.inputs[1])
    nrm = None
    if bosse:   # zellige : surface ondulée, chaque carreau différent
        nrm = m.relief(m.bruit(uv, 16, 2, .5, w.outputs[0]), bosse, .02)
    elif relief:
        nrm = m.relief(m.bruit(uv, 90, 5, .6), relief, .002)
    m.relief(inv.outputs[0], .6, .002, nrm)
    if coat: m.val(m.p, **{"Coat_Weight": coat, "Coat_Roughness": .05})
    return m.m

def image_ciment():
    """Carreau de ciment 20x20 dessiné en code (étoile à 8 branches)."""
    n = 512; y, x = np.mgrid[0:n, 0:n]/(n-1)*2-1
    r = np.hypot(x, y); a = np.arctan2(y, x)
    creme, bleu, ocre, gris = [np.array(lin(c)[:3]) for c in ("#e9e2d3", "#2f4a5c", "#c98a4b", "#a9b3b3")]
    img = np.empty((n, n, 3)); img[:] = creme
    etoile = np.minimum(np.maximum(abs(x), abs(y)), (abs(x)+abs(y))/math.sqrt(2)) < .60
    img[etoile] = bleu
    img[r < .43] = creme
    img[r < .33*(.62+.38*np.cos(4*a)**2)] = ocre
    img[r < .07] = creme
    cx, cy = 1-abs(x), 1-abs(y); rc = np.hypot(cx, cy)
    img[rc < .50] = gris; img[rc < .40] = creme; img[rc < .27] = bleu; img[rc < .12] = creme
    img[np.maximum(abs(x), abs(y)) > .988] = np.array(lin("#b9b2a5")[:3])
    srgb = np.where(img <= .0031308, img*12.92, 1.055*np.clip(img, 0, 1)**(1/2.4)-.055)
    im = bpy.data.images.new("carreau-ciment-20x20", n, n)
    im.pixels.foreach_set(np.dstack([srgb, np.ones((n, n))]).astype(np.float32).ravel())
    im.pack(); return im

def ciment(nom):
    m = Mat(nom); t = m.n("TexImage", image=image_ciment()); m.l(m.coord("UV", (5, 5, 1)), t.inputs[0])
    f = m.bruit(m.coord("UV"), 9, 6)
    m.base(m.melange(.35, t.outputs[0], m.rampe(f, [(.3, "#bdb6aa"), (.7, "#ffffff")]), 'MULTIPLY'), .55)
    return m.m

def verre(nom, teinte="#f4fbf9", rough=0.0):
    """Verre d'architecture : laisse passer la lumière sans bruit."""
    m = Mat(nom); t = m.t
    tr = m.n("BsdfTransparent"); tr.inputs[0].default_value = lin(teinte)
    gl = m.n("BsdfGlossy"); gl.inputs["Roughness"].default_value = max(rough, .01)
    fr = m.n("Fresnel"); fr.inputs[0].default_value = 1.45
    geo = m.n("NewGeometry"); av = m.n("Math", operation='SUBTRACT'); av.inputs[0].default_value = 1
    m.l(geo.outputs["Backfacing"], av.inputs[1])
    f2 = m.n("Math", operation='MULTIPLY'); m.l(fr.outputs[0], f2.inputs[0]); m.l(av.outputs[0], f2.inputs[1])
    mx = m.n("MixShader"); m.l(f2.outputs[0], mx.inputs[0]); m.l(tr.outputs[0], mx.inputs[1]); m.l(gl.outputs[0], mx.inputs[2])
    m.l(mx.outputs[0], m.out.inputs[0]); t.nodes.remove(m.p); return m.m

def lumineux(nom, c, force):
    m = Mat(nom); m.p.inputs["Base Color"].default_value = lin(c)
    m.p.inputs["Emission Color"].default_value = lin(c); m.p.inputs["Emission Strength"].default_value = force
    return m.m

def feuillage(nom, a, b):
    m = Mat(nom); g = m.n("NewGeometry")
    m.base(m.rampe(g.outputs["Random Per Island"], [(0, a), (1, b)]), .6)
    tl = m.n("BsdfTranslucent"); tl.inputs[0].default_value = lin(b)
    mx = m.n("MixShader"); mx.inputs[0].default_value = .3
    m.l(m.p.outputs[0], mx.inputs[1]); m.l(tl.outputs[0], mx.inputs[2]); m.l(mx.outputs[0], m.out.inputs[0])
    return m.m

def ardoise():
    m = Mat("Toit - Ardoise"); g = m.n("NewGeometry")
    c = m.rampe(g.outputs["Random Per Island"], [(0, "#3a3d41"), (.5, "#4b4e52"), (1, "#626567")])
    f = m.bruit(m.coord(), 25, 5); m.base(c, .48); m.relief(f, .25, .004); return m.m

def enduit():
    m = Mat("Facade - Enduit clair"); v = m.coord()
    f = m.bruit(v, .9, 4)
    m.base(m.rampe(f, [(.3, "#e6decf"), (.7, "#f1ebdf")]), .92); m.relief(m.bruit(v, 130, 4), .35, .004); return m.m

M = dict(
    enduit=enduit(), ardoise=ardoise(),
    pierre=uni("Facade - Pierre claire", "#cfc3ac", .85, grain=.03),
    peinture=uni("Peinture - Blanc chaud", "#ece8e0", .75),
    peinture_sauge=uni("Peinture - Vert sauge", "#a9b5a2", .75),
    peinture_sable=uni("Peinture - Sable", "#d9c8b0", .75),
    peinture_gris=uni("Peinture - Gris clair", "#cfd0cd", .8),
    coupe=uni("Structure - Coupe des murs", "#f3f1ec", .8),
    blanc=uni("Blanc satiné", "#f2f1ee", .35), ceram=uni("Céramique blanche", "#f7f7f5", .08, coat=.5),
    anthra=uni("Alu anthracite", "#2f3336", .4, .3), noir=uni("Métal noir", "#141414", .38, .4),
    inox=uni("Inox", "#c9cbcc", .25, 1), laiton=uni("Laiton brossé", "#b98d4f", .3, 1),
    chrome=uni("Chrome", "#e6e8ea", .07, 1), miroir=uni("Miroir", "#eef1f1", .01, 1),
    bleu=uni("Volets - Bleu gris", "#5b7686", .55), zinc=uni("Zinc", "#9da3a6", .4, .8),
    chene=bois("Bois - Chêne", "#a87f52", "#cda878"), chene_v=bois("Bois - Chêne (vertical)", "#a87f52", "#cda878", 2),
    chene_y=bois("Bois - Chêne (y)", "#a87f52", "#cda878", 1),
    noyer=bois("Bois - Noyer", "#4e3423", "#7a563b"), teck=bois("Bois - Teck", "#8b6340", "#b58a5e"),
    osb=bois("Bois - Contreplaqué", "#b99561", "#d8b983", 1, .7),
    tissu=uni("Tissu - Lin beige", "#cbbfab", .95, grain=.003, sheen=.3), tissu2=uni("Tissu - Bleu nuit", "#33475a", .95, grain=.003, sheen=.3),
    tissu3=uni("Tissu - Terracotta", "#b9623b", .95, grain=.003, sheen=.3), tapis=uni("Tapis - Laine écrue", "#ded5c4", 1, grain=.012, sheen=.4),
    serviette=uni("Serviette", "#e9e4da", 1, grain=.004, sheen=.4), voile=None,
    verre=verre("Vitrage"), paroi=verre("Verre de douche", "#eaf5f2"),
    facade_cuisine=uni("Cuisine - Façade vert profond", "#4a5f55", .45), plan=uni("Cuisine - Plan de travail", "#ded9d0", .25),
    terre=uni("Terre cuite", "#b5673f", .8, grain=.02), terreau=uni("Terreau", "#33261c", 1, grain=.02),
    gravier=None, herbe_sol=uni("Terre et mousse", "#728046", 1, grain=.05),
    herbe=feuillage("Herbe", "#7b9a45", "#aebf6c"), feuille=feuillage("Feuillage", "#54763a", "#8fab58"),
    feuille2=feuillage("Feuillage olivier", "#66775a", "#93a27f"), tronc=uni("Ecorce", "#5d4b3a", .95, grain=.03),
    ecran=uni("Ecran TV", "#0a0b0d", .12), carton=uni("Carton", "#b48a5c", .9), sac=uni("Sac papier", "#d8d3c6", .9),
    orange=uni("Orange Glebeau", "#f07d1a", .45), ampoule=lumineux("Ampoule", "#ffe2b8", 6), papier=uni("Affiche", "#efe9dd", .8),
    brique=carreau("Cheminee - Brique", .22, .065, .01, "#8f4a33", "#b0654a", "#cbbda6", .9, .5, relief=.5),
)
def _voile():
    m = Mat("Voilage"); d = m.n("BsdfDiffuse"); d.inputs[0].default_value = lin("#f5f2ea")
    t = m.n("BsdfTranslucent"); t.inputs[0].default_value = lin("#f5f2ea"); a = m.n("MixShader"); a.inputs[0].default_value = .55
    m.l(d.outputs[0], a.inputs[1]); m.l(t.outputs[0], a.inputs[2]); m.l(a.outputs[0], m.out.inputs[0]); return m.m
M["voile"] = _voile()
def _gravier():
    m = Mat("Gravier"); v = m.n("TexVoronoi"); v.inputs["Scale"].default_value = 38; m.l(m.coord(), v.inputs["Vector"])
    s = m.n("SeparateColor"); m.l(v.outputs["Color"], s.inputs[0])
    m.base(m.rampe(s.outputs[0], [(0, "#a3967f"), (.5, "#c6baa3"), (1, "#ddd3c0")]), .95); m.relief(v.outputs["Distance"], .9, .015); return m.m
M["gravier"] = _gravier()

# Carrelages posés par défaut (tous en taille réelle, modifiables ou remplaçables)
T = dict(
    sdb_sol=carreau("CARRELAGE Grès 60x60 pierre grise", .6, .6, .003, "#a8a49b", "#b2aea5", "#8b8880", .42, 0, .55, 2.2, relief=.15),
    sdb_mur=carreau("CARRELAGE Faïence 60x120 marbre clair", .6, 1.2, .002, "#e9e6df", "#efece6", "#cfcac0", .18, 0, .32, 1.3),
    zellige=carreau("CARRELAGE Zellige 10x10 vert d'eau", .1, .1, .003, "#4f7d72", "#8fb5a4", "#d9d6cb", .12, 0, bosse=.35, coat=.4),
    mosaique=carreau("CARRELAGE Mosaïque 5x5 grise", .05, .05, .003, "#8f8d86", "#a9a69d", "#c5c1b8", .5, 0, relief=.2),
    parquet=carreau("CARRELAGE Grès imitation bois 20x120", 1.2, .2, .002, "#97744f", "#c9a67c", "#8a7255", .42, .33, bois_=True),
    cuisine=carreau("CARRELAGE Grès 60x60 béton clair", .6, .6, .003, "#c4bfb5", "#cdc8bf", "#a9a49a", .4, 0, .3, 2.0, relief=.12),
    credence=carreau("CARRELAGE Zellige 10x10 blanc cassé", .1, .1, .003, "#e2d9c8", "#f3eee3", "#cfc6b6", .12, 0, bosse=.35, coat=.4),
    ciment=ciment("CARRELAGE Carreau de ciment 20x20"),
    buanderie=carreau("CARRELAGE Grès technique 30x30 gris", .3, .3, .004, "#83868a", "#8d9094", "#6b6d70", .55, 0, .35, 30, relief=.2),
    terrasse=carreau("CARRELAGE Dalle 60x60 pierre beige", .6, .6, .005, "#c9b797", "#d6c6a8", "#a99a80", .7, 0, .5, 2.4, relief=.5),
    parement=carreau("CARRELAGE Parement pierre", .4, .1, .004, "#b7a688", "#d9cbb0", "#8f8168", .85, .5, .6, 5, relief=1.0),
)

# ------------------------------------------------------------------ géométrie
def maillage(nom, verts, faces, mat, uv=None, loc=(0, 0, 0), lisse=False):
    me = bpy.data.meshes.new(nom); me.from_pydata(verts, [], faces)
    if uv:
        lay = me.uv_layers.new(name="UVMap")
        for lo in me.loops: lay.data[lo.index].uv = uv[lo.vertex_index]
    me.materials.append(mat)
    if lisse: me.shade_smooth()
    ob = bpy.data.objects.new(nom, me); ob.location = loc
    return lier(ob)

def boite(nom, a, b, mat, bis=.004, rot=0, pivot=None):
    a, b = Vector([min(p) for p in zip(a, b)]), Vector([max(p) for p in zip(a, b)])
    d = b-a; c = (a+b)/2
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.scale(bm, vec=d, verts=bm.verts)
    bis = min(bis, min(d)*.45)
    if bis > 0: bmesh.ops.bevel(bm, geom=bm.edges[:], offset=bis, segments=2 if bis < .02 else 4, profile=.5, affect='EDGES')
    me = bpy.data.meshes.new(nom); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    if bis >= .02: me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(40))
    ob = bpy.data.objects.new(nom, me); ob.location = c
    if rot:
        R = Matrix.Rotation(math.radians(rot), 4, 'Z'); p = Vector(pivot or c)
        ob.matrix_basis = Matrix.Translation(p) @ R @ Matrix.Translation(c-p)
    return lier(ob)

def cyl(nom, p, r, h, mat, axe='Z', r2=None, n=32):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=n, radius1=r, radius2=r if r2 is None else r2, depth=h)
    me = bpy.data.meshes.new(nom); bm.to_mesh(me); bm.free(); me.materials.append(mat)
    me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(40))
    ob = bpy.data.objects.new(nom, me)
    R = {'Z': Matrix(), 'X': Matrix.Rotation(math.pi/2, 4, 'Y'), 'Y': Matrix.Rotation(-math.pi/2, 4, 'X')}[axe]
    ob.matrix_basis = Matrix.Translation(Vector(p)) @ R @ Matrix.Translation((0, 0, h/2))
    return lier(ob)

def tube(nom, pts, r, mat, coins=0):
    """Tube le long d'une ligne brisée, coins arrondis."""
    cu = bpy.data.curves.new(nom, 'CURVE'); cu.dimensions = '3D'; cu.bevel_depth = r; cu.bevel_resolution = 4; cu.use_fill_caps = True
    P = [Vector(p) for p in pts]; Q = [P[0]]
    for i in range(1, len(P)-1):
        if coins:
            a = P[i]+(P[i-1]-P[i]).normalized()*coins; b = P[i]+(P[i+1]-P[i]).normalized()*coins
            Q += [a.lerp(P[i], t).lerp(P[i].lerp(b, t), t) for t in np.linspace(0, 1, 7)]
        else: Q.append(P[i])
    Q.append(P[-1]); s = cu.splines.new('POLY'); s.points.add(len(Q)-1)
    for q, v in zip(s.points, Q): q.co = (*v, 1)
    tmp = bpy.data.objects.new("tmp", cu); sc.collection.objects.link(tmp)
    dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp); bpy.data.curves.remove(cu)
    me.name = nom; me.materials.clear(); me.materials.append(mat); me.shade_smooth()
    return lier(bpy.data.objects.new(nom, me))

def coussin(nom, c, d, mat, rot=(0, 0, 0), exp=.38, creux=.012):
    """Coussin : superellipsoïde légèrement froissé."""
    N, K = 40, 24; v = []; graine = random.random()*9
    f = lambda x, e: math.copysign(abs(x)**e, x)
    for i in range(K+1):
        ph = -math.pi/2+math.pi*i/K
        for j in range(N):
            th = 2*math.pi*j/N
            p = Vector((f(math.cos(ph), exp)*f(math.cos(th), exp)*d[0]/2, f(math.cos(ph), exp)*f(math.sin(th), exp)*d[1]/2, f(math.sin(ph), .8)*d[2]/2))
            o = creux*math.sin(9*p.x+graine)*math.sin(8*p.y+2*graine)*(1 if d[2] < .4 else .3)
            v.append(p+Vector((0, 0, o if p.z > 0 else 0)))
    F = [(i*N+j, i*N+(j+1) % N, (i+1)*N+(j+1) % N, (i+1)*N+j) for i in range(K) for j in range(N)]
    me = bpy.data.meshes.new(nom); me.from_pydata(v, [], F); me.materials.append(mat); me.shade_smooth()
    bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(nom, me); ob.location = c; ob.rotation_euler = [math.radians(a) for a in rot]
    ob.matrix_basis = Matrix.LocRotScale(ob.location, ob.rotation_euler, None)
    return lier(ob)

def panneau(nom, org, u, w, h, ep, mat, trous=(), v=(0, 0, 1), uv0=(0, 0), mat_bord=None):
    """Plaque rectangulaire percée. `org` = coin bas, `u` = sens de la largeur ;
    l'épaisseur part du côté normal = u x v. UV en mètres. trous = (u0, u1, v0, v1)."""
    U, V = Vector(u), Vector(v); N = U.cross(V)
    us = sorted({0, w, *[min(max(t[i], 0), w) for t in trous for i in (0, 1)]})
    vs = sorted({0, h, *[min(max(t[i], 0), h) for t in trous for i in (2, 3)]})
    plein = lambda i, j: 0 <= i < len(us)-1 and 0 <= j < len(vs)-1 and not any(
        t[0] < (us[i]+us[i+1])/2 < t[1] and t[2] < (vs[j]+vs[j+1])/2 < t[3] for t in trous)
    verts, faces, uvs, mi = [], [], [], []
    def q(pts, bord=0):
        k = len(verts)
        for a, b, c in pts: verts.append(U*a+V*b+N*c); uvs.append((a+uv0[0]+(c if bord == 2 else 0), b+uv0[1]+(c if bord == 1 else 0)))
        faces.append((k, k+1, k+2, k+3)); mi.append(1 if bord and mat_bord else 0)
    for i in range(len(us)-1):
        for j in range(len(vs)-1):
            if not plein(i, j): continue
            a, b, c, d = us[i], us[i+1], vs[j], vs[j+1]
            q([(a, c, ep), (b, c, ep), (b, d, ep), (a, d, ep)])
            q([(b, c, 0), (a, c, 0), (a, d, 0), (b, d, 0)])
            if not plein(i-1, j): q([(a, c, 0), (a, c, ep), (a, d, ep), (a, d, 0)], 2)
            if not plein(i+1, j): q([(b, c, ep), (b, c, 0), (b, d, 0), (b, d, ep)], 2)
            if not plein(i, j-1): q([(a, c, 0), (b, c, 0), (b, c, ep), (a, c, ep)], 1)
            if not plein(i, j+1): q([(a, d, ep), (b, d, ep), (b, d, 0), (a, d, 0)], 1)
    ob = maillage(nom, verts, faces, mat, uvs, org)
    if mat_bord: ob.data.materials.append(mat_bord); ob.data.polygons.foreach_set("material_index", mi)
    return ob

# Surfaces à carreler ---------------------------------------------------------
def sol(piece, nom, x0, y0, x1, y1, mat, z=0.0, ep=.01):
    with dans(piece + " - A CARRELER"):
        return panneau(nom, (x0, y0, z-ep), (1, 0, 0), x1-x0, y1-y0, ep, mat, v=(0, 1, 0))
def mur(piece, nom, cote, fixe, a, b, z0, z1, mat, ouv=(), ep=.01):
    """cote = mur N/S/E/O de la pièce ; fixe = position de la paroi ; a..b = étendue ;
    ouv = ouvertures (a0, a1, z0, z1) en coordonnées de la maison."""
    d = {'N': ((a, fixe), (1, 0, 0), 1), 'S': ((b, fixe), (-1, 0, 0), -1),
         'O': ((fixe, a), (0, 1, 0), 1), 'E': ((fixe, b), (0, -1, 0), -1)}[cote]
    org, u, s = d
    tr = [((o[0]-a, o[1]-a) if s > 0 else (b-o[1], b-o[0])) + (o[2]-z0, o[3]-z0) for o in ouv]
    tr = [(t0-(1 if t0 <= 0 else 0), t1, v0-(1 if v0 <= 0 else 0), v1) for t0, t1, v0, v1 in tr]
    with dans(piece + " - A CARRELER"):
        return panneau(nom, (*org, z0), u, b-a, z1-z0, ep, mat, tr)

# ------------------------------------------------------------------ ouvertures
BAIE = (5.4, 8.4, 0, 2.15); F_SAL_S = (10.2, 11.6, .9, 2.15); P_J = (3.62, 4.34, 0, 2.05); F_J = (1.55, 2.75, .82, 2.05)
P_CH = (.70, 1.55, 0, 2.05); F_CH1 = (2.35, 3.35, .82, 2.05); F_CH2 = (-.35, .65, .82, 2.05); F_CUI_E = (6.0, 7.2, 1.0, 2.15); F_CUI_N = (10.2, 11.4, 1.15, 2.15)
F_SDB = (7.45, 8.15, 1.2, 2.15); P_ENT = (3.95, 5.25, 0, 2.15); P_GAR = (1.15, 1.98, 0, 2.05)
P_AE = (5.3, 6.15, 0, 2.05); PASS = (4.1, 5.1, 0, 2.15); OUV_CUI = (9.3, 11.7, 0, 2.25); P_SDB = (5.1, 5.93, 0, 2.05)

# ------------------------------------------------------------------ structure
def murext(nom, org, u, w, trous): 
    return panneau(nom, (*org, -.3), u, w, HM+.3, E, M["enduit"], [(a, b, c+.3, d+.3) for a, b, c, d in trous])
dec = lambda o, d: (o[0]+d, o[1]+d, o[2], o[3])
inv = lambda o, w: (w-o[1], w-o[0], o[2], o[3])
W, D = LX+2*E, LY+2*E
murext("Mur_ext_Sud", (-E, 0), (1, 0, 0), W, [dec(BAIE, E), dec(F_SAL_S, E), (P_J[0]+E, P_J[1]+E, -.1, P_J[3])])
murext("Mur_ext_Est", (LX, 0), (0, 1, 0), LY, [(*P_CH[:2], -.1, P_CH[3]), F_CUI_E])
murext("Mur_ext_Nord", (LX+E, LY), (-1, 0, 0), W, [inv(dec(o, E), W) for o in (F_CUI_N, F_SDB, P_ENT, P_GAR)])
murext("Mur_ext_Ouest", (0, LY), (0, -1, 0), LY, [])
def cloison(nom, org, u, w, trous): panneau(nom, (*org, -.05), u, w, HM+.05, C, M["coupe"], [(a, b, c-.1 if c <= 0 else c+.05, d+.05) for a, b, c, d in trous])
cloison("Cloison_Buanderie", (XA, 0), (0, 1, 0), LY, [P_AE])
cloison("Cloison_Salon_Nord", (XA+C, YB+C), (1, 0, 0), LX-XA-C, [dec(PASS, -XA-C), dec(OUV_CUI, -XA-C)])
cloison("Cloison_Entree_SDB", (XC, YB+C), (0, 1, 0), LY-YB-C, [dec(P_SDB, -YB-C)])
cloison("Cloison_SDB_Cuisine", (XD, YB+C), (0, 1, 0), LY-YB-C, [])
boite("Dalle_beton", (-.29, -.29, -.35), (LX+.29, LY+.29, -.04), M["pierre"], 0)
# arase : dessus propre des murs quand le toit est levé
for n, a, b in [("S", (-E, -E), (LX+E, 0)), ("N", (-E, LY), (LX+E, LY+E)), ("O", (-E, 0), (0, LY)), ("E", (LX, 0), (LX+E, LY)),
                ("A", (XA, 0), (XA+C, LY)), ("B", (XA+C, YB), (LX, YB+C)), ("C", (XC, YB+C), (XC+C, LY)), ("D", (XD, YB+C), (XD+C, LY))]:
    boite("Arase_"+n, (*a, HM), (*b, HM+.012), M["coupe"], 0)

# menuiseries : tout est décrit dans le repère du mur (axe s le long du mur)
def P(axe, s, prof, z): return (s, prof, z) if axe == 'x' else (prof, s, z)
def fenetre(nom, axe, o, ext, sens, vantaux=2, mat="anthra", volets=True, porte=False):
    """ext = nu extérieur ; sens = +1 si l'extérieur est du côté positif."""
    a, b, z0, z1 = o; y = ext-sens*.14; t = .055; mt = M[mat]
    bx = lambda s0, s1, h0, h1, p0, p1, m, bi=.004: boite("p", P(axe, s0, p0, h0), P(axe, s1, p1, h1), m, bi)
    with groupe(nom):
        for s0, s1, h0, h1 in [(a, a+t, z0, z1), (b-t, b, z0, z1), (a, b, z1-t, z1), (a, b, z0, z0+(.03 if porte else t))]:
            bx(s0, s1, h0, h1, y-.04, y+.04, mt)
        L = (b-a-2*t)/vantaux
        for i in range(vantaux):
            s0, s1 = a+t+i*L, a+t+(i+1)*L; h0, h1 = z0+(.03 if porte else t), z1-t; e = .045; p = y+(.012*(-1)**i if porte else 0)
            for q in [(s0, s0+e, h0, h1), (s1-e, s1, h0, h1), (s0, s1, h0, h0+e), (s0, s1, h1-e, h1)]: bx(*q, p-.025, p+.025, mt)
            bx(s0+e, s1-e, h0+e, h1-e, p-.004, p+.004, M["verre"], 0)
        s = (a+b)/2-(.04 if vantaux % 2 == 0 else 0)
        bx(s, s+.02, 1.02 if porte else (z0+z1)/2-.06, 1.2 if porte else (z0+z1)/2+.06, y-sens*.03, y-sens*.06, M["inox"])
    with groupe(nom+"_encadrement"):
        g = .14; p0, p1 = ext-sens*.02, ext+sens*.025
        bx(a-g, a, z0, z1+g, p0, p1, M["pierre"], .008); bx(b, b+g, z0, z1+g, p0, p1, M["pierre"], .008); bx(a, b, z1, z1+g, p0, p1, M["pierre"], .008)
        if z0 > 0:
            bx(a-g, b+g, z0-.07, z0, ext-sens*.12, ext+sens*.06, M["pierre"], .008)
            bx(a, b, z0-.001, z0+.022, y-sens*.05, ext-sens*.312, M["blanc"])
    if volets:
        with groupe(nom+"_volets"):
            lv = (b-a)/2
            for s0 in (a-g-lv-.02, b+g+.02):
                n = 5
                for i in range(n): bx(s0+i*lv/n, s0+(i+1)*lv/n-.003, z0-.02, z1, ext+sens*.03, ext+sens*.058, M["bleu"], .004)
                for h in (z0+.2, z1-.25): bx(s0+.02, s0+lv-.02, h, h+.09, ext+sens*.058, ext+sens*.08, M["bleu"])
fenetre("Salon_Baie_vitree", 'x', BAIE, -E, -1, 2, porte=True, volets=False)
fenetre("Salon_Fenetre_Sud", 'x', F_SAL_S, -E, -1)
fenetre("Cuisine_Fenetre_Est", 'y', F_CUI_E, LX+E, 1)
fenetre("Cuisine_Fenetre_Nord", 'x', F_CUI_N, LY+E, 1); fenetre("SDB_Fenetre", 'x', F_SDB, LY+E, 1, 1, volets=False)
with groupe("Porte_entree"):
    y = LY+.14; a, b = P_ENT[:2]; f = 4.95
    for q in [(a, a+.05, 0, 2.15), (b-.05, b, 0, 2.15), (f-.025, f+.025, 0, 2.15), (a, b, 2.1, 2.15)]: boite("p", (q[0], y-.05, q[2]), (q[1], y+.05, q[3]), M["anthra"])
    boite("p", (a+.05, y-.03, .012), (f-.025, y+.03, 2.1), M["bleu"], .006)
    for i in range(3): boite("p", (a+.2, y-.036, .35+i*.55), (f-.18, y+.036, .75+i*.55), M["verre"] if i == 2 else M["bleu"], .01)
    boite("p", (f+.025, y-.005, .02), (b-.05, y+.005, 2.1), M["verre"], 0)
    tube("p", [(a+.13, y-.03, 1.05), (a+.13, y-.09, 1.05), (a+.25, y-.09, 1.05)], .01, M["inox"], .02)
def porte(nom, axe, o, p0, p1, charniere, angle):
    a, b, _, h = o
    with groupe(nom+"_huisserie"):
        for s0, s1, z0, z1 in [(a-.05, a+.012, 0, h+.05), (b-.012, b+.05, 0, h+.05), (a-.05, b+.05, h-.012, h+.05)]:
            boite("p", P(axe, s0, p0-.022, z0), P(axe, s1, p1+.022, z1), M["blanc"])
    if angle is None: return
    with groupe(nom+"_vantail"):
        px = p1 if angle*(1 if charniere == a else -1) < 0 else p0
        s0, s1 = a+.015, b-.015
        kw = dict(rot=angle, pivot=P(axe, charniere, px, 0))
        boite("p", P(axe, s0, px-.02, .008), P(axe, s1, px+.02, h-.015), M["blanc"], .003, **kw)
        sp = b-.09 if charniere == a else a+.09
        for d in (-.05, .05): boite("p", P(axe, sp-.06, px+d-.008, 1.02), P(axe, sp+.06, px+d+.008, 1.04), M["noir"], .005, **kw)
porte("Porte_buanderie_entree", 'y', P_AE, XA, XA+C, 6.15, None)
with groupe("Porte_buanderie_entree_vantail"):
    boite("p", (XA+.03, P_AE[0]+.015, .008), (XA+.07, P_AE[1]-.015, 2.035), M["blanc"], .003)
    for x in (XA-.01, XA+.11): boite("p", (x-.01, 5.38, 1.02), (x+.01, 5.5, 1.04), M["noir"])
porte("Porte_SDB", 'y', P_SDB, XC, XC+C, 5.1, -84)
porte("Passage_entree_salon", 'x', PASS, YB, YB+C, 0, None); porte("Passage_cuisine_salon", 'x', OUV_CUI, YB, YB+C, 0, None)

# ------------------------------------------------------------------ surfaces à carreler
x0s, x0e, x0b, x0c, yn = XA+C, XA+C, XC+C, XD+C, YB+C
S, B_, K, N_, G = PIECES[1], PIECES[0], PIECES[2], PIECES[3], PIECES[4]
DX, DY = 7.0, 6.62     # douche : angle nord-ouest, x < DX et y > DY
sol(B_, "SDB_Sol", x0b, yn, XD, DY, T["sdb_sol"]); sol(B_, "SDB_Sol_partie_seche_nord", DX, DY, XD, LY, T["sdb_sol"])
# receveur à carreler, en pente vers le caniveau (contre le mur nord)
with dans(B_+" - A CARRELER"):
    w_, l_ = DX-x0b, LY-DY; pr = [(0, 0), (l_-.18, -.018), (l_-.11, -.018), (l_, -.012)]
    maillage("SDB_Douche_Sol", [(x, y, z) for y, z in pr for x in (0, w_)], [(0, 1, 3, 2), (4, 5, 7, 6)], T["mosaique"], [(x, y) for y, z in pr for x in (0, w_)], (x0b, DY, 0))
with dans(B_+" - Mobilier"), groupe("SDB_Douche_Caniveau"):
    boite("p", (x0b+.02, LY-.18, -.03), (DX-.02, LY-.11, -.018), M["noir"], 0)
    boite("p", (x0b+.03, LY-.172, -.02), (DX-.03, LY-.118, -.012), M["inox"], .001)
mur(B_, "SDB_Douche_Mur_Nord", 'N', LY, x0b, DX, -.02, H, T["zellige"]); mur(B_, "SDB_Douche_Mur_Ouest", 'O', x0b, DY, LY, -.02, H, T["zellige"])
mur(B_, "SDB_Mur_Nord", 'N', LY, DX, XD, 0, H, T["sdb_mur"], [F_SDB]); mur(B_, "SDB_Mur_Est", 'E', XD, yn, LY, 0, H, T["sdb_mur"])
mur(B_, "SDB_Mur_Sud", 'S', yn, x0b, XD, 0, H, T["sdb_mur"]); mur(B_, "SDB_Mur_Ouest", 'O', x0b, yn, DY, 0, H, T["sdb_mur"], [P_SDB])
sol(S, "Salon_Sol", x0s, 0, LX, YB, T["parquet"])
mur(S, "Salon_Mur_Nord", 'N', YB, x0s, LX, 0, H, M["peinture"], [PASS, OUV_CUI]); mur(S, "Salon_Mur_Sud", 'S', 0, x0s, LX, 0, H, M["peinture"], [BAIE, F_SAL_S, P_J])
mur(S, "Salon_Mur_Est", 'E', LX, 0, YB, 0, H, M["peinture"], [P_CH]); mur(S, "Salon_Mur_Ouest", 'O', x0s, 0, YB, 0, H, M["peinture_sauge"])
sol(K, "Cuisine_Sol", x0c, yn, LX, LY, T["cuisine"]); sol(K, "Cuisine_Seuil", OUV_CUI[0]+.012, YB, OUV_CUI[1]-.012, yn, T["cuisine"])
mur(K, "Cuisine_Mur_Nord", 'N', LY, x0c, LX, 0, H, M["peinture"], [F_CUI_N]); mur(K, "Cuisine_Mur_Ouest", 'O', x0c, yn, LY, 0, H, M["peinture"])
mur(K, "Cuisine_Mur_Est", 'E', LX, yn, LY, 0, H, M["peinture"], [F_CUI_E]); mur(K, "Cuisine_Mur_Sud", 'S', yn, x0c, LX, 0, H, M["peinture"], [OUV_CUI])
mur(K, "Cuisine_Credence_Nord", 'N', LY-.01, x0c+.01, LX-.01, .92, 1.52, T["credence"], [F_CUI_N], .008)
mur(K, "Cuisine_Credence_Ouest", 'O', x0c+.01, 5.62, LY-.01, .92, 1.52, T["credence"], (), .008)
sol(N_, "Entree_Sol", x0e, yn, XC, LY, T["ciment"]); sol(N_, "Entree_Seuil_salon", PASS[0]+.012, YB, PASS[1]-.012, yn, T["parquet"])
sol(N_, "Entree_Seuil_SDB", XC, P_SDB[0]+.012, x0b, P_SDB[1]-.012, T["sdb_sol"]); sol(N_, "Entree_Seuil_buanderie", XA, P_AE[0]+.012, XA+C, P_AE[1]-.012, T["buanderie"])
mur(N_, "Entree_Mur_Nord", 'N', LY, x0e, XC, 0, H, M["peinture"], [P_ENT]); mur(N_, "Entree_Mur_Sud", 'S', yn, x0e, XC, 0, H, M["peinture"], [PASS])
mur(N_, "Entree_Mur_Ouest", 'O', x0e, yn, LY, 0, H, M["peinture_sable"], [P_AE]); mur(N_, "Entree_Mur_Est", 'E', XC, yn, LY, 0, H, M["peinture"], [P_SDB])
sol(G, "Buanderie_Sol", 0, 0, XA, LY, T["buanderie"])
mur(G, "Buanderie_Mur_Nord", 'N', LY, 0, XA, 0, H, M["peinture_gris"], [P_GAR]); mur(G, "Buanderie_Mur_Sud", 'S', 0, 0, XA, 0, H, M["peinture_gris"])
mur(G, "Buanderie_Mur_Ouest", 'O', 0, 0, LY, 0, H, M["peinture_gris"]); mur(G, "Buanderie_Mur_Est", 'E', XA, 0, LY, 0, H, M["peinture_gris"], [P_AE])
TX0, TX1, TY0, TY1 = 5.0, 12.0, -4.4, -.30
sol("TERRASSE", "Terrasse_Sol", TX0, TY0, TX1, TY1, T["terrasse"], z=-.02, ep=.02)
with dans("TERRASSE"): boite("Terrasse_Chape", (TX0+.01, TY0+.01, -.3), (TX1-.01, TY1, -.041), M["pierre"], 0)
# plinthes (séparées, faciles à masquer)
def plinthe(nom, segs, mat):
    with groupe(nom):
        for a, b in segs: boite("p", (*a, 0), (*b, .07), mat, .002)
p_, q_ = .01, .022
with dans(S+" - A CARRELER"): plinthe("Salon_Plinthes", [((x0s+p_, YB-q_), (PASS[0]-.05, YB-p_)), ((PASS[1]+.05, YB-q_), (OUV_CUI[0]-.05, YB-p_)), ((OUV_CUI[1]+.05, YB-q_), (LX-p_, YB-p_)), ((P_J[1]+.05, p_), (BAIE[0], q_)), ((BAIE[1], p_), (LX-p_, q_)), ((x0s+p_, p_), (x0s+q_, YB-p_)), ((LX-q_, p_), (LX-p_, P_CH[0]-.05)), ((LX-q_, P_CH[1]+.05), (LX-p_, YB-p_))], M["blanc"])
with dans(N_+" - A CARRELER"): plinthe("Entree_Plinthes", [((x0e+p_, yn+p_), (x0e+q_, P_AE[0]-.05)), ((x0e+p_, P_AE[1]+.05), (x0e+q_, LY-p_)), ((XC-q_, P_SDB[1]+.05), (XC-p_, LY-p_))], M["blanc"])

# ------------------------------------------------------------------ mobilier
def spots(nom, pts):
    with dans("PLAFONDS"), groupe(nom):
        for x, y in pts: cyl("p", (x, y, H-.012), .045, .012, M["blanc"]); cyl("p", (x, y, H-.014), .032, .004, M["ampoule"])
def plante(nom, x, y, h=1.1, pot="terre", z=0, n=26):
    with groupe(nom, (x, y, z)):
        cyl("p", (x, y, z), .13, .28, M[pot], r2=.17); cyl("p", (x, y, z+.265), .155, .02, M["terreau"])
        V, F = [], []
        for i in range(n):
            az = i*2.4+random.random()*.4; L = h*(.45+.55*random.random()); pen = .25+.75*random.random()
            for k in range(9):
                t = k/8; r = L*pen*t*.62; zz = .27+L*(t*.95-.42*pen*t*t); lg = .055*math.sin(math.pi*min(1, .08+t*.95))*h
                cx, cy = x+r*math.cos(az), y+r*math.sin(az); o = Vector((-math.sin(az), math.cos(az)))*lg
                V += [(cx-o.x, cy-o.y, z+zz+.02*h*(t)), (cx, cy, z+zz), (cx+o.x, cy+o.y, z+zz+.02*h*t)]
                if k: b = len(V)-6; F += [(b, b+1, b+4, b+3), (b+1, b+2, b+5, b+4)]
        maillage("p", V, F, M["feuille"], lisse=True)
def tableau(nom, axe, s, prof, z, w, h, sens, mats):
    with groupe(nom):
        boite("p", P(axe, s-w/2, prof, z-h/2), P(axe, s+w/2, prof+sens*.025, z+h/2), M["chene"], .003)
        boite("p", P(axe, s-w/2+.02, prof+sens*.02, z-h/2+.02), P(axe, s+w/2-.02, prof+sens*.027, z+h/2-.02), M["papier"], 0)
        for i, m in enumerate(mats): 
            r = w*(.24-.05*i); c = P(axe, s+w*(.12*(-1)**i), prof+sens*.027, z+h*(.14-.2*i))
            cyl("p", c if sens > 0 else P(axe, s+w*(.12*(-1)**i), prof+sens*.029, z+h*(.14-.2*i)), r, .002, M[m], axe='Y' if axe == 'x' else 'X', n=48)

# --- salle de bain
with dans(B_+" - Mobilier"):
    with groupe("SDB_Paroi_douche"):
        boite("p", (DX-.004, 7.12, 0), (DX+.004, LY-.012, 2.05), M["paroi"], 0)
        boite("p", (DX-.012, LY-.03, 0), (DX+.012, LY-.01, 2.06), M["noir"]); boite("p", (DX-.012, 7.11, 2.05), (DX+.012, LY-.01, 2.07), M["noir"])
        boite("p", (DX-.012, 7.11, 0), (DX+.012, 7.125, 2.07), M["noir"]); boite("p", (DX-.012, 7.11, 0), (DX+.012, LY-.01, .012), M["noir"])
    with groupe("SDB_Colonne_douche"):
        x, y = x0b+.01, 7.45
        boite("p", (x, y-.14, 1.08), (x+.05, y+.14, 1.13), M["noir"], .01)
        for d in (-.16, .14): cyl("p", (x+.03, y+d, 1.105), .024, .02+.02, M["noir"], 'Y')
        tube("p", [(x+.04, y, 1.1), (x+.04, y, 2.18), (x+.42, y, 2.18), (x+.42, y, 2.12)], .011, M["noir"], .05)
        cyl("p", (x+.42, y, 2.10), .14, .02, M["noir"], n=48)
        tube("p", [(x+.05, y-.05, 1.1), (x+.09, y-.06, .75), (x+.10, y-.2, .72), (x+.07, y-.24, 1.0), (x+.06, y-.24, 1.55)], .007, M["noir"], .1)
        cyl("p", (x+.05, y-.24, 1.55), .035, .025, M["noir"], 'X'); boite("p", (x, y-.255, 1.5), (x+.05, y-.225, 1.53), M["noir"])
    with groupe("SDB_Etagere_douche"):
        boite("p", (6.05, LY-.13, 1.15), (6.65, LY-.01, 1.165), M["noir"], .003)
        for x, r, h, m in [(6.15, .03, .19, "blanc"), (6.25, .03, .16, "terre"), (6.5, .035, .12, "blanc")]: cyl("p", (x, LY-.07, 1.165), r, h, M[m]); cyl("p", (x, LY-.07, 1.165+h), .01, .035, M["noir"])
    with groupe("SDB_Meuble_vasque"):
        X = XD-.01; a, b = 6.15, 7.35
        boite("p", (X-.48, a, .42), (X, b, .84), M["chene_y"], .004)
        for z in (.425, .635): boite("p", (X-.498, a+.004, z), (X-.48, b-.004, z+.2), M["chene_y"], .003)
        boite("p", (X-.5, a+.1, .628), (X-.485, b-.1, .634), M["noir"], 0)
        boite("p", (X-.51, a-.01, .84), (X, b+.01, .87), M["plan"], .004)
        N = 48; prof = [(.12, .87), (.19, .90), (.205, .985), (.20, .995), (.19, .985), (.165, .91), (.02, .895)]
        V = [(X-.26+r*math.cos(2*math.pi*j/N)*.92, 6.75+r*1.25*math.sin(2*math.pi*j/N), z) for r, z in prof for j in range(N)]
        maillage("p", V, [(i*N+j, i*N+(j+1) % N, (i+1)*N+(j+1) % N, (i+1)*N+j) for i in range(len(prof)-1) for j in range(N)]+[tuple((len(prof)-1)*N+j for j in range(N))], M["ceram"], lisse=True)
        tube("p", [(X-.045, 6.75, .87), (X-.045, 6.75, 1.12), (X-.2, 6.75, 1.12), (X-.2, 6.75, 1.09)], .012, M["noir"], .03); cyl("p", (X-.045, 6.86, .87), .014, .07, M["noir"])
        cyl("p", (X-.1, 6.28, .87), .035, .13, M["terre"]); cyl("p", (X-.12, 7.22, .87), .04, .1, M["blanc"])
    with groupe("SDB_Miroir"):
        cyl("p", (XD-.035, 6.75, 1.62), .42, .02, M["noir"], 'X', n=72); cyl("p", (XD-.037, 6.75, 1.62), .405, .012, M["miroir"], 'X', n=72)
    with groupe("SDB_Applique"):
        for y in (6.13, 7.37): cyl("p", (XD-.09, y, 1.52), .035, .2, M["ampoule"]); boite("p", (XD-.09, y-.015, 1.6), (XD-.01, y+.015, 1.63), M["laiton"])
    with groupe("SDB_WC_suspendu"):
        x = 7.05; boite("p", (x-.3, yn+.01, 0), (x+.3, yn+.2, 1.12), M["peinture_gris"], .003); boite("p", (x-.32, yn+.01, 1.12), (x+.32, yn+.22, 1.145), M["chene"], .003)
        coussin("p", (x, yn+.45, .30), (.36, .54, .24), M["ceram"], exp=.6, creux=0); coussin("p", (x, yn+.455, .43), (.37, .5, .05), M["ceram"], exp=.7, creux=0)
        boite("p", (x-.11, yn+.2, .9), (x+.11, yn+.21, 1.04), M["blanc"], .004)
    with groupe("SDB_Seche_serviettes"):
        X = XD-.01
        for y in (7.62, 8.08): cyl("p", (X-.06, y, .55), .013, 1.15, M["noir"])
        for i in range(12): tube("p", [(X-.06, 7.62, .6+i*.095), (X-.06, 8.08, .6+i*.095)], .009, M["noir"])
        boite("p", (X-.09, 7.68, .95), (X-.03, 8.02, 1.5), M["serviette"], .02)
    with groupe("SDB_Tabouret"):
        cyl("p", (7.35, 7.95, .42), .16, .03, M["chene"])
        for k in range(3): c = 2.1*k+.4; tube("p", [(7.35+.10*math.cos(c), 7.95+.10*math.sin(c), .42), (7.35+.16*math.cos(c), 7.95+.16*math.sin(c), 0)], .012, M["chene_v"])
        for i in range(2): boite("p", (7.24, 7.84, .45+i*.055), (7.46, 8.06, .50+i*.055), M["serviette"], .022)

# --- salon
with dans(S+" - Mobilier"):
    with groupe("Salon_Canape"):
        X = x0s+.08; a, b = .95, 3.55
        boite("p", (X, a, .13), (X+.95, b, .32), M["tissu"], .03); boite("p", (X, a, .2), (X+.22, b, .78), M["tissu"], .06)
        for y in (a, b-.18): boite("p", (X, y, .15), (X+.95, y+.18, .6), M["tissu"], .06)
        for i in range(2):
            y = a+.18+(b-a-.36)*(i+.5)/2; w = (b-a-.36)/2-.01
            coussin("p", (X+.59, y, .40), (.76, w, .2), M["tissu"], exp=.25); coussin("p", (X+.30, y, .66), (.2, w, .5), M["tissu"], (0, -10, 0), .32)
        coussin("p", (X+.46, 1.38, .67), (.15, .48, .46), M["tissu3"], (0, -20, 12), .4); coussin("p", (X+.48, 3.05, .67), (.15, .48, .46), M["tissu2"], (0, -20, -14), .4)
        for x in (X+.08, X+.87):
            for y in (a+.08, b-.08): cyl("p", (x, y, 0), .018, .14, M["noir"])
    with groupe("Salon_Tapis"): boite("p", (4.75, 1.15, 0), (6.85, 3.35, .018), M["tapis"], .008)
    with groupe("Salon_Table_basse"):
        cyl("p", (5.75, 2.35, .36), .46, .035, M["chene"], n=64); cyl("p", (6.15, 1.7, .28), .3, .03, M["noyer"], n=64)
        for cx, cy, r, h in ((5.75, 2.35, .32, .36), (6.15, 1.7, .2, .28)):
            for k in range(3): c = k*2.094+.5; cyl("p", (cx+r*math.cos(c), cy+r*math.sin(c), .018), .014, h-.018, M["noir"])
        for i, m in enumerate(("bleu", "papier", "terre")): boite("p", (5.6, 2.35+.01*i, .395+i*.028), (5.83, 2.65-.01*i, .421+i*.028), M[m], .003, rot=8*i)
        cyl("p", (5.95, 2.2, .395), .045, .1, M["ceram"], r2=.05)
    with groupe("Salon_Fauteuil"):
        cx, cy, ga = 7.0, .95, -40
        coussin("p", (cx, cy, .40), (.66, .66, .2), M["tissu2"], (0, 0, ga), .35); coussin("p", (cx+.33*math.cos(math.radians(ga)), cy+.33*math.sin(math.radians(ga)), .70), (.18, .66, .62), M["tissu2"], (0, 12, ga), .35)
        for s in (-1, 1):
            u = Vector((math.cos(math.radians(ga)), math.sin(math.radians(ga)))); w = Vector((-u.y, u.x))*s*.36
            q = lambda t, z: (cx+u.x*t+w.x, cy+u.y*t+w.y, z)
            tube("p", [q(-.34, 0), q(-.30, .56), q(.36, .60), q(.44, 0)], .016, M["chene"], .04)
            tube("p", [q(-.32, .29), q(.40, .27)], .014, M["chene"])
    with groupe("Salon_Meuble_TV"):
        boite("p", (5.6, YB-.42, .16), (8.0, YB-.03, .52), M["chene"], .005)
        for i in range(4): boite("p", (5.615+i*.595, YB-.436, .175), (6.2+i*.595, YB-.42, .505), M["chene"], .003)
        for x in (5.75, 7.85):
            for y in (YB-.38, YB-.08): cyl("p", (x, y, 0), .016, .16, M["noir"])
        boite("p", (6.1, YB-.06, .78), (7.55, YB-.025, 1.6), M["ecran"], .004)
        cyl("p", (5.8, YB-.22, .52), .06, .22, M["terre"], r2=.04)
    with groupe("Salon_Lampadaire"):
        cyl("p", (3.95, 4.05, 0), .14, .02, M["noir"]); tube("p", [(3.95, 4.05, .01), (3.95, 4.05, 1.62)], .011, M["noir"]); cyl("p", (3.95, 4.05, 1.42), .2, .28, M["papier"], r2=.15)
    plante("Salon_Plante", 4.05, .50, 1.45)
    with groupe("Salon_Rideaux"):
        for a, b in ((4.86, 5.44), (8.36, 8.94)):
            n = 90; V = [(a+(b-a)*i/n, .10+.035*math.sin(i*.55), z) for z in (.02, 2.32) for i in range(n+1)]
            maillage("p", V, [(i, i+1, n+2+i, n+1+i) for i in range(n)], M["voile"], lisse=True)
        tube("p", [(4.7, .1, 2.34), (9.1, .1, 2.34)], .012, M["noir"])
    tableau("Salon_Cadre_1", 'y', 1.72, x0s+.01, 1.55, .7, .95, 1, ["tissu3", "tissu2"]); tableau("Salon_Cadre_2", 'y', 2.68, x0s+.01, 1.55, .7, .95, 1, ["bleu", "orange"])
    with groupe("Salon_Table_repas"):
        boite("p", (9.95, 1.65, .72), (11.75, 2.55, .755), M["chene"], .008)
        for x in (10.1, 11.6):
            tube("p", [(x, 1.8, 0), (x, 1.75, .71), (x, 2.45, .71), (x, 2.4, 0)], .018, M["noir"], .03)
        coussin("p", (10.85, 2.1, .80), (.3, .3, .1), M["ceram"], exp=.95, creux=0)
    def chaise(nom, x, y, ang, m="tissu2", z=0):
        with groupe(nom, (x, y, z)):
            R = lambda a, b, h: (x+a*math.cos(ang)-b*math.sin(ang), y+a*math.sin(ang)+b*math.cos(ang), z+h)
            g = math.degrees(ang)
            coussin("p", R(0, 0, .45), (.44, .44, .07), M[m], (0, 0, g), .4, 0); coussin("p", R(0, .2, .72), (.42, .05, .26), M[m], (-8, 0, g), .5, 0)
            for s in (-1, 1): tube("p", [R(s*.19, -.19, 0), R(s*.17, -.16, .43)], .012, M["noir"]); tube("p", [R(s*.19, .22, 0), R(s*.17, .18, .43), R(s*.17, .215, .8)], .012, M["noir"], .04)
    for i, x in enumerate((10.4, 11.3)): chaise(f"Salon_Chaise_{i*2+1}", x, 2.72, 0); chaise(f"Salon_Chaise_{i*2+2}", x, 1.48, math.pi)
    with groupe("Salon_Suspension"):
        tube("p", [(10.85, 2.1, H), (10.85, 2.1, 1.75)], .003, M["noir"]); cyl("p", (10.85, 2.1, 1.55), .24, .2, M["laiton"], r2=.05, n=48); cyl("p", (10.85, 2.1, 1.552), .05, .02, M["ampoule"])

# --- cuisine : meubles au nord et à l'ouest
with dans(K+" - Mobilier"):
    fc = M["facade_cuisine"]; X, Y = x0c+.01, LY-.01
    def poignee(a, b): tube("p", [a, b], .006, M["laiton"])
    with groupe("Cuisine_Meubles_bas"):
        boite("p", (X, 5.62, .1), (X+.58, Y, .88), M["blanc"], 0); boite("p", (X, Y-.58, .1), (LX-.01, Y, .88), M["blanc"], 0)
        boite("p", (X, 5.62, 0), (X+.52, Y, .1), M["noir"], 0); boite("p", (X, Y-.52, 0), (LX-.01, Y, .1), M["noir"], 0)
        ys = [5.62, 6.22, 6.82, 7.71]
        for i in range(3):
            a, b = ys[i]+.002, ys[i+1]-.002
            if i == 1:
                boite("p", (X+.58, a, .28), (X+.6, b, .875), M["ecran"], .003); poignee((X+.63, a+.06, .80), (X+.63, b-.06, .80)); boite("p", (X+.58, a, .105), (X+.6, b, .275), fc)
            else:
                for z0, z1 in ((.105, .355), (.36, .61), (.615, .875)): boite("p", (X+.58, a, z0), (X+.6, b, z1), fc, .003); poignee((X+.625, (a+b)/2-.1, z1-.05), (X+.625, (a+b)/2+.1, z1-.05))
        xs = [X+.62, 10.0, 10.6, 11.2, 11.77, LX-.01]
        for i in range(5):
            a, b = xs[i]+.002, xs[i+1]-.002; boite("p", (a, Y-.6, .105), (b, Y-.58, .875), fc, .003); poignee(((a+b)/2-.1, Y-.625, .82), ((a+b)/2+.1, Y-.625, .82))
    with groupe("Cuisine_Plan_de_travail"):
        boite("p", (X, 5.6, .88), (X+.63, Y, .92), M["plan"], .004); boite("p", (X+.63, Y-.63, .88), (LX-.01, Y, .92), M["plan"], .004)
        boite("p", (X+.07, 6.25, .92), (X+.57, 6.8, .926), M["ecran"], .002)
        for d in (.16, .4): cyl("p", (X+.2, 6.25+d, .926), .08, .0006, M["anthra"]); cyl("p", (X+.43, 6.25+d, .926), .06, .0006, M["anthra"])
    with groupe("Cuisine_Evier"):
        a, b = 10.4, 11.2; y0, y1 = Y-.52, Y-.12
        boite("p", (a, y0, .919), (b, y1, .926), M["inox"], .003); boite("p", (a+.03, y0+.03, .9262), (a+.45, y1-.03, .9268), M["anthra"], 0)
        for i in range(8): boite("p", (a+.5+i*.034, y0+.04, .926), (a+.51+i*.034, y1-.04, .93), M["inox"], .001)
        tube("p", [(10.65, Y-.08, .92), (10.65, Y-.08, 1.27), (10.65, Y-.28, 1.27), (10.65, Y-.28, 1.17)], .012, M["laiton"], .08); cyl("p", (10.75, Y-.08, .92), .013, .07, M["laiton"])
    with groupe("Cuisine_Hotte"):
        boite("p", (X, 6.22, 1.58), (X+.36, 6.82, 1.95), fc, .004); boite("p", (X+.02, 6.25, 1.572), (X+.34, 6.79, 1.582), M["inox"], 0)
    with groupe("Cuisine_Meubles_hauts"):
        for a, b in ((5.62, 6.22), (6.82, 7.42)):
            boite("p", (X, a, 1.52), (X+.33, b, 2.2), M["blanc"], 0); boite("p", (X+.33, a+.002, 1.522), (X+.35, b-.002, 2.198), fc, .003)
            poignee((X+.37, b-.05 if a < 6 else a+.05, 1.56), (X+.37, b-.05 if a < 6 else a+.05, 1.76))
        boite("p", (X, 6.22, 1.95), (X+.35, 6.82, 2.2), fc, .003)
    with groupe("Cuisine_Etagere"):
        boite("p", (X, 7.5, 1.6), (X+.24, Y, 1.63), M["chene_y"]); boite("p", (X, Y-.24, 1.6), (10.02, Y, 1.63), M["chene"])
        for i in range(5): cyl("p", (X+.12, 7.6+i*.13, 1.63), .04, .09+.03*(i % 2), M["ceram" if i % 2 else "terre"])
        for i in range(6): boite("p", (9.35+i*.05, Y-.2, 1.63), (9.39+i*.05, Y-.02, 1.85+.02*(i % 3)), M[("orange", "papier", "bleu", "terre", "tissu", "noir")[i]], .002)
    with groupe("Cuisine_Refrigerateur"):
        a, b = 4.95, 5.59; boite("p", (X, a, .02), (X+.62, b, 1.95), M["inox"], .01); boite("p", (X+.62, a+.003, .75), (X+.655, b-.003, 1.945), M["inox"], .01); boite("p", (X+.62, a+.003, .03), (X+.655, b-.003, .743), M["inox"], .01)
        for z0, z1 in ((.8, 1.3), (.35, .7)): tube("p", [(X+.69, b-.06, z0), (X+.69, b-.06, z1)], .01, M["noir"])
    with groupe("Cuisine_Accessoires"):
        boite("p", (X+.16, 7.2, .92), (X+.5, 7.45, .94), M["noyer"], .006); coussin("p", (X+.3, 7.32, .985), (.24, .12, .1), M["carton"], exp=.8, creux=0)
        for i in range(3): coussin("p", (11.75+.09*i, Y-.3+.05*(i % 2), .965), (.08, .08, .08), M["orange"], exp=1, creux=0)
        cyl("p", (12.05, Y-.17, .92), .06, .17, M["ceram"], r2=.05); cyl("p", (X+.15, 5.8, .92), .055, .19, M["noir"], r2=.045)
    with groupe("Cuisine_Table_haute"):
        boite("p", (LX-.42, 5.35, 1.0), (LX-.012, 7.25, 1.035), M["chene_y"], .005)
        for y in (5.5, 7.1): boite("p", (LX-.05, y, .8), (LX-.012, y+.03, 1.0), M["noir"]); tube("p", [(LX-.38, y, 1.0), (LX-.05, y+.01, .82)], .01, M["noir"])
    for i, y in enumerate((5.9, 6.7)):
        with groupe(f"Cuisine_Tabouret_{i+1}"):
            x = LX-.58; cyl("p", (x, y, .68), .17, .04, M["chene"]); 
            for k in range(4): c = math.pi/4+k*math.pi/2; tube("p", [(x+.11*math.cos(c), y+.11*math.sin(c), .68), (x+.2*math.cos(c), y+.2*math.sin(c), 0)], .011, M["noir"])
            tube("p", [(x+.165*math.cos(math.pi/4+k*math.pi/2), y+.165*math.sin(math.pi/4+k*math.pi/2), .25) for k in range(5)], .008, M["noir"])

# --- entrée
with dans(N_+" - Mobilier"):
    with groupe("Entree_Console"):
        X = XC-.01; boite("p", (X-.32, 6.5, .78), (X, 7.7, .81), M["chene_y"], .005); boite("p", (X-.30, 6.55, .62), (X, 7.65, .78), M["chene_y"], .003)
        for y in (6.56, 7.62): tube("p", [(X-.28, y, 0), (X-.28, y, .62)], .011, M["noir"]); tube("p", [(X-.03, y, 0), (X-.03, y, .62)], .011, M["noir"])
        cyl("p", (X-.16, 6.7, .81), .05, .2, M["terre"], r2=.03); boite("p", (X-.24, 7.3, .81), (X-.08, 7.5, .83), M["noyer"], .005)
    with groupe("Entree_Miroir"): cyl("p", (XC-.035, 7.1, 1.5), .38, .02, M["laiton"], 'X', n=72); cyl("p", (XC-.037, 7.1, 1.5), .365, .012, M["miroir"], 'X', n=72)
    with groupe("Entree_Banc"):
        X = x0e+.022; boite("p", (X, 6.55, .42), (X+.36, 7.75, .455), M["chene_y"], .005)
        for y in (6.6, 7.66): boite("p", (X+.02, y, 0), (X+.34, y+.035, .42), M["chene_v"], .004)
        boite("p", (X+.02, 6.63, .16), (X+.34, 7.67, .18), M["chene_y"], .003); coussin("p", (X+.18, 7.15, .48), (.34, 1.1, .06), M["tissu"], exp=.25, creux=.003)
        for y, m in ((6.85, "noyer"), (7.25, "tissu2")):
            for d in (0, .12): coussin("p", (X+.18, y+d, .225), (.27, .1, .09), M[m], exp=.7, creux=0)
    with groupe("Entree_Pateres"):
        X = x0e+.01; boite("p", (X, 6.55, 1.62), (X+.02, 7.75, 1.74), M["chene_y"], .004)
        for i in range(5): tube("p", [(X+.02, 6.72+i*.21, 1.70), (X+.07, 6.72+i*.21, 1.68), (X+.075, 6.72+i*.21, 1.73)], .008, M["noir"], .012)
        coussin("p", (X+.09, 6.95, 1.25), (.12, .42, .92), M["tissu2"], exp=.45, creux=0); coussin("p", (X+.08, 7.36, 1.38), (.1, .34, .62), M["tissu3"], exp=.45, creux=0)
    with groupe("Entree_Tapis"): boite("p", (4.02, 7.5, 0), (4.92, 8.1, .014), M["noir"], .005); boite("p", (4.07, 7.55, .012), (4.87, 8.05, .016), M["carton"], .002)
    with groupe("Entree_Suspension"): tube("p", [(4.57, 6.6, H), (4.57, 6.6, 2.12)], .003, M["noir"]); coussin("p", (4.57, 6.6, 2.0), (.28, .28, .28), M["ampoule"], exp=1, creux=0)

# --- buanderie
with dans(G+" - Mobilier"):
    with groupe("Buanderie_Plan"):
        boite("p", (.02, 3.2, .88), (.64, 5.9, .92), M["chene_y"], .004)
        for y in (3.2, 4.52, 5.86): boite("p", (.02, y, 0), (.62, y+.04, .88), M["blanc"], .003)
        for y, m in ((3.28, "blanc"), (3.9, "blanc")):
            boite("p", (.03, y, .02), (.6, y+.58, .86), M[m], .012); cyl("p", (.595, y+.29, .42), .2, .02, M["inox"], 'X', n=48); cyl("p", (.605, y+.29, .42), .16, .015, M["ecran"], 'X', n=48); boite("p", (.6, y+.05, .74), (.606, y+.53, .82), M["peinture_gris"], .002)
        for z in (1.45, 1.85): boite("p", (.02, 3.2, z), (.3, 5.9, z+.03), M["chene_y"], .003)
        for i in range(5): boite("p", (.05, 3.35+i*.5, 1.48), (.27, 3.65+i*.5, 1.68), M["tissu" if i % 2 else "carton"], .01)

# --- terrasse
with dans("TERRASSE - Mobilier"):
    z = -.02
    with groupe("Terrasse_Table"):
        for i in range(8): boite("p", (8.95+i*.225, -3.2, z+.72), (9.165+i*.225, -2.25, z+.75), M["teck"], .004)
        for x in (9.05, 10.65):
            for y in (-3.12, -2.38): boite("p", (x, y, z), (x+.05, y+.05, z+.72), M["anthra"], .003)
        for y in (-3.12, -2.38): boite("p", (9.05, y, z+.66), (10.7, y+.05, z+.72), M["anthra"], .003)
    for i, x in enumerate((9.4, 10.3)): chaise(f"Terrasse_Chaise_{2*i+1}", x, -1.95, 0, "tissu", z); chaise(f"Terrasse_Chaise_{2*i+2}", x, -3.5, math.pi, "tissu", z)
    with groupe("Terrasse_Salon_bas"):
        boite("p", (5.2, -3.4, z+.18), (5.95, -1.5, z+.27), M["teck"], .006); boite("p", (5.2, -3.4, z+.27), (5.27, -1.5, z+.72), M["teck"], .006)
        for y in (-3.4, -1.57): boite("p", (5.2, y, z), (5.95, y+.07, z+.56), M["teck"], .006)
        for y in (-2.93, -2.0): coussin("p", (5.63, y+.02, z+.36), (.66, .88, .17), M["tissu"], exp=.25); coussin("p", (5.36, y+.02, z+.62), (.16, .86, .42), M["tissu"], (0, -10, 0), .3)
        coussin("p", (5.5, -1.8, z+.6), (.14, .42, .4), M["tissu3"], (0, -18, 10), .4)
        cyl("p", (6.65, -2.45, z+.32), .36, .03, M["teck"], n=48)
        for k in range(3): c = k*2.094; tube("p", [(6.65+.2*math.cos(c), -2.45+.2*math.sin(c), z+.32), (6.65+.28*math.cos(c), -2.45+.28*math.sin(c), z)], .013, M["anthra"])
    plante("Terrasse_Pot_1", 8.85, -.72, 1.25, "anthra", z); plante("Terrasse_Pot_2", 5.35, -.75, 1.0, "terre", z); plante("Terrasse_Pot_3", 11.6, -4.0, 1.0, "terre", z)

# ------------------------------------------------------------------ plafonds + spots
# Vus d'en haut les plafonds sont transparents (on voit les pièces), vus d'en
# bas ils sont normaux. "fermeture" 0 = la lumière passe, 1 = pièce fermée.
def mat_plafond():
    m = Mat("Plafond (transparent vu d'en haut)"); m.base("#f2f0eb", .8)
    tr = m.n("BsdfTransparent"); lp = m.n("LightPath"); g = m.n("NewGeometry"); v = m.n("Value", name="fermeture", label="FERMETURE (0 ouvert / 1 fermé)")
    math_ = lambda op, a, b: (lambda nd: (m.l(a, nd.inputs[0]) if not isinstance(a, (int, float)) else setattr(nd.inputs[0], 'default_value', a),
                                          m.l(b, nd.inputs[1]) if not isinstance(b, (int, float)) else setattr(nd.inputs[1], 'default_value', b), nd.outputs[0])[2])(m.n("Math", operation=op))
    cam = lp.outputs["Is Camera Ray"]
    f = math_('ADD', math_('MULTIPLY', cam, g.outputs["Backfacing"]), math_('MULTIPLY', math_('SUBTRACT', 1, cam), math_('SUBTRACT', 1, v.outputs[0])))
    mx = m.n("MixShader"); m.l(f, mx.inputs[0]); m.l(m.p.outputs[0], mx.inputs[1]); m.l(tr.outputs[0], mx.inputs[2]); m.l(mx.outputs[0], m.out.inputs[0])
    m.m.use_backface_culling = True
    return m.m, v
PLAF, NV = mat_plafond()
def ferm(f, val): NV.outputs[0].default_value = val; NV.outputs[0].keyframe_insert("default_value", frame=f)
smooth = lambda t: (lambda u: u*u*(3-2*u))(min(max(t, 0), 1))
FIN = 90
for f in range(1, FIN+1): ferm(f, smooth((f-38)/28))
PL = {"SDB": (x0b, yn, XD, LY), "Salon": (x0s, 0, LX, YB), "Cuisine": (x0c, yn, LX, LY), "Entree": (x0e, yn, XC, LY), "Buanderie": (0, 0, XA, LY)}
with dans("PLAFONDS"):
    for n, (a, b, c, d) in PL.items():
        maillage("Plafond_"+n, [(0, 0, 0), (0, d-b, 0), (c-a, d-b, 0), (c-a, 0, 0)], [(0, 1, 2, 3)], PLAF, loc=(a, b, H))
spots("Spots_SDB", [(6.4, 7.4), (6.7, 5.8), (8.0, 5.8), (8.0, 7.4)])
spots("Spots_Salon", [(x, y) for x in (4.8, 7.2, 9.4) for y in (1.3, 3.5)]); spots("Spots_Cuisine", [(9.9, 5.6), (11.3, 5.6), (9.9, 7.2), (11.3, 7.2)])

# ------------------------------------------------------------------ toit amovible
def ardoises(nom, s, top, d, nn, ram, x0, x1):
    V, F = [], []; pu, lg = .20, .24; rangs = int(ram/pu)+1
    for r in range(rangs):
        t1 = ram+.03-r*pu; t0 = max(t1-pu*1.55, 0); x = x0-(lg/2 if r % 2 else 0)
        while x < x1:
            a, b = max(x+.0015, x0), min(x+lg-.0015, x1); x += lg
            if b-a < .02: continue
            j = random.uniform(-.004, .004); h = .026+random.uniform(0, .005); k = len(V)
            for e in (0, -.006):
                for xx, t, hh in ((a, t1+j, h), (b, t1+j, h), (b, t0, .008), (a, t0, .008)): V.append(Vector((xx, 0, 0))+top+d*t+nn*(hh+e))
            f_ = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (3, 7, 4, 0)]
            F += [tuple(k+i for i in (q if s < 0 else q[::-1])) for q in f_]
    return maillage(nom, V, F, M["ardoise"])
PENTE = math.radians(42); DEB = .45; PIG = .30
yc = LY/2; demi = LY/2+E+DEB; zf = HM+.06-(DEB)*math.tan(PENTE); zr = zf+demi*math.tan(PENTE)
xg0, xg1 = -E-PIG, LX+E+PIG
with dans("TOIT (amovible)"):
    TOIT = bpy.data.objects.new("TOIT", None); TOIT.empty_display_size = 1.5; TOIT.empty_display_type = 'CUBE'; TOIT.location = (LX/2, yc, HM); lier(TOIT)
    OT = []
    ram = demi/math.cos(PENTE)
    for s, nom in ((-1, "Sud"), (1, "Nord")):
        d = Vector((0, s*math.cos(PENTE), -math.sin(PENTE))); nn = Vector((0, s*math.sin(PENTE), math.cos(PENTE))); top = Vector((0, yc, zr))
        OT.append(ardoises("Toit_Ardoises_"+nom, s, top, d, nn, ram, xg0, xg1))
        # support sous ardoises
        c0 = [top+d*(ram)+nn*.0, top+nn*.0]; V = [Vector((x, 0, 0))+p+nn*e for e in (0, -.10) for p in c0 for x in (xg0+.01, xg1-.01)]
        OT.append(maillage("Toit_Support_"+nom, V, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (0, 2, 6, 4), (1, 5, 7, 3)], M["blanc"]))
        yg = yc+s*(demi+.06); 
        with groupe("Toit_Gouttiere_"+nom):
            n = 14; V = [(x, yg+.075*math.cos(math.pi*k/n+math.pi), zf-.0+.075*math.sin(math.pi*k/n+math.pi)) for x in (xg0, xg1) for k in range(n+1)]
            maillage("p", V, [(k, k+1, n+2+k, n+1+k) for k in range(n)], M["zinc"], lisse=True); boite("p", (xg0, yg-s*.085-.01, zf-.1), (xg1, yg-s*.085+.01, zf+.04), M["blanc"], 0)
        OT.append(COL["TOIT (amovible)"].objects["Toit_Gouttiere_"+nom])
    # pignons (partent avec le toit)
    for nom, xa, xb in (("Ouest", -E, 0), ("Est", LX, LX+E)):
        yy0, yy1 = -E, LY+E; zp = lambda y: zr-abs(y-yc)*math.tan(PENTE)-.09; b0 = HM+.015
        pr = [(yy0, b0), (yy1, b0), (yy1, zp(yy1)), (yc, zp(yc)), (yy0, zp(yy0))]
        OT.append(maillage("Toit_Pignon_"+nom, [(x, y, zz) for x in (xa, xb) for y, zz in pr], [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9)]+[(i, (i+1) % 5, 5+(i+1) % 5, 5+i) for i in range(5)], M["enduit"]))
    with groupe("Toit_Faitage"):
        x = xg0
        while x < xg1: cyl("p", (x, yc, zr-.045), .10, min(.40, xg1-x+.01), M["ardoise"], 'X', r2=.108, n=20); x += .39
    OT.append(COL["TOIT (amovible)"].objects["Toit_Faitage"])
    with groupe("Toit_Cheminee"):
        cx, cy = 9.2, yc+.9; b0 = zr-1.6
        for u, o, w_ in (((1, 0, 0), (cx-.45, cy-.3), .9), ((-1, 0, 0), (cx+.45, cy+.3), .9), ((0, 1, 0), (cx+.45, cy-.3), .6), ((0, -1, 0), (cx-.45, cy+.3), .6)):
            panneau("p", (*o, b0), u, w_, 2.2, .001, M["brique"])
        boite("p", (cx-.52, cy-.37, b0+2.2), (cx+.52, cy+.37, b0+2.29), M["pierre"], .01)
        for d in (-.2, .2): cyl("p", (cx+d, cy, b0+2.29), .1, .3, M["terre"], r2=.085)
    OT.append(COL["TOIT (amovible)"].objects["Toit_Cheminee"])
    for o in OT: o.parent = TOIT; o.matrix_parent_inverse = Matrix.Translation(-Vector(TOIT.location))
# mouvement : se soulève (1-30), s'écarte, revient fermer la maison (60-82)
def pos_toit(f):
    m, e = (smooth((f-2)/36), smooth((f-22)/22)) if f < 56 else (1-smooth((f-66)/16), 1-smooth((f-58)/18))
    return Vector((LX/2, yc, HM))+Vector((-3*e, 13*e, 6.5*m))
for f in range(1, FIN+1): TOIT.location = pos_toit(f); TOIT.keyframe_insert("location", frame=f)

# ------------------------------------------------------------------ jardin
def nuage(nom, centres, n, taille, mat, tronc=None):
    V, F = [], []
    vol = np.array([r**2 for *_, r in centres]); vol = vol/vol.sum()
    for c in np.random.choice(len(centres), n, p=vol):
        x, y, z_, r = centres[c]; d = Vector(np.random.normal(size=3)).normalized()*r*(random.random()**.25)
        p = Vector((x, y, z_))+Vector((d.x, d.y, d.z*.85)); a = Vector(np.random.normal(size=3)).normalized(); b = a.orthogonal().normalized(); s = taille*random.uniform(.6, 1.2); k = len(V)
        V += [p-a*s, p+b*s*.5, p+a*s, p-b*s*.5]; F.append((k, k+1, k+2, k+3))
    return maillage(nom, V, F, mat)
with dans("MODELES (cachés)"):
    MOD = []
    for i in range(2):
        with groupe(f"Modele_arbre_{i+1}", (0, 0, 0)):
            c = [(random.uniform(-1, 1), random.uniform(-1, 1), random.uniform(2.3, 4.3), random.uniform(.7, 1.15)) for _ in range(11)]
            nuage("p", c, 15000, .075, M["feuille" if i == 0 else "feuille2"])
            tube("p", [(0, 0, -.2), (.06, .03, 1.2), (.0, -.05, 2.6)], .09, M["tronc"], .3)
            for q in c[:6]: tube("p", [(.02, 0, 1.7), (q[0]*.6, q[1]*.6, q[2]-.3)], .03, M["tronc"])
        MOD.append(COL["MODELES (cachés)"].objects[f"Modele_arbre_{i+1}"])
    haie = nuage("Modele_haie", [(x, random.uniform(-.1, .1), z_, .45) for x in np.linspace(-.9, .9, 6) for z_ in (.35, .85, 1.35)], 9000, .055, M["feuille"])
    boule = nuage("Modele_buisson", [(0, 0, .3, .38), (.2, .1, .25, .3), (-.18, .12, .27, .3)], 3500, .035, M["feuille2"])
    n = 1500; V, F = [], []
    for i in range(n):
        x, y = random.random()-.5, random.random()-.5; a = random.random()*6.28; h = random.uniform(.03, .065); l = .0045; b = random.uniform(0, .03); a2 = random.random()*6.28; k = len(V)
        V += [(x-l*math.cos(a), y-l*math.sin(a), 0), (x+l*math.cos(a), y+l*math.sin(a), 0), (x+b*math.cos(a2), y+b*math.sin(a2), h)]; F.append((k, k+1, k+2))
    herbe = maillage("Modele_herbe_1m2", V, F, M["herbe"])
COL["MODELES (cachés)"].hide_render = True; COL["MODELES (cachés)"].hide_viewport = True
def poser(src, nom, x, y, z=SOL_EXT, rot=0, ech=1):
    o = bpy.data.objects.new(nom, src.data); o.location = (x, y, z); o.rotation_euler[2] = rot; o.scale = (ech,)*3; return lier(o)
with dans("JARDIN"):
    maillage("Jardin_Terrain", [(-60, -60, 0), (70, -60, 0), (70, 70, 0), (-60, 70, 0)], [(0, 1, 2, 3)], M["herbe_sol"], loc=(0, 0, SOL_EXT))
    boite("Jardin_Allee_gravier", (-.9, LY+E, SOL_EXT-.05), (5.9, LY+9, SOL_EXT+.02), M["gravier"], 0)
    boite("Jardin_Bande_gravier", (-.9, -.9, SOL_EXT-.05), (LX+.9, LY+.9, SOL_EXT+.018), M["gravier"], 0)
    boite("Jardin_Bande_gravier_chambre_2", (JX0-1.2, JY0-1.2, SOL_EXT-.05), (JX1+.58, 0, SOL_EXT+.014), M["gravier"], 0)
    boite("Jardin_Bande_gravier_chambre", (LX, HY0-.9, SOL_EXT-.05), (HX1+.9, HY1+.9, SOL_EXT+.016), M["gravier"], 0)
    with groupe("Jardin_Perron"): boite("p", (3.8, LY+E, -.3), (5.4, LY+1.3, -.015), M["pierre"], .008)
    pts = []
    interdits = [(JX0-1.4, JY0-1.4, JX1+1.4, 0), (LX, HY0-1.4, HX1+1.4, HY1+1.4), (-1.4, -1.4, LX+1.4, LY+1.4), (TX0-.75, TY0-.35, TX1+.45, 0), (-1.4, LY, 6.4, LY+9.5)]
    for x in np.arange(-14.8, 24, 1):
        for y in np.arange(-14.8, 21, 1):
            if not any(a-.0 < x < c and b < y < d for a, b, c, d in interdits): pts.append((x, y, 0))
    champ = maillage("Jardin_Herbe", pts, [], M["herbe"], loc=(0, 0, SOL_EXT)); champ.instance_type = 'VERTS'; champ.show_instancer_for_render = False
    br = bpy.data.objects.new("Jardin_Herbe_motif", herbe.data); lier(br); br.parent = champ
    k = 0
    for x in np.arange(-13, 24, 1.9):
        for y in (-13.6, 19.8): k += 1; poser(haie, f"Jardin_Haie_{k:02d}", x, y, rot=random.choice((0, math.pi)), ech=1.15)
    for y in np.arange(-12.5, 19, 1.9):
        for x in (-13.6, 23.4): k += 1; poser(haie, f"Jardin_Haie_{k:02d}", x, y, rot=math.pi/2+random.choice((0, math.pi)), ech=1.15)
    for i, (x, y, m, s) in enumerate([(-7, -6, 0, 1.15), (-9, 4, 1, 1.0), (-6.5, 13.5, 0, 1.25), (8.5, 15, 1, 1.0), (15.5, 14, 0, 1.1), (-3.5, -10.8, 1, .95), (-11, -12, 0, 1.2), (19, 8.5, 1, .9), (13.5, -11.8, 0, .9)]): poser(MOD[m], f"Jardin_Arbre_{i+1}", x, y, rot=i*1.3, ech=s)
    for i, (x, y) in enumerate([(-.9, -2.0), (-.95, -5.2), (.5, -7.1), (3.7, -7.05), (18.0, .9), (18.05, 4.2), (13.55, 8.0), (7.0, 9.6), (8.9, 9.6), (12.4, 9.55), (15.2, -2.0)]): poser(boule, f"Jardin_Buisson_{i+1}", x, y, rot=i*2.1, ech=random.uniform(.85, 1.2))

# ------------------------------------------------------------------ ETAT CHANTIER
# Sols et murs bruts, à carreler. L'état fini reste dans le fichier : mobilier
# dans la collection "FINITIONS (cachées)", et chaque surface garde le nom de son
# carrelage d'origine dans la propriété personnalisée "finition".
def bandes(m, uv, l, h, demi):
    b = m.n("TexBrick", offset=0.0); m.val(b, Scale=1, Mortar_Size=demi, Mortar_Smooth=.6, Brick_Width=l, Row_Height=h); m.l(uv, b.inputs["Vector"]); return b.outputs["Fac"]
def calc(m, op, a, b=0.0):
    nd = m.n("Math", operation=op)
    for i, x in enumerate((a, b)):
        if isinstance(x, (int, float)): nd.inputs[i].default_value = x
        else: m.l(x, nd.inputs[i])
    return nd.outputs[0]
def chape(nom, a, b, colle=.5, fissures=.5, rough=.88):
    m = Mat(nom); uv = m.coord("UV")
    c = m.rampe(m.bruit(uv, 1.1, 9, .62), [(.28, a), (.72, b)])
    c = m.melange(m.rampe(m.bruit(uv, 3.2, 5, .7), [(.52, "#000000"), (.72, "#707070")]), c, "#d3cec4")      # poussière
    c = m.melange(m.rampe(m.bruit(uv, .75, 2, .5), [(.60, "#000000"), (.66, "#4a4a4a")]), c, "#6f6a62")      # auréoles
    v = m.n("TexVoronoi", feature='DISTANCE_TO_EDGE'); v.inputs["Scale"].default_value = .55
    d = m.n("VectorMath", operation='ADD'); m.l(uv, d.inputs[0]); bn = m.n("TexNoise"); m.val(bn, Scale=2.5, Detail=6); m.l(uv, bn.inputs[0])
    sc_ = m.n("VectorMath", operation='SCALE'); m.l(bn.outputs["Color"], sc_.inputs[0]); sc_.inputs["Scale"].default_value = .5; m.l(sc_.outputs[0], d.inputs[1]); m.l(d.outputs[0], v.inputs["Vector"])
    fis = calc(m, 'MULTIPLY', calc(m, 'LESS_THAN', v.outputs[0], .0010), fissures); c = m.melange(fis, c, "#5d5850")
    # restes de colle peignée
    zone = m.rampe(m.bruit(uv, 1.7, 3, .6), [(.57, "#000000"), (.60, "#ffffff")]); zone = calc(m, 'MULTIPLY', zone, colle)
    w = m.n("TexWave"); m.val(w, Scale=22, Distortion=1.2, Detail=2); m.l(uv, w.inputs[0])
    c = m.melange(zone, c, m.rampe(w.outputs[1], [(.2, "#a39d92"), (.8, "#d9d4c9")]))
    m.base(c, rough)
    n1 = m.relief(m.bruit(uv, 60, 6, .7), .35, .003); m.relief(calc(m, 'MULTIPLY', w.outputs[1], zone), .5, .004, n1); return m.m
def plaque(nom, fond, enduit_, taches="#c9c0b0"):
    """Plaques de plâtre 1,20 m : bandes à joint et vis rebouchées."""
    m = Mat(nom); uv = m.coord("UV"); s = m.n("SeparateXYZ"); m.l(uv, s.inputs[0])
    du = calc(m, 'PINGPONG', calc(m, 'ADD', s.outputs[0], .0), .3); dv = calc(m, 'PINGPONG', calc(m, 'ADD', s.outputs[1], .1), .15)
    vis = calc(m, 'LESS_THAN', calc(m, 'SQRT', calc(m, 'ADD', calc(m, 'POWER', du, 2.0), calc(m, 'POWER', dv, 2.0))), calc(m, 'MULTIPLY', m.bruit(uv, 7, 3), .055))
    jt = bandes(m, uv, 1.2, 2.6, .075); br = m.rampe(m.bruit(uv, 9, 5, .7), [(.3, "#8a8a8a"), (.55, "#ffffff")])
    f = calc(m, 'MULTIPLY', calc(m, 'MAXIMUM', jt, vis), br)
    c = m.rampe(m.bruit(uv, 1.3, 6, .6), [(.3, fond), (.8, taches)]); c = m.melange(.65, c, fond)
    m.base(m.melange(calc(m, 'MULTIPLY', f, .9), c, enduit_), .9); m.relief(m.bruit(uv, 45, 5), .15, .002); return m.m
def etanche():
    m = Mat("CHANTIER Étanchéité liquide (SPEC)"); uv = m.coord("UV", (1, 5, 1)); f = m.bruit(uv, 7, 5, .65)
    m.base(m.rampe(f, [(.3, "#4f7f97"), (.7, "#6f9db2")]), .45); m.relief(f, .3, .003); return m.m
def primaire():
    m = Mat("CHANTIER Primaire d'accrochage rose"); uv = m.coord("UV"); f = m.bruit(uv, 6, 6, .7)
    m.base(m.rampe(f, [(.3, "#c08e88"), (.7, "#d9b1a8")]), .85); m.relief(m.bruit(uv, 120, 4), .4, .002); return m.m
def ancien(nom, l, h, c1, c2, cj, manque):
    """Vieux carrelage : joints encrassés, carreaux fêlés, quelques-uns déposés."""
    m = Mat(nom); uv = m.coord("UV")
    b = m.n("TexBrick", offset=0.0, label="FORMAT DU CARREAU"); m.val(b, Scale=1, Mortar_Size=.003, Mortar_Smooth=.2, Brick_Width=l, Row_Height=h)
    for i, v in (("Color1", 0), ("Color2", 1), ("Mortar", 0)): b.inputs[i].default_value = (v, v, v, 1)
    m.l(uv, b.inputs["Vector"]); a = m.n("SeparateColor"); m.l(b.outputs[0], a.inputs[0]); a = a.outputs[0]; w = calc(m, 'MULTIPLY', a, 41.0)
    c = m.melange(m.bruit(uv, 9, 6, .65, w), m.melange(a, c1, c2), "#7d5f40")
    c = m.melange(m.rampe(m.bruit(uv, 2.2, 6, .7), [(.45, "#000000"), (.75, "#6a6a6a")]), c, "#8d8169")
    v = m.n("TexVoronoi", feature='DISTANCE_TO_EDGE', voronoi_dimensions='4D'); v.inputs["Scale"].default_value = 3; m.l(uv, v.inputs["Vector"]); m.l(w, v.inputs["W"])
    fele = calc(m, 'MULTIPLY', calc(m, 'LESS_THAN', v.outputs[0], .003), calc(m, 'GREATER_THAN', a, .88)); c = m.melange(fele, c, "#4a3d2e")
    trou = calc(m, 'LESS_THAN', a, manque); jt = b.outputs["Fac"]
    c = m.melange(jt, c, cj); c = m.melange(trou, c, m.rampe(m.bruit(uv, 14, 6, .7), [(.3, "#8f8a80"), (.7, "#bcb6aa")]))
    m.base(c, .4); m.l(calc(m, 'ADD', .38, calc(m, 'MULTIPLY', calc(m, 'MAXIMUM', trou, jt), .5)), m.p.inputs["Roughness"])
    m.relief(calc(m, 'SUBTRACT', 1.0, calc(m, 'MAXIMUM', calc(m, 'MULTIPLY', trou, 1.0), calc(m, 'MULTIPLY', jt, .4))), .9, .006, m.relief(m.bruit(uv, 60, 5), .15, .002)); return m.m
C_ = dict(
    chape=chape("CHANTIER Chape brute", "#96918a", "#b3ada3", .55, .4), beton=chape("CHANTIER Dalle béton brute", "#85837f", "#a29f99", .0, .55), 
    salon=chape("CHANTIER Chape salon (traces de colle)", "#9c968c", "#bab3a7", .8, .4),
    ba13=plaque("CHANTIER Plaque de plâtre", "#cfc9bd", "#ebe8e1"), hydro=plaque("CHANTIER Plaque hydrofuge", "#8fae9b", "#e6e4dc", "#a5bcab"),
    parp=carreau("CHANTIER Parpaings", .5, .2, .012, "#9a9892", "#aeaba4", "#86837d", .95, .5, .4, 9, relief=1.0),
    spec=etanche(), primaire=primaire(),
    vieux_sol=ancien("CHANTIER Ancien carrelage 20x20", .2, .2, "#a98659", "#c7a878", "#5a4c3b", .07),
    vieux_mur=ancien("CHANTIER Ancienne faïence 15x15", .15, .15, "#cdb98f", "#dccba6", "#8a7a5f", .09))
def matiere(o, m):
    o["finition"] = o.data.materials[0].name; o.data.materials[0].use_fake_user = True; o.data.materials[0] = m
for p in PIECES:
    for o in COL[p+" - A CARRELER"].objects:
        n = o.name; S_ = "Sol" in n or "Seuil" in n
        if "Plinthes" in n or n == "Entree_Seuil_SDB": continue
        if "Douche" in n: m = C_["spec"]
        elif n.startswith("Cuisine"): m = C_["vieux_sol"] if S_ else C_["vieux_mur"] if "Credence" in n else C_["ba13"]
        elif n.startswith("Buanderie"): m = C_["beton"] if S_ else C_["parp"]
        elif n.startswith("Terrasse"): m = C_["beton"] if S_ else C_["parp"]
        elif n.startswith("SDB"): m = C_["chape"] if S_ else C_["hydro"]
        else: m = (C_["salon"] if n.startswith("Salon") else C_["chape"]) if S_ else C_["ba13"]
        matiere(o, m)
matiere(COL["ENTREE - A CARRELER"].objects["Entree_Seuil_SDB"], C_["chape"])
# finitions rangées et cachées
FI = collection("FINITIONS (cachées)", couleur='COLOR_08'); FI.hide_render = FI.hide_viewport = True
GARDE = {"Salon_Canape", "SDB_Douche_Caniveau", "Cuisine_Meubles_bas", "Cuisine_Plan_de_travail", "Cuisine_Evier", "Cuisine_Hotte", "Cuisine_Meubles_hauts"}
for c in [COL[p+" - Mobilier"] for p in PIECES]+[COL["PLAFONDS"], COL["STRUCTURE"], COL["SALON - A CARRELER"], COL["ENTREE - A CARRELER"]]:
    for o in list(c.objects):
        if o.name in GARDE: continue
        if c.name.endswith("Mobilier") or "Plinthes" in o.name or o.name.startswith("Spots") or o.name == "Porte_SDB_vantail": c.objects.unlink(o); FI.objects.link(o)
M["bache"] = (lambda m: (m.base("#dfe3e4", .28), m.val(m.p, **{"Transmission_Weight": 0}), m.val(m.p, Alpha=.5), m.relief(m.bruit(m.coord(), 14, 5, .6), .5, .02), m.m)[-1])(Mat("CHANTIER Bâche plastique"))
M["cuivre"] = uni("CHANTIER Cuivre", "#b8693f", .3, 1); M["pvc"] = uni("CHANTIER PVC gris", "#aab4b8", .5); M["mortier"] = uni("CHANTIER Mortier-colle", "#a6a198", .95, grain=.02)
M["gaine"] = uni("CHANTIER Gaine", "#2f5fa8", .5); M["jaune"] = uni("CHANTIER Jaune outil", "#e3b51f", .4)

# accessoires de chantier ------------------------------------------------------
def tourne(obs, x, y, rot):
    R = Matrix.Translation((x, y, 0)) @ Matrix.Rotation(math.radians(rot), 4, 'Z')
    for o in obs: o.matrix_basis = R @ o.matrix_basis
@contextmanager
def outil(nom, x, y, rot=0, z=0):
    """Construit autour de l'origine puis pose en (x, y)."""
    with groupe(nom, (x, y, z)):
        n = len(CAPTURE[-1]); yield
        tourne(CAPTURE[-1][n:], x, y, rot)
        if z:
            for o in CAPTURE[-1][n:]: o.matrix_basis = Matrix.Translation((0, 0, z)) @ o.matrix_basis
def palette_carreaux(nom, x, y, rot, l=.6, larg=.6, rangs=5, z=0, mat="sdb_sol"):
    with outil(nom, x, y, rot, z):
        a, b = l+.05, larg/2+.05
        for yy in (-b, -.04, b-.08): boite("p", (-a, yy, 0), (a, yy+.08, .09), M["osb"], .003)
        for i in range(7): boite("p", (-a+i*(2*a-.1)/6, -b, .09), (-a+i*(2*a-.1)/6+.1, b, .11), M["osb"], .003)
        for s in (-1, 1):
            for k in range(rangs):
                x0 = 0 if s > 0 else -l; e = random.uniform(-.008, .008); boite("p", (x0+.006+e, -larg/2, .112+k*.062), (x0+l-.006+e, larg/2, .172+k*.062), M["carton"], .004)
                boite("p", (x0+l*.25, -larg/2-.0015, .125+k*.062), (x0+l*.6, -larg/2, .158+k*.062), M["orange"], 0)
        h = .112+rangs*.062
        for i in range(3): boite("p", (-l+.03, -larg/2+.004*i, h+i*.0105), (-.02, larg/2-.004*i, h+.01+i*.0105), T[mat], .001)
def sacs(nom, x, y, rot, n=3, z=0):
    with outil(nom, x, y, rot, z):
        for i in range(n): coussin("p", (.02*(-1)**i, 0, .075+i*.12), (.44, .68, .15), M["sac"], (0, 0, 4*(-1)**i), .3, .004); boite("p", (-.12, -.2, .1475+i*.12), (.12, .2, .1505+i*.12), M["orange"], 0)
def seau(nom, x, y, rot=0, z=0, plein=True, m="noir"):
    with outil(nom, x, y, rot, z):
        N = 40; pr = [(.02, .004), (.125, .004), (.155, .30), (.165, .30), (.165, .31), (.148, .31), (.143, .24), (.02, .245)]
        V = [(r*math.cos(2*math.pi*j/N), r*math.sin(2*math.pi*j/N), h) for r, h in pr for j in range(N)]
        ob = maillage("p", V, [(i*N+j, i*N+(j+1) % N, (i+1)*N+(j+1) % N, (i+1)*N+j) for i in range(len(pr)-1) for j in range(N)], M[m], lisse=True)
        if plein: cyl("p", (0, 0, .2), .142, .045, M["mortier"]); tube("p", [(.05, .02, .22), (.13, .05, .46)], .009, M["inox"]); tube("p", [(.13, .05, .44), (.165, .063, .56)], .016, M["orange"])
        tube("p", [(.165*math.cos(t), -.168*math.sin(t), .295-.05*math.sin(t)) for t in np.linspace(0, math.pi, 14)], .003, M["inox"])
def niveau(nom, x, y, rot, z=0, l=1.2):
    with outil(nom, x, y, rot, z):
        boite("p", (-l/2, -.012, 0), (l/2, .012, .055), M["jaune"], .003)
        for t in (-l/2+.12, 0, l/2-.12): boite("p", (t-.035, -.013, .015), (t+.035, .013, .042), M["verre"], 0); boite("p", (t-.03, -.0135, .02), (t+.03, .0135, .037), uni_vert, 0)
uni_vert = uni("CHANTIER Fiole", "#b7d334", .15)
def peigne(nom, x, y, rot, z=0):
    with outil(nom, x, y, rot, z):
        boite("p", (-.14, -.06, .004), (.14, .06, .006), M["inox"], 0)
        for i in range(14): boite("p", (-.14+i*.02, .06, .004), (-.13+i*.02, .07, .006), M["inox"], 0)
        tube("p", [(-.06, 0, .006), (-.06, 0, .035), (.06, 0, .035), (.06, 0, .006)], .006, M["inox"], .01); tube("p", [(-.05, 0, .04), (.05, 0, .04)], .015, M["orange"])
def maillet(nom, x, y, rot, z=0):
    with outil(nom, x, y, rot, z): cyl("p", (0, -.055, .032), .032, .11, M["noir"], 'Y'); tube("p", [(0, 0, .032), (.3, 0, .018)], .013, M["chene"])
def croisillons(nom, x, y, rot, z=0):
    with outil(nom, x, y, rot, z):
        boite("p", (-.09, -.06, 0), (.09, .06, .10), M["blanc"], .008); boite("p", (-.091, -.061, .03), (.091, .061, .07), M["orange"], .001)
        for i in range(16): 
            a, b = random.uniform(.12, .32), random.uniform(-.16, .16); boite("p", (a-.012, b-.0015, 0), (a+.012, b+.0015, .004), M["blanc"], 0); boite("p", (a-.0015, b-.012, 0), (a+.0015, b+.012, .004), M["blanc"], 0)
def escabeau(nom, x, y, rot):
    with outil(nom, x, y, rot):
        for s in (-1, 1): tube("p", [(s*.24, -.42, 0), (s*.18, 0, 1.45)], .017, M["inox"]); tube("p", [(s*.24, .42, 0), (s*.18, .03, 1.42)], .014, M["inox"])
        for i in range(5):
            t = (i+1)/6; w_ = .24-.06*t; boite("p", (-w_, -.42*(1-t)-.05, 1.45*t-.012), (w_, -.42*(1-t)+.05, 1.45*t+.012), M["noir"], .003)
        boite("p", (-.2, -.1, 1.45), (.2, .12, 1.475), M["orange"], .006)
def bache(nom, blocs, x0, y0, x1, y1, pas=.04):
    """Bâche qui recouvre des volumes (x0, y0, x1, y1, hauteur)."""
    xs = np.arange(x0, x1+pas, pas); ys = np.arange(y0, y1+pas, pas); X, Y_ = np.meshgrid(xs, ys, indexing='ij'); Z = np.zeros_like(X)
    for a, b, c, d, h in blocs: Z = np.maximum(Z, np.where((X > a) & (X < c) & (Y_ > b) & (Y_ < d), h, 0))
    haut = Z.copy()
    for _ in range(5): Z[1:-1, 1:-1] = np.maximum((Z[1:-1, 1:-1]*2+Z[:-2, 1:-1]+Z[2:, 1:-1]+Z[1:-1, :-2]+Z[1:-1, 2:])/6, haut[1:-1, 1:-1])
    pli = .018*np.sin(X*19+3*np.sin(Y_*4))+.018*np.sin(Y_*23+2.5*np.sin(X*5))+.012*np.sin((X+Y_)*37)
    Z = Z+.012+np.abs(pli)*(.5+.8*(Z > .1)); n = len(ys)
    V = [(X[i, j], Y_[i, j], Z[i, j]) for i in range(len(xs)) for j in range(n)]
    o = maillage(nom, V, [(i*n+j, (i+1)*n+j, (i+1)*n+j+1, i*n+j+1) for i in range(len(xs)-1) for j in range(n-1)], M["bache"], lisse=True)
    md = o.modifiers.new("Lissage", 'SUBSURF'); md.levels = 0; md.render_levels = 1; return o
def ampoule(nom, x, y):
    with groupe(nom): tube("p", [(x, y, H), (x+.02, y, H-.12), (x-.01, y+.01, H-.25)], .003, M["noir"]); cyl("p", (x-.01, y+.01, H-.31), .017, .06, M["blanc"]); coussin("p", (x-.01, y+.01, H-.355), (.065, .065, .085), M["ampoule"], exp=1, creux=0)
def boitier(cote_axe, s, prof, z, sens):   # prise non posée : boîtier et gaine
    cyl("p", P(cote_axe, s, prof-(.002 if sens > 0 else .004), z), .034, .006, M["gaine"], 'X' if cote_axe == 'y' else 'Y')
    tube("p", [P(cote_axe, s, prof, z), P(cote_axe, s+.01, prof+sens*.05, z-.01), P(cote_axe, s+.02, prof+sens*.055, z-.07)], .003, M["orange"])
for p in PIECES: collection(p+" - Chantier", COL[p], 'COLOR_03')
with dans("PLAFONDS"):
    for n, x, y in (("SDB", 7.3, 6.5), ("Salon_1", 6.2, 2.4), ("Salon_2", 10.2, 2.4), ("Cuisine", 10.6, 6.6), ("Entree", 4.57, 6.6)): ampoule("Ampoule_"+n, x, y)
with dans("SALLE-DE-BAIN - Chantier"):
    with groupe("SDB_Arrivees_douche"):
        for d in (-.075, .075): cyl("p", (x0b+.01, 7.45+d, 1.1), .03, .004, M["blanc"], 'X'); cyl("p", (x0b+.01, 7.45+d, 1.1), .011, .06, M["cuivre"], 'X')
        cyl("p", (x0b+.01, 7.45, 2.15), .011, .06, M["cuivre"], 'X')
    with groupe("SDB_Bandes_etancheite"):   # bandes d'angle
        for a, b in [((x0b+.0102, LY-.0125, .0), (x0b+.09, LY-.0102, H)), ((x0b+.0102, LY-.09, .0), (x0b+.0125, LY-.0102, H))]: boite("p", a, b, M["pvc"], 0)
    with groupe("SDB_Arrivees_vasque"):
        for d in (-.08, .08): tube("p", [(XD-.01, 6.75+d, .55), (XD-.07, 6.75+d, .55)], .009, M["cuivre"]); cyl("p", (XD-.09, 6.75+d, .55), .014, .03, M["laiton"], 'X')
        cyl("p", (XD-.10, 6.75, .48), .022, .09, M["pvc"], 'X')
    with groupe("SDB_Bati_support_WC"):
        x = 7.05
        for s in (-.22, .22): boite("p", (x+s-.02, yn+.03, 0), (x+s+.02, yn+.07, 1.12), M["bleu"], .003)
        for z_ in (.32, 1.08): boite("p", (x-.22, yn+.03, z_), (x+.22, yn+.07, z_+.04), M["bleu"], .003)
        boite("p", (x-.18, yn+.04, .55), (x+.18, yn+.14, 1.0), M["blanc"], .02); cyl("p", (x, yn+.05, .26), .05, .16, M["pvc"], 'Y')
    palette_carreaux("SDB_Palette_carreaux", 8.33, 7.62, 90, .5, .5, 5); seau("SDB_Seau_colle", 7.42, 7.95, 40); sacs("SDB_Sacs_de_colle", 8.36, 6.6, 6, 3)
    niveau("SDB_Regle_niveau", 7.5, 7.5, 97); 
with dans("SALON - Chantier"):
    bache("Salon_Canape_bache", [(3.62, .95, 4.05, 3.55, .84), (3.62, .95, 4.55, 3.55, .52), (3.62, .95, 4.55, 1.13, .62), (3.62, 3.37, 4.55, 3.55, .62)], 3.56, .7, 4.95, 3.85)
    palette_carreaux("Salon_Palette_carreaux", 5.45, 4.0, 0, .6, .6, 6, mat="parquet"); sacs("Salon_Sacs_de_colle", 7.05, 4.2, 88, 4); seau("Salon_Seau_colle", 6.45, 3.75, 200)
    escabeau("Salon_Escabeau", 4.35, 4.2, 150); niveau("Salon_Regle_niveau", 5.9, 3.2, 12, l=1.8); croisillons("Salon_Croisillons", 6.35, 3.25, 200); maillet("Salon_Maillet", 6.0, 2.98, 60); peigne("Salon_Peigne", 6.5, 2.9, 25)
    with groupe("Salon_Boitiers_electriques"):
        for y in (.6, 3.95): boitier('y', y, x0s+.01, .3, 1)
        boitier('y', 2.25, x0s+.01, 1.5, 1)
with dans("CUISINE - Chantier"):
    with groupe("Cuisine_Protection_plan"): boite("p", (x0c+.03, 6.86, .921), (x0c+.6, 7.6, .926), M["carton"], 0)
    with groupe("Cuisine_Gravats"):
        rg = random.Random(3)
        for i in range(34):
            a, r_ = rg.random()*6.28, .33*rg.random()**.7; l = rg.uniform(.03, .11); o = boite("p", (-l/2, -l*.35, -.005), (l/2, l*.35, .005), C_["vieux_sol"] if i % 3 else M["mortier"], .001)
            o.matrix_basis = Matrix.Translation((11.0+r_*math.cos(a), 7.12+r_*.7*math.sin(a), .012+.16*(1-r_/.33)*rg.random())) @ Matrix.Rotation(rg.random()*6.28, 4, 'Z') @ Matrix.Rotation(rg.uniform(-.5, .5), 4, 'X')
    with outil("Cuisine_Burineur", 10.45, 6.75, 35):
        boite("p", (-.12, -.045, .01), (.12, .045, .115), M["bleu"], .02); cyl("p", (.12, 0, .062), .035, .09, M["noir"], 'X', r2=.022); tube("p", [(.2, 0, .062), (.42, 0, .045)], .009, M["inox"]); boite("p", (.41, -.03, .035), (.47, .03, .042), M["inox"], .002); tube("p", [(-.11, 0, .06), (-.2, 0, .06), (-.2, .13, .05), (-.08, .16, .05)], .014, M["noir"], .04)
    seau("Cuisine_Seau_gravats", 11.55, 7.0, 0, plein=False)
with dans("ENTREE - Chantier"):
    palette_carreaux("Entree_Cartons_carreaux", 3.90, 7.05, 90, .45, .45, 6, mat="cuisine"); seau("Entree_Seau", 5.3, 7.55, 100); niveau("Entree_Regle_niveau", 4.55, 7.2, 78); sacs("Entree_Sacs", 5.33, 7.02, 0, 2)
    with groupe("Entree_Boitiers"): boitier('y', 6.35, x0e+.01, 1.1, 1); boitier('y', 6.35, XC-.01, .3, -1)
with dans("TERRASSE - Chantier"):
    z = -.02; palette_carreaux("Terrasse_Palette_dalles", 9.75, -1.1, 0, .6, .6, 8, z, "terrasse"); palette_carreaux("Terrasse_Palette_dalles_2", 5.9, -1.0, 4, .6, .6, 5, z, "terrasse")
    sacs("Terrasse_Sacs", 10.9, -1.0, 90, 5, z); seau("Terrasse_Seau", 9.2, -2.0, 30, z); niveau("Terrasse_Regle", 7.6, -1.9, 14, z, 2.0); maillet("Terrasse_Maillet", 8.55, -2.2, 200, z); peigne("Terrasse_Peigne", 8.85, -2.45, 15, z)

# ------------------------------------------------------------------ CHAMBRE (aile est)
# Copie d'une vraie chambre rénovée : poutre et solives, coffre de cheminée au nord,
# deux fenêtres à l'est, porte du salon à l'ouest. Chaque surface garde le nom de sa matière
# à chaque étape dans ses propriétés "etat_..." ; le fichier est enregistré "avant travaux".
ETATS = ["avant", "decape", "poutres", "isole", "placo", "bandes", "peint", "souscouche", "stratifie", "fini"]
def vu_dessous(mat):
    """Comme les plafonds : invisible vu d'en haut, normal vu de la pièce."""
    m = Mat.__new__(Mat); m.m = mat; m.t = mat.node_tree; m.p = m.t.nodes["Principled BSDF"]; m.out = m.t.nodes["Material Output"]
    s = m.n("SeparateXYZ"); m.l(m.n("NewGeometry").outputs["Incoming"], s.inputs[0]); cam = m.n("LightPath").outputs["Is Camera Ray"]
    v = m.n("Value", name="fermeture"); f = calc(m, 'ADD', calc(m, 'MULTIPLY', cam, calc(m, 'GREATER_THAN', s.outputs[2], .0)), calc(m, 'MULTIPLY', calc(m, 'SUBTRACT', 1.0, cam), calc(m, 'SUBTRACT', 1.0, v.outputs[0])))
    mx = m.n("MixShader"); m.l(f, mx.inputs[0]); m.l(m.p.outputs[0], mx.inputs[1]); m.l(m.n("BsdfTransparent").outputs[0], mx.inputs[2]); m.l(mx.outputs[0], m.out.inputs[0])
    for f in range(1, FIN+1): v.outputs[0].default_value = smooth((f-38)/28); v.outputs[0].keyframe_insert("default_value", frame=f)
    return mat
def mur_orange():
    m = Mat("CHAMBRE Ancien mur orange"); uv = m.coord("UV"); m.base(m.rampe(m.bruit(uv, 1.4, 6), [(.3, "#c98f68"), (.7, "#d8a37d")]), .85); m.relief(m.bruit(uv, 55, 5, .7), .5, .004); return m.m
def mur_decape():
    m = Mat("CHAMBRE Mur décapé"); uv = m.coord("UV"); s = m.n("SeparateXYZ"); m.l(uv, s.inputs[0])
    c = m.rampe(m.bruit(uv, 1.1, 7, .6), [(.3, "#cfc6b8"), (.7, "#e2dcd0")])
    bas = m.rampe(calc(m, 'ADD', s.outputs[1], calc(m, 'MULTIPLY', m.bruit(uv, 2.2, 7, .65), .5)), [(0, "#ffffff"), (.98, "#ffffff"), (1.0, "#000000")])
    c = m.melange(calc(m, 'MULTIPLY', bas, .75), c, "#aeb0ac")
    t = m.bruit(uv, 2.6, 9, .72); c = m.melange(m.rampe(t, [(.50, "#000000"), (.60, "#c0c0c0")]), c, "#a08f79")
    c = m.melange(m.rampe(m.bruit(m.coord("UV", (3, 1, 1)), 5, 8, .75), [(.57, "#000000"), (.61, "#c0c0c0")]), c, "#85715a")
    c = m.melange(m.rampe(m.bruit(uv, 3.4, 8, .7), [(.64, "#000000"), (.655, "#d0d0d0")]), c, "#c99a75")      # restes orange
    m.base(c, .95); m.relief(t, .6, .006); return m.m
def poutre(nom, axe, reste, blanc="#e4ded3", dessous=True):
    """reste = part de peinture blanche encore en place."""
    m = Mat(nom); e = [9, 9, 9]; e[axe] = 2.2; v = m.coord("Object", e)
    f = m.bruit(v, 1.5, 8, .72); b = m.coord("Object", [22 if i != axe else 1.3 for i in range(3)])
    bo = m.rampe(m.bruit(b, 1.5, 6), [(.3, "#4c3325"), (.7, "#80593f")]); d = .5+(.5-reste)*.42
    fac = m.rampe(f, [(d-.015, "#000000"), (d+.015, "#ffffff")]); m.base(m.melange(fac, bo, blanc), .8); m.relief(fac, .5, .004, m.relief(m.bruit(b, 1.5, 6), .3, .004)); return vu_dessous(m.m) if dessous else m.m
def placo_nu():
    m = Mat("CHAMBRE Plaque de plâtre sans bandes"); uv = m.coord("UV"); c = m.rampe(m.bruit(uv, 1.3, 6), [(.3, "#c9bfb4"), (.8, "#d3cac0")])
    m.base(m.melange(bandes(m, uv, 1.2, 2.6, .004), c, "#6f675e"), .9); return m.m
def laine():
    """Laine de verre entre les montants métalliques, tous les 60 cm."""
    m = Mat("CHAMBRE Laine de verre et rails"); uv = m.coord("UV"); f = m.bruit(uv, 38, 8, .8); c = m.rampe(f, [(.3, "#c9a545"), (.7, "#ecd384")])
    c = m.melange(m.rampe(m.bruit(uv, 3, 4), [(.4, "#000000"), (.7, "#606060")]), c, "#b98f35"); rail = calc(m, 'GREATER_THAN', bandes(m, uv, .60, 2.6, .05), .5)
    m.base(m.melange(rail, c, "#b9bfc3"), .9); m.l(calc(m, 'SUBTRACT', .95, calc(m, 'MULTIPLY', rail, .55)), m.p.inputs["Roughness"]); m.relief(calc(m, 'MULTIPLY', f, calc(m, 'SUBTRACT', 1.0, rail)), .9, .02); return m.m
def souscouche():
    m = Mat("CHAMBRE Sous-couche"); uv = m.coord("UV"); f = m.bruit(m.coord("UV", (1, 4, 1)), 12, 7, .75); c = m.rampe(f, [(.3, "#6f7577"), (.7, "#94999a")])
    m.base(m.melange(bandes(m, uv, 40, 1.0, .004), c, "#50585e"), .95); m.relief(f, .3, .003); return m.m
def lames(nom, c1, c2, cj, tons, rough): return carreau(nom, 1.30, .20, .002, c1, c2, cj, rough, .37, bois_=True, tons=tons)
Q = dict(orange=mur_orange(), decape=mur_decape(), laine=laine(), nu=placo_nu(), bandes=plaque("CHAMBRE Plaque de plâtre avec bandes", "#cdc3b8", "#efece5"), blanc=uni("CHAMBRE Peinture blanche", "#efece6", .7), sous=souscouche(),
    gris=lames("CHAMBRE Ancien sol gris", "#87817a", "#b5aea5", "#77716a", ("#7b756e", "#b7b1a9"), .5), poudre=lames("CHAMBRE Ancien sol gris poussiéreux", "#a09b94", "#b9b4ac", "#8d8881", ("#a19c95", "#bdb8b0"), .85),
    neuf=lames("CHAMBRE Sol effet bois", "#4a2f24", "#8a6150", "#2f1f18", ("#50352a", "#94705c"), .42),
    pv=[poutre("CHAMBRE Poutre peinture écaillée", 0, .93), poutre("CHAMBRE Solives peinture écaillée", 1, .93), poutre("CHAMBRE Poteau peinture écaillée", 2, .93, dessous=False)], pd=[poutre("CHAMBRE Poutre décapée", 0, .30), poutre("CHAMBRE Solives décapées", 1, .30), poutre("CHAMBRE Poteau décapé", 2, .30, dessous=False)],
    pb=[poutre("CHAMBRE Poutre peinte", 0, 2.2, "#f1eee8"), poutre("CHAMBRE Solives peintes", 1, 2.2, "#f1eee8"), poutre("CHAMBRE Poteau peint", 2, 2.2, "#f1eee8", False)])
MURS = dict(zip(ETATS, ("orange", "decape", "decape", "laine", "nu", "bandes", "blanc", "blanc", "blanc", "blanc"))); SOLS = dict(zip(ETATS, ("gris", "poudre", "poudre", "poudre", "poudre", "poudre", "poudre", "sous", "neuf", "neuf"))); BOIS = dict(zip(ETATS, ("pv", "pv", "pd", "pd", "pd", "pd", "pb", "pb", "pb", "pb")))
def etapes(o, table, i=None):
    for e in ETATS:
        m = Q[table[e]]; m = m if i is None else m[i]; m.use_fake_user = True; o["etat_"+e] = m.name
    o["finition"] = o["etat_fini"]; o.data.materials[0] = bpy.data.materials[o["etat_avant"]]
HC = 2.62      # sous-face du plancher, au-dessus des solives
# gros œuvre
panneau("Mur_ext_Chambre_Sud", (HX0-E, HY0, -.3), (1, 0, 0), HX1-HX0+2*E, HM+.3, E, M["enduit"]); panneau("Mur_ext_Chambre_Nord", (HX1+E, HY1, -.3), (-1, 0, 0), HX1-HX0+E, HM+.3, E, M["enduit"])
panneau("Mur_ext_Chambre_Est", (HX1, HY0, -.3), (0, 1, 0), HY1-HY0, HM+.3, E, M["enduit"], [(o[0]-HY0, o[1]-HY0, o[2]+.3, o[3]+.3) for o in (F_CH1, F_CH2)])
panneau("Mur_ext_Chambre_Ouest", (HX0, -E, -.3), (0, -1, 0), -E-HY0, HM+.3, E, M["enduit"])
boite("Dalle_beton_chambre", (LX+.01, HY0-.29, -.35), (HX1+.29, HY1+.29, -.045), M["pierre"], 0)
for n, a, b in (("S", (LX, HY0-E), (HX1+E, HY0)), ("N", (HX0, HY1), (HX1+E, HY1+E)), ("E", (HX1, HY0), (HX1+E, HY1)), ("O", (LX, HY0), (HX0, -E))): boite("Arase_chambre_"+n, (*a, HM), (*b, HM+.012), M["coupe"], 0)
# surfaces : UV du sol tournées, les lames suivent le mur des fenêtres
KX0, KX1, KP = 13.95, 15.45, .42      # coffre de cheminée
with dans("CHAMBRE - A CARRELER"): panneau("Chambre_Sol", (HX1, HY0, -.01), (0, 1, 0), HY1-HY0, HX1-HX0, .01, Q["neuf"], v=(-1, 0, 0))
sol("CHAMBRE", "Chambre_Seuil", LX, P_CH[0]+.012, HX0, P_CH[1]-.012, Q["neuf"]); CH = "CHAMBRE"
mur(CH, "Chambre_Mur_Nord_gauche", 'N', HY1, HX0, KX0, 0, HC, Q["blanc"]); mur(CH, "Chambre_Mur_Nord_droite", 'N', HY1, KX1, HX1, 0, HC, Q["blanc"])
mur(CH, "Chambre_Coffre_face", 'N', HY1-KP, KX0, KX1, 0, HC, Q["blanc"]); mur(CH, "Chambre_Coffre_cote_ouest", 'E', KX0, HY1-KP, HY1, 0, HC, Q["blanc"]); mur(CH, "Chambre_Coffre_cote_est", 'O', KX1, HY1-KP, HY1, 0, HC, Q["blanc"])
mur(CH, "Chambre_Mur_Est", 'E', HX1, HY0, HY1, 0, HC, Q["blanc"], [F_CH1, F_CH2]); mur(CH, "Chambre_Mur_Ouest", 'O', HX0, HY0, HY1, 0, HC, Q["blanc"], [P_CH]); mur(CH, "Chambre_Mur_Sud", 'S', HY0, HX0, HX1, 0, HC, Q["blanc"])
for o in COL["CHAMBRE - A CARRELER"].objects: etapes(o, SOLS if "Sol" in o.name or "Seuil" in o.name else MURS)
boite("Chambre_Coffre_maconnerie", (KX0+.02, HY1-KP+.02, -.01), (KX1-.02, HY1, HM), M["coupe"], 0)
# charpente apparente
PY = 1.93
with dans("PLAFONDS"):
    maillage("Plafond_Chambre", [(0, 0, 0), (0, HY1-HY0, 0), (HX1-HX0, HY1-HY0, 0), (HX1-HX0, 0, 0)], [(0, 1, 2, 3)], PLAF, loc=(HX0, HY0, HC))
    rg = random.Random(8)
    def irreg(o, a):      # bois équarri à la main : arêtes pas droites
        for v in o.data.vertices: v.co += Vector([rg.uniform(-a, a) for _ in range(3)])
    def barre(nom, a, b, axe, n):
        """Poutre découpée en n tronçons, légèrement irrégulière."""
        a, b = Vector(a), Vector(b); d = b-a; V, F = [], []
        for i in range(n+1):
            t = i/n; e = lambda: rg.uniform(-.006, .006)
            if axe: V += [(a.x+e(), a.y+d.y*t, a.z+e()), (b.x+e(), a.y+d.y*t, a.z+e()), (b.x+e(), a.y+d.y*t, b.z), (a.x+e(), a.y+d.y*t, b.z)]
            else: V += [(a.x+d.x*t, a.y+e(), a.z+e()), (a.x+d.x*t, b.y+e(), a.z+e()), (a.x+d.x*t, b.y+e(), b.z), (a.x+d.x*t, a.y+e(), b.z)]
            if i: k = 4*i; F += [(k-4+j, k-4+(j+1) % 4, k+(j+1) % 4, k+j) for j in range(4)]
        F += [(0, 3, 2, 1), (4*n, 4*n+1, 4*n+2, 4*n+3)]
        o = maillage(nom, [Vector(v)-a for v in V], F if axe else [q[::-1] for q in F], Q["pb"][axe], loc=a); bv = o.modifiers.new("Arêtes", 'BEVEL'); bv.width = .012; bv.segments = 2; bv.angle_limit = math.radians(50)
        etapes(o, BOIS, axe); return o
    x = HX0+.22; i = 0
    while x < HX1-.12: i += 1; barre(f"Chambre_Solive_{i:02d}", (x-.05, HY0+.01, HC-.15), (x+.05, HY1-.01, HC), 1, 14); x += .41
    barre("Chambre_Poutre_maitresse", (HX0+.01, PY-.13, HC-.36), (HX1-.01, PY+.13, HC-.10), 0, 12)
    pot = boite("Chambre_Poteau", (HX1-.13, PY-.09, 0), (HX1-.012, PY+.09, HC-.34), Q["pb"][2], .008); etapes(pot, BOIS, 2)
    lien = boite("Chambre_Lien_oblique", (-.05, -.05, -.48), (.05, .05, .48), Q["pb"][2], .008); etapes(lien, BOIS, 2)
    lien.matrix_basis = Matrix.Translation((HX1-.41, PY, HC-.66)) @ Matrix.Rotation(math.radians(-43), 4, 'Y')
    with groupe("Ampoule_Chambre"): tube("p", [(14.9, PY-.16, HC-.2), (14.91, PY-.17, HC-.42)], .003, M["noir"]); cyl("p", (14.91, PY-.17, HC-.47), .017, .06, M["blanc"]); coussin("p", (14.91, PY-.17, HC-.515), (.065, .065, .085), M["ampoule"], exp=1, creux=0)
    COL["PLAFONDS"].objects["Ampoule_Chambre"].name = "Chambre_Ampoule"      # reste aussi dans l'état fini
# menuiseries : gardées, seules les baguettes de finition s'ajoutent
M["bois_rouge"] = bois("Bois - Fenêtre brun rouge", "#6e3a20", "#93532f", 2, .35)
for k, o in ((1, F_CH1), (2, F_CH2)): fenetre(f"Chambre_Fenetre_{k}", 'y', o, HX1+E, 1, mat="bois_rouge")
porte("Porte_chambre", 'y', P_CH, LX, HX0, P_CH[0], -176)
with dans("CHAMBRE - Chantier"):      # ce qui part avec les travaux
    g = .012
    def pl_chambre(nom): plinthe(nom, [((HX0+g, HY1-2*g), (KX0-g, HY1-g)), ((KX0-g, HY1-KP-2*g), (KX1+g, HY1-KP-g)), ((KX1+g, HY1-KP-g), (KX1+2*g, HY1-g)), ((KX0-2*g, HY1-KP-g), (KX0-g, HY1-g)), ((KX1+g, HY1-2*g), (HX1-g, HY1-g)), ((HX1-2*g, HY0+g), (HX1-g, HY1-g)), ((HX0+g, HY0+g), (HX0+2*g, P_CH[0]-.05)), ((HX0+g, P_CH[1]+.05), (HX0+2*g, HY1-g)), ((HX0+g, HY0+g), (HX1-g, HY0+2*g))], M["blanc"])
    pl_chambre("Chambre_Anciennes_plinthes"); boite("Chambre_Etagere_bois", (KX1+.012, HY1-.05, 1.72), (HX1-.012, HY1-.012, 1.80), M["chene"], .003)
    with groupe("Chambre_Convecteur"):
        boite("p", (HX1-.11, .95, .22), (HX1-.02, 1.65, .66), M["blanc"], .012)
        for j in range(9): boite("p", (HX1-.113, 1.0, .56+j*.009), (HX1-.105, 1.6, .563+j*.009), M["anthra"], 0)
    tube("Chambre_Cable", [(HX1-.05, 1.72, .3), (HX1-.10, 1.8, .02), (HX1-.45, 1.9, .012), (HX1-.75, 2.12, .012), (HX1-.95, 2.02, .03)], .006, M["noir"], .1)
with dans("FINITIONS (cachées)"):
    pl_chambre("Chambre_Plinthes")
    with groupe("Chambre_Baguettes"):
        for a, b, z0, z1 in (F_CH1, F_CH2):
            for q in ((a-.045, a+.004, z0-.045, z1+.045), (b-.004, b+.045, z0-.045, z1+.045), (a, b, z1-.004, z1+.045), (a, b, z0-.045, z0+.004)): boite("p", (HX1-.026, q[0], q[2]), (HX1-.010, q[1], q[3]), M["bois_rouge"], .004)
    with groupe("Chambre_Prises"):
        for y_, z_ in ((2.12, .24), (2.12, .72), (4.2, .24)): boite("p", (HX1-.022, y_-.04, z_-.04), (HX1-.012, y_+.04, z_+.04), M["blanc"], .004); cyl("p", (HX1-.0235, y_, z_), .024, .003, M["peinture_gris"], 'X')
OU = collection("CHAMBRE - Outils (cachés)", COL["CHAMBRE"], 'COLOR_03'); OU.hide_render = OU.hide_viewport = True
with dans("CHAMBRE - Outils (cachés)"):
    seau("Chambre_Seau_enduit", 16.35, 3.75, 30, m="blanc"); seau("Chambre_Seau_peinture", 14.55, 3.55, 110, plein=False, m="blanc")
    with groupe("Chambre_Laine_de_verre"): cyl("p", (13.55, 4.30, 0), .17, 1.2, M["carton"]); cyl("p", (13.55, 4.30, 1.2), .15, .004, M["jaune"])
    with groupe("Chambre_Regle"): tube("p", [(15.75, 4.35, .02), (15.75, 4.62, 1.9)], .02, M["inox"])
# toit de l'aile, solidaire du grand toit
yh = (HY0+HY1)/2; dh = (HY1-HY0)/2+E+DEB; zh = zf+dh*math.tan(PENTE); rh = dh/math.cos(PENTE); hx0, hx1 = HX0+.002, HX1+E+PIG
with dans("TOIT (amovible)"):
    OC = []
    for s, nom in ((-1, "Sud"), (1, "Nord")):
        d = Vector((0, s*math.cos(PENTE), -math.sin(PENTE))); nn = Vector((0, s*math.sin(PENTE), math.cos(PENTE))); top = Vector((0, yh, zh)); OC.append(ardoises("Toit_Chambre_Ardoises_"+nom, s, top, d, nn, rh, hx0, hx1))
        V = [Vector((x, 0, 0))+p+nn*e for e in (0, -.10) for p in (top+d*rh, top) for x in (hx0+.001, hx1-.01)]; OC.append(maillage("Toit_Chambre_Support_"+nom, V, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (0, 2, 6, 4), (1, 5, 7, 3)], M["blanc"]))
        yg = yh+s*(dh+.06); n = 14; V = [(x, yg+.075*math.cos(math.pi*k/n+math.pi), zf+.075*math.sin(math.pi*k/n+math.pi)) for x in (HX0+.35, hx1) for k in range(n+1)]; OC.append(maillage("Toit_Chambre_Gouttiere_"+nom, V, [(k, k+1, n+2+k, n+1+k) for k in range(n)], M["zinc"], lisse=True))
    for nom, xa, xb in (("Est", HX1, HX1+E), ("Ouest", HX0+.001, HX0+.12)):
        y0_, y1_ = HY0-E, HY1+E; zp = lambda y: zh-abs(y-yh)*math.tan(PENTE)-.09; b0 = HM+.015; pr = [(y0_, b0), (y1_, b0), (y1_, zp(y1_)), (yh, zp(yh)), (y0_, zp(y0_))]
        OC.append(maillage("Toit_Chambre_Pignon_"+nom, [(x, y, zz) for x in (xa, xb) for y, zz in pr], [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9)]+[(i, (i+1) % 5, 5+(i+1) % 5, 5+i) for i in range(5)], M["enduit"]))
    with groupe("Toit_Chambre_Faitage"):
        x = hx0
        while x < hx1: cyl("p", (x, yh, zh-.045), .10, min(.40, hx1-x+.01), M["ardoise"], 'X', r2=.108, n=20); x += .39
    OC.append(COL["TOIT (amovible)"].objects["Toit_Chambre_Faitage"])
    for o in OC: o.parent = TOIT; o.matrix_parent_inverse = Matrix.Translation(-Vector((LX/2, yc, HM)))
PL["Chambre"] = (HX0, HY0, HX1, HY1)

# ------------------------------------------------------------------ CHAMBRE 2 (aile sud-ouest)
Jp = "CHAMBRE-2"
panneau("Mur_ext_Chambre2_Sud", (JX0-E, JY0, -.3), (1, 0, 0), JX1-JX0+2*E, HM+.3, E, M["enduit"], [(F_J[0]+E, F_J[1]+E, F_J[2]+.3, F_J[3]+.3)])
panneau("Mur_ext_Chambre2_Est", (JX1, JY0, -.3), (0, 1, 0), JY1-JY0, HM+.3, E, M["enduit"]); panneau("Mur_ext_Chambre2_Ouest", (JX0, JY1, -.3), (0, -1, 0), JY1-JY0, HM+.3, E, M["enduit"])
boite("Dalle_beton_chambre2", (JX0-.29, JY0-.29, -.35), (JX1+.29, JY1-.01, -.046), M["pierre"], 0)
for n, a, b in (("S", (JX0-E, JY0-E), (JX1+E, JY0)), ("E", (JX1, JY0), (JX1+E, JY1)), ("O", (JX0-E, JY0), (JX0, JY1))): boite("Arase_chambre2_"+n, (*a, HM), (*b, HM+.012), M["coupe"], 0)
JK0, JK1, JKP = -5.05, -4.0, .45      # coffre de cheminée, contre le mur ouest
with dans(Jp+" - A CARRELER"): panneau("Chambre2_Sol", (JX1, JY0, -.01), (0, 1, 0), JY1-JY0, JX1-JX0, .01, Q["neuf"], v=(-1, 0, 0))
sol(Jp, "Chambre2_Seuil", P_J[0]+.012, JY1, P_J[1]-.012, 0, Q["neuf"])
mur(Jp, "Chambre2_Mur_Sud", 'S', JY0, JX0, JX1, 0, HC, Q["blanc"], [F_J]); mur(Jp, "Chambre2_Mur_Nord", 'N', JY1, JX0, JX1, 0, HC, Q["blanc"], [P_J]); mur(Jp, "Chambre2_Mur_Est", 'E', JX1, JY0, JY1, 0, HC, Q["blanc"])
mur(Jp, "Chambre2_Mur_Ouest_fond", 'O', JX0, JY0, JK0, 0, HC, Q["blanc"]); mur(Jp, "Chambre2_Mur_Ouest", 'O', JX0, JK1, JY1, 0, HC, Q["blanc"])
mur(Jp, "Chambre2_Coffre_face", 'O', JX0+JKP, JK0, JK1, 0, HC, Q["blanc"]); mur(Jp, "Chambre2_Coffre_cote_sud", 'N', JK0, JX0, JX0+JKP, 0, HC, Q["blanc"]); mur(Jp, "Chambre2_Coffre_cote_nord", 'S', JK1, JX0, JX0+JKP, 0, HC, Q["blanc"])
boite("Chambre2_Coffre_maconnerie", (JX0, JK0+.02, -.01), (JX0+JKP-.02, JK1-.02, HM), M["coupe"], 0)
fenetre("Chambre2_Fenetre", 'x', F_J, JY0-E, -1, mat="bois_rouge"); porte("Porte_chambre2", 'x', P_J, -E, 0, P_J[0], 176)
PL["Chambre2"] = (JX0, JY0, JX1, JY1)
with dans("PLAFONDS"): maillage("Plafond_Chambre2", [(0, 0, 0), (0, JY1-JY0, 0), (JX1-JX0, JY1-JY0, 0), (JX1-JX0, 0, 0)], [(0, 1, 2, 3)], PLAF, loc=(JX0, JY0, HC))
yc2, dh2 = (JX0+JX1)/2, (JX1-JX0)/2+E+DEB; zh2 = zf+dh2*math.tan(PENTE); rh2 = dh2/math.cos(PENTE); ry0, ry1 = JY0-E-PIG, dh2-DEB-E+.3
def couper_noue(o, tol=.02):
    """Tourne la pièce de toit (faîtage nord-sud) et enlève ce qui passe sous le grand toit."""
    o.data.transform(Matrix.Translation((yc2, 0, 0)) @ Matrix.Rotation(math.pi/2, 4, 'Z') @ o.matrix_basis); o.matrix_basis = Matrix()
    bm = bmesh.new(); bm.from_mesh(o.data); n_ = Vector((0, -math.sin(PENTE), math.cos(PENTE)))
    # seulement au nord de l'égout : ailleurs l'aile descend librement
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:]+bm.edges[:]+bm.faces[:], plane_co=(0, -E-DEB+.02, 0), plane_no=(0, 1, 0))
    bmesh.ops.bisect_plane(bm, geom=bm.verts[:]+bm.edges[:]+bm.faces[:], plane_co=Vector((0, yc, zr))-n_*tol, plane_no=n_)
    mort = [f for f in bm.faces if (lambda c: c.y > -E-DEB+.02 and (c-Vector((0, yc, zr))+n_*tol).dot(n_) < 0)(f.calc_center_median())]
    bmesh.ops.delete(bm, geom=mort, context='FACES'); bm.to_mesh(o.data); bm.free(); return o
with dans("TOIT (amovible)"):
    OJ = []
    for s, nom in ((-1, "Est"), (1, "Ouest")):
        d = Vector((0, s*math.cos(PENTE), -math.sin(PENTE))); nn = Vector((0, s*math.sin(PENTE), math.cos(PENTE))); top = Vector((0, 0, zh2))
        OJ.append(couper_noue(ardoises("Toit_Chambre2_Ardoises_"+nom, s, top, d, nn, rh2, ry0, ry1)))
        V = [Vector((x, 0, 0))+p+nn*e for e in (0, -.10) for p in (top+d*rh2, top) for x in (ry0+.01, ry1)]; OJ.append(couper_noue(maillage("Toit_Chambre2_Support_"+nom, V, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (0, 2, 6, 4), (1, 5, 7, 3)], M["blanc"])))
        yg = s*(dh2+.06); n = 14; V = [(x, yg+.075*math.cos(math.pi*k/n+math.pi), zf+.075*math.sin(math.pi*k/n+math.pi)) for x in (ry0, -E-DEB) for k in range(n+1)]; OJ.append(couper_noue(maillage("Toit_Chambre2_Gouttiere_"+nom, V, [(k, k+1, n+2+k, n+1+k) for k in range(n)], M["zinc"], lisse=True)))
    x0_, x1_ = JX0-E, JX1+E; zp = lambda x: zh2-abs(x-yc2)*math.tan(PENTE)-.09; b0 = HM+.015; pr = [(x0_, b0), (x1_, b0), (x1_, zp(x1_)), (yc2, zp(yc2)), (x0_, zp(x0_))]
    OJ.append(maillage("Toit_Chambre2_Pignon", [(x, y, zz) for y in (JY0, JY0-E) for x, zz in pr], [(4, 3, 2, 1, 0), (5, 6, 7, 8, 9)]+[(i, (i+1) % 5, 5+(i+1) % 5, 5+i) for i in range(5)], M["enduit"]))
    with groupe("Toit_Chambre2_Faitage"):
        y = ry0
        while y < ry1-.5: cyl("p", (yc2, y, zh2-.045), .10, .40, M["ardoise"], 'Y', r2=.108, n=20); y += .39
    OJ.append(COL["TOIT (amovible)"].objects["Toit_Chambre2_Faitage"])
    for o in OJ: o.parent = TOIT; o.matrix_parent_inverse = Matrix.Translation(-Vector((LX/2, yc, HM)))

# ------------------------------------------------------------------ AVANT (d'après les photos du vrai chantier)
# Chaque surface note sa matière dans "avant", "chantier" et "finition". Ce qui n'existe
# qu'avant travaux est dans "<PIECE> - Avant". outils/etats.py passe d'un état à l'autre.
def mur_peint(nom, a, b, sale=None, force=.3, taux=.28, etire=(1, .8, 1)):
    m = Mat(nom); uv = m.coord("UV"); c = m.rampe(m.bruit(uv, 1.2, 6), [(.3, a), (.7, b)])
    if sale: c = m.melange(calc(m, 'MULTIPLY', m.rampe(m.bruit(m.coord("UV", etire), 1.6, 7, .65), [(.5, "#000000"), (.72, "#ffffff")]), taux), c, sale)
    m.base(c, .85); m.relief(m.bruit(uv, 55, 5, .7), force, .004); return m.m
def tomettes():
    """Terres cuites peintes en rouge, usées et irrégulières."""
    m = Mat("AVANT Tomettes rouges"); uv = m.coord("UV"); w = m.n("TexNoise"); m.val(w, Scale=2.5, Detail=2); m.l(uv, w.inputs["Vector"])
    s1 = m.n("VectorMath", operation='SCALE'); m.l(w.outputs["Color"], s1.inputs[0]); s1.inputs["Scale"].default_value = .035; ad = m.n("VectorMath", operation='ADD'); m.l(uv, ad.inputs[0]); m.l(s1.outputs[0], ad.inputs[1])
    b = m.n("TexBrick", offset=.45); m.val(b, Scale=1, Mortar_Size=.0045, Mortar_Smooth=.35, Brick_Width=.19, Row_Height=.17); m.l(ad.outputs[0], b.inputs["Vector"])
    for k, v in (("Color1", 0), ("Color2", 1), ("Mortar", .3)): b.inputs[k].default_value = (v, v, v, 1)
    c = m.melange(b.outputs["Color"], "#6a2420", "#8a352b"); us = m.bruit(uv, 5, 8, .72); c = m.melange(m.rampe(us, [(.60, "#000000"), (.72, "#8a8a8a")]), c, "#a06a52"); c = m.melange(b.outputs["Fac"], c, "#3f110f")
    m.base(c, .32); m.l(calc(m, 'ADD', .22, calc(m, 'MULTIPLY', us, .35)), m.p.inputs["Roughness"]); m.relief(calc(m, 'SUBTRACT', 1.0, b.outputs["Fac"]), .8, .006, m.relief(m.bruit(uv, 9, 5, .6), .35, .01)); return m.m
def rustine():
    m = Mat("AVANT Ciment peint en rouge"); uv = m.coord("Object"); f = m.bruit(uv, 3.2, 8, .7)
    m.base(m.melange(m.rampe(f, [(.57, "#000000"), (.60, "#d8d8d8")]), m.rampe(m.bruit(uv, 1.6, 5), [(.3, "#5c2422"), (.7, "#743230")]), "#b9a78f"), .6); m.relief(f, .4, .006); return m.m
def carreaux_salon():
    """33x33 crème, un carreau terre cuite de temps en temps."""
    m = Mat("AVANT Carrelage 33x33 crème et terre cuite"); uv = m.coord("UV"); l = .333
    s = m.n("SeparateXYZ"); m.l(uv, s.inputs[0]); i, j = (calc(m, 'FLOOR', calc(m, 'DIVIDE', s.outputs[k], l)) for k in (0, 1))
    rang = calc(m, 'FLOORED_MODULO', calc(m, 'ADD', i, calc(m, 'FLOOR', calc(m, 'DIVIDE', j, 3.0))), 3.0)
    tc = calc(m, 'MULTIPLY', calc(m, 'LESS_THAN', rang, .5), calc(m, 'LESS_THAN', calc(m, 'FLOORED_MODULO', j, 3.0), .5)); jt = bandes(m, uv, l, l, .0035)
    nu = m.rampe(m.bruit(uv, 7, 7, .65), [(.3, "#cfc0a6"), (.7, "#e6dcc8")]); c = m.melange(tc, nu, m.rampe(m.bruit(uv, 9, 7, .7), [(.3, "#a9694a"), (.7, "#c78a69")])); c = m.melange(jt, c, "#7f766a")
    m.base(c, .3); m.l(calc(m, 'ADD', .28, calc(m, 'MULTIPLY', jt, .6)), m.p.inputs["Roughness"]); m.relief(calc(m, 'SUBTRACT', 1.0, jt), .6, .002); return m.m
def moellons():
    m = Mat("AVANT Mur en moellons"); uv = m.coord("UV", (5.5, 11, 1)); v = m.n("TexVoronoi"); v.inputs["Scale"].default_value = 1; v.inputs["Randomness"].default_value = 1
    w = m.n("TexNoise"); m.val(w, Scale=1.2, Detail=5); m.l(uv, w.inputs["Vector"]); a = m.n("VectorMath", operation='ADD'); m.l(uv, a.inputs[0]); m.l(w.outputs["Color"], a.inputs[1]); m.l(a.outputs[0], v.inputs["Vector"])
    s = m.n("SeparateColor"); m.l(v.outputs["Color"], s.inputs[0]); c = m.rampe(s.outputs[0], [(0, "#8b7a62"), (.4, "#a8967a"), (.7, "#b79c78"), (1, "#c9bda4")])
    d = v.outputs["Distance"]; c = m.melange(m.rampe(d, [(.45, "#000000"), (.7, "#dddddd")]), c, "#a48562"); g = m.bruit(m.coord("UV"), 18, 8, .75)
    m.base(m.melange(m.rampe(g, [(.35, "#909090"), (.6, "#000000")]), c, "#5e4d3b"), .97); m.relief(calc(m, 'SUBTRACT', 1.0, d), 1.0, .05, m.relief(g, .8, .015)); return m.m
A_ = dict(ocre=mur_peint("AVANT Mur ocre", "#c99f62", "#dab77c", "#b08c5a"), jaune=mur_peint("AVANT Mur jaune", "#dcb574", "#e8c78c"), creme=mur_peint("AVANT Mur crème", "#d8c6a6", "#e4d5b9", "#c0a883"),
    blanc=mur_peint("AVANT Mur blanc fatigué", "#d5cfc4", "#e3ded4", "#c2b9a9"), sale=mur_peint("AVANT Enduit taché", "#aba08f", "#c6bcab", "#6f6353", .6, .55, (1.6, .35, 1)), moellons=moellons(), tomettes=tomettes(), salon=carreaux_salon(),
    vinyle=lames("AVANT Sol vinyle brun", "#5c4a42", "#83706a", "#40332d", ("#5e4c45", "#8a766d"), .45), beton=chape("AVANT Dalle béton usée", "#77756f", "#979389", .0, .9), faience=carreau("AVANT Faïence blanche 15x15", .15, .15, .003, "#e4ddd3", "#efe9e1", "#b9a994", .12, coat=.4))
M["plinthe_brune"] = uni("AVANT Plinthe brune", "#33241f", .4); M["beige"] = uni("AVANT Porte beige", "#d5c3a6", .5); M["facade_bleue"] = uni("AVANT Façade bleue", "#46587a", .5); M["pin"] = bois("AVANT Pin", "#a9733f", "#c89358", 0, .4); M["pin_v"] = bois("AVANT Pin (vertical)", "#8a5528", "#b0763f", 2, .4)
M["vieux_bois"] = bois("AVANT Vieux bois", "#2f2118", "#5e4532", 2, .9); M["emaille"] = uni("AVANT Email blanc", "#ece7de", .15, coat=.4); M["film"] = M["bache"]; M["jour"] = lumineux("AVANT Ciel du velux", "#dfeaf5", 5); M["placo_nu"] = uni("AVANT Plaque de plâtre", "#cfccbf", .9); M["suie"] = uni("AVANT Noir", "#17120f", .9); M["pierre_cal"] = uni("AVANT Pierre calcaire", "#cdb794", .85, grain=.03)
M["vb_y"], M["vb_x"] = bois("AVANT Vieux bois (y)", "#2f2118", "#5e4532", 1, .9), bois("AVANT Vieux bois (x)", "#2f2118", "#5e4532", 0, .9)
for p in PIECES:
    collection(p+" - Avant", COL[p], 'COLOR_03')
    for o in COL[p+" - A CARRELER"].objects:
        n = o.name; S_ = "Sol" in n or "Seuil" in n
        if "Plinthes" in n: continue
        if "etat_avant" in o: o["avant"] = o["chantier"] = o["etat_avant"]; continue
        if p == "CHAMBRE-2": o["finition"] = o.data.materials[0].name; o.data.materials[0].use_fake_user = True
        o["chantier"] = o["finition"] if p == "CHAMBRE-2" else o.data.materials[0].name; o.data.materials[0].use_fake_user = True
        m = {"SALLE-DE-BAIN": ("vinyle", "creme"), "SALON": ("salon", "jaune"), "CUISINE": ("vinyle", "blanc"), "ENTREE": ("salon", "jaune"), "BUANDERIE": ("beton", "sale"), "TERRASSE": (None, None), "CHAMBRE-2": ("tomettes", "ocre")}[p][0 if S_ else 1]
        if "Credence" in n: m = "faience" if "Nord" in n else "blanc"
        if n == "Buanderie_Mur_Ouest": m = "moellons"
        if n == "Entree_Seuil_SDB": m = "vinyle"
        if n == "Chambre2_Seuil": m = "salon"
        o["avant"] = A_[m].name if m else o["chantier"]; A_.get(m, o.data.materials[0]).use_fake_user = True; o.data.materials[0] = bpy.data.materials[o["avant"]]
def pan(nom, cote, fixe, a, b, z0, z1, mat, ouv=(), ep=.012):      # panneau rapporté sur un mur
    o = mur("SALLE-DE-BAIN", nom, cote, fixe, a, b, z0, z1, mat, ouv, ep); COL["SALLE-DE-BAIN - A CARRELER"].objects.unlink(o); COL[CIBLE[-1]].objects.link(o); return o
def solive(nom, a, b, axe, n, mat):
    o = barre(nom, a, b, axe, n)
    for k in [k for k in o.keys() if k.startswith("etat_") or k == "finition"]: del o[k]
    o.data.materials[0] = mat; return o
def convecteur(nom, axe, s0, s1, prof, sens, z0=.2, z1=.62):
    with groupe(nom):
        boite("p", P(axe, s0, prof, z0), P(axe, s1, prof+sens*.09, z1), M["blanc"], .01)
        for j in range(8): boite("p", P(axe, s0+.05, prof+sens*.088, z1-.09+j*.009), P(axe, s1-.05, prof+sens*.093, z1-.087+j*.009), M["anthra"], 0)
def vieille_porte(nom, axe, s0, s1, prof, sens, mat, h=2.03, vitre=False, cadre="blanc"):
    """Porte fermée posée contre un mur ou dans une ouverture."""
    b = lambda a0, a1, z0, z1, d0, d1, m, bi=.004: boite("p", P(axe, a0, prof+sens*d0, z0), P(axe, a1, prof+sens*d1, z1), M[m], bi)
    with groupe(nom):
        for q in ((s0-.06, s0, 0, h+.06), (s1, s1+.06, 0, h+.06), (s0, s1, h, h+.06)): b(*q, 0, .035, cadre)
        b(s0, s1, .008, h, 0, .02, mat); c = .11
        for z0, z1 in ((.14, .92), (1.04, h-.12)):
            v = vitre and z0 > 1
            for q in ((s0+c, s0+c+.02, z0, z1), (s1-c-.02, s1-c, z0, z1), (s0+c, s1-c, z0, z0+.02), (s0+c, s1-c, z1-.02, z1)): b(*q, .018, .030, mat)
            if v: b(s0+c+.02, s1-c-.02, z0+.02, z1-.02, .019, .024, "ecran", 0)
        b(s1-.075, s1-.045, .93, 1.12, .02, .028, "inox"); tube("p", [P(axe, s1-.06, prof+sens*.02, 1.05), P(axe, s1-.06, prof+sens*.07, 1.05), P(axe, s1-.17, prof+sens*.07, 1.05)], .009, M["inox"], .02)

with dans("SALLE-DE-BAIN - Avant"):
    bx0, bx1, by0, by1 = x0b+.012, x0b+1.66, LY-.74, LY-.012
    with dans("SALLE-DE-BAIN - Avant"): panneau("SDB_Avant_Sol", (x0b, yn, -.006), (1, 0, 0), XD-x0b, LY-yn, .012, A_["vinyle"], v=(0, 1, 0))
    pan("SDB_Avant_Faience_nord", 'N', LY-.01, x0b+.01, bx1+.04, 0, 1.80, A_["faience"]); pan("SDB_Avant_Faience_ouest", 'O', x0b+.01, by0-.10, LY-.01, 0, 1.80, A_["faience"])
    pan("SDB_Avant_Tablier", 'N', by0+.02, bx0, bx1-.02, .10, .54, A_["faience"]); pan("SDB_Avant_Tablier_cote", 'O', bx1-.03, by0+.02, by1, .10, .54, A_["faience"])
    with groupe("SDB_Avant_Baignoire"):
        # cuve : anneaux de rectangle arrondi, du rebord au fond
        N = 64; cx, cy = (bx0+bx1)/2, (by0+by1)/2; a, b = (bx1-bx0)/2, (by1-by0)/2
        def rr(u, w, e, z): return [(cx+u*math.copysign(abs(math.cos(t))**e, math.cos(t)), cy+w*math.copysign(abs(math.sin(t))**e, math.sin(t)), z) for t in [2*math.pi*k/N for k in range(N)]]
        R = [rr(a, b, .02, .54), rr(a, b, .02, .575), rr(a-.01, b-.01, .05, .585), rr(a-.075, b-.07, .3, .583), rr(a-.10, b-.09, .35, .56), rr(a-.17, b-.13, .4, .28), rr(a-.24, b-.19, .45, .20), rr(.02, .02, 1, .195)]
        maillage("p", sum(R, []), [(i*N+j, i*N+(j+1) % N, (i+1)*N+(j+1) % N, (i+1)*N+j) for i in range(len(R)-1) for j in range(N)], M["emaille"], lisse=True)
        x_, y_ = bx0+.035, cy; boite("p", (x_-.02, y_-.07, .585), (x_+.03, y_+.07, .65), M["chrome"], .015); tube("p", [(x_, y_, .64), (x_+.03, y_, .70), (x_+.15, y_, .665)], .014, M["chrome"], .03); cyl("p", (x_+.105, cy, .46), .025, .006, M["chrome"], 'X')
        boite("p", (bx0, by0+.018, .005), (bx1-.03, by0+.03, .10), M["plinthe_brune"], .002)
    with groupe("SDB_Avant_Chauffe_eau"): cyl("p", (x0b+.27, 7.22, 1.02), .245, 1.38, M["emaille"], n=56); cyl("p", (x0b+.27, 7.22, .97), .20, .05, M["blanc"], n=48); [tube("p", [(x0b+.27, 7.22+d, .98), (x0b+.27, 7.22+d, .80), (x0b+.03, 7.22+d, .72)], .009, M["cuivre"], .04) for d in (-.08, .08)]
    with groupe("SDB_Avant_Lavabo"):
        lx, ly = x0b+.30, 6.60; N = 56
        def ov(u, w, z, dx=0): return [(lx+dx+u*math.copysign(abs(math.cos(t))**.7, math.cos(t)), ly+w*math.copysign(abs(math.sin(t))**.7, math.sin(t)), z) for t in [2*math.pi*k/N for k in range(N)]]
        R = [ov(.10, .12, .62), ov(.20, .27, .70), ov(.25, .34, .80), ov(.255, .345, .84), ov(.24, .33, .85), ov(.17, .25, .842, .03), ov(.15, .22, .80, .03), ov(.09, .13, .73, .03), ov(.01, .01, .725, .03)]
        maillage("p", sum(R, []), [(i*N+j, i*N+(j+1) % N, (i+1)*N+(j+1) % N, (i+1)*N+j) for i in range(len(R)-1) for j in range(N)], M["emaille"], lisse=True)
        cyl("p", (lx-.06, ly, 0), .10, .66, M["emaille"], r2=.075, n=40); tube("p", [(lx-.2, ly, .85), (lx-.2, ly, .93), (lx-.02, ly, .97), (lx-.01, ly, .94)], .012, M["chrome"], .03); cyl("p", (lx-.2, ly+.09, .85), .018, .05, M["chrome"])
    with groupe("SDB_Avant_Bouche_VMC"): cyl("p", (x0b+.36, LY-.05, 2.18), .085, .04, M["blanc"], 'Y', n=48); cyl("p", (x0b+.36, LY-.056, 2.18), .05, .01, M["peinture_gris"], 'Y', n=40)
    convecteur("SDB_Avant_Convecteur", 'y', 6.75, 7.4, XD-.01, -1, .15, .6)
    plinthe("SDB_Avant_Plinthes", [((bx1+.04, LY-.024), (XD-.01, LY-.01)), ((XD-.024, yn+.01), (XD-.01, LY-.01)), ((x0b+.01, P_SDB[1]+.05), (x0b+.024, by0-.1))], M["plinthe_brune"])
with dans("SALON - Avant"):
    X = x0s+.01; CP = .42
    boite("Salon_Avant_Cheminee", (X, .98, 0), (X+CP, 2.28, H), M["peinture"], .006)
    with groupe("Salon_Avant_Insert"):
        f = X+CP
        for q in ((1.12, 1.28, .38, 1.22), (1.98, 2.14, .38, 1.22), (1.12, 2.14, .30, .47), (1.12, 2.14, 1.10, 1.28)): boite("p", (f-.01, q[0], q[2]), (f+.05, q[1], q[3]), M["pierre_cal"], .02)
        boite("p", (f-.005, 1.27, .46), (f+.012, 1.99, 1.11), M["noir"], .004); boite("p", (f+.010, 1.33, .52), (f+.018, 1.93, 1.05), M["ecran"], .003); boite("p", (f+.016, 1.90, .76), (f+.045, 1.92, .88), M["inox"], .003)
        boite("p", (f-.004, 1.24, 1.78), (f+.012, 2.02, 2.02), M["blanc"], .004); boite("p", (f+.008, 1.28, 1.81), (f+.014, 1.98, 1.99), M["suie"], 0)
    with groupe("Salon_Avant_Niche"):
        for q in ((.02, .10), (.90, .98)): boite("p", (X, q[0], 0), (X+.36, q[1], H), A_["jaune"], .003)
        boite("p", (X, .10, 2.0), (X+.36, .90, H), A_["jaune"], 0); boite("p", (X, .10, 0), (X+.02, .90, 2.0), M["peinture_gris"], 0)
        for z in (.5, .95, 1.4): boite("p", (X, .10, z), (X+.32, .90, z+.04), M["peinture_gris"], .003)
    boite("Salon_Avant_Poutre", (x0s+.01, 2.62, H-.20), (LX-.01, 2.84, H), vu_dessous(uni("AVANT Poutre peinte en gris", "#b9b2a6", .7)), .008)
    vieille_porte("Salon_Avant_Porte", 'y', 3.62, 4.42, X, 1, "blanc")
    with groupe("Salon_Avant_Tablette"): boite("p", (X, 2.70, 1.52), (X+.16, 3.12, 1.54), M["blanc"], .003); [boite("p", (X, y, 1.36), (X+.12, y+.012, 1.52), M["blanc"], .002) for y in (2.76, 3.04)]
    with groupe("Salon_Avant_Prises"): [(boite("p", (X, y-.04, z-.04), (X+.012, y+.04, z+.04), M["blanc"], .004), cyl("p", (X+.012, y, z), .022, .002, M["peinture_gris"], 'X')) for y, z in ((3.24, 1.62), (3.2, .3), (3.2, .39))]
    convecteur("Salon_Avant_Convecteur", 'x', 4.42, 5.08, .01, 1, .15, .62)
    plinthe("Salon_Avant_Plinthes", [((X, 2.28), (X+.012, 3.56)), ((X, 4.48), (X+.012, YB-.01)), ((P_J[1]+.05, .01), (BAIE[0], .022)), ((BAIE[1], .01), (LX-.01, .022)), ((PASS[1]+.05, YB-.022), (OUV_CUI[0]-.05, YB-.01)), ((LX-.022, P_CH[1]+.05), (LX-.01, YB-.01))], uni("AVANT Plinthe carrelée", "#b9b0a2", .35))
    with groupe("Salon_Avant_Poteaux"):
        for x in (OUV_CUI[0]+.005, OUV_CUI[1]-.185): boite("p", (x, YB-.03, 0), (x+.18, yn+.03, 2.08), M["pin_v"], .012)
        boite("p", (OUV_CUI[0], YB-.035, 2.06), (OUV_CUI[1], yn+.035, 2.25), M["pin"], .012)
with dans("CUISINE - Avant"):
    Y = LY-.01
    with groupe("Cuisine_Avant_Meubles"):
        bl, pi = M["facade_bleue"], M["pin"]
        boite("p", (8.88, Y-.56, .10), (11.28, Y, .86), M["blanc"], 0); boite("p", (8.88, Y-.50, 0), (11.28, Y, .10), M["blanc"], 0); boite("p", (8.88, Y-.62, .86), (11.94, Y, .90), pi, .006)
        def fac(a, b, z0, z1):      # façade bleue bordée de pin
            boite("p", (a+.004, Y-.585, z0), (b-.004, Y-.56, z1), pi, .003); boite("p", (a+.03, Y-.592, z0+.026), (b-.03, Y-.584, z1-.026), bl, 0); boite("p", ((a+b)/2-.05, Y-.612, z1-.052), ((a+b)/2+.05, Y-.59, z1-.040), M["inox"], .003)
        for z0, z1 in ((.12, .36), (.37, .61), (.62, .85)): fac(8.90, 9.34, z0, z1)
        for a, b in ((9.98, 10.41), (10.41, 10.84), (10.84, 11.27)): fac(a, b, .12, .66); fac(a, b, .67, .85)
        boite("p", (9.35, Y-.59, .12), (9.97, Y-.56, .85), M["inox"], .004); boite("p", (9.42, Y-.596, .22), (9.90, Y-.588, .60), M["ecran"], .003); boite("p", (9.40, Y-.62, .65), (9.92, Y-.60, .67), M["inox"], .004); [cyl("p", (9.45+.1*i, Y-.605, .765), .016, .02, M["noir"], 'Y') for i in range(5)]
        boite("p", (11.32, Y-.56, .02), (11.90, Y, .84), M["zinc"], .004); boite("p", (11.33, Y-.575, .12), (11.89, Y-.555, .83), M["zinc"], .006); boite("p", (11.33, Y-.58, .70), (11.89, Y-.57, .73), M["anthra"], .002)
        boite("p", (9.40, Y-.55, .90), (9.94, Y-.08, .908), M["noir"], .003)
        for x, y in ((9.54, Y-.42), (9.80, Y-.42), (9.54, Y-.20), (9.80, Y-.20)): cyl("p", (x, y, .908), .045, .012, M["anthra"])
        for y in (Y-.42, Y-.20): boite("p", (9.43, y-.006, .922), (9.91, y+.006, .932), M["noir"], .002)
        boite("p", (10.30, Y-.52, .899), (11.15, Y-.10, .906), M["emaille"], .003); boite("p", (10.34, Y-.48, .9062), (10.70, Y-.14, .9068), M["peinture_gris"], 0)
        tube("p", [(10.52, Y-.07, .90), (10.52, Y-.07, 1.08), (10.52, Y-.27, 1.12), (10.52, Y-.28, 1.08)], .011, M["inox"], .04)
    with groupe("Cuisine_Avant_Hotte"):      # manteau maçonné
        V = [(9.24, Y-.60, 1.50), (10.08, Y-.60, 1.50), (10.08, Y, 1.50), (9.24, Y, 1.50), (9.24, Y-.42, H), (10.08, Y-.42, H), (10.08, Y, H), (9.24, Y, H)]
        maillage("p", V, [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (3, 0, 4, 7)], M["peinture"]); boite("p", (9.22, Y-.62, 1.50), (10.10, Y, 1.55), M["pierre_cal"], .006)
    with groupe("Cuisine_Avant_Meuble_haut"):
        boite("p", (8.88, Y-.32, 1.52), (9.22, Y, 2.18), M["pin_v"], .004); boite("p", (8.91, Y-.33, 1.55), (9.19, Y-.318, 2.15), bl, 0)
    vieille_porte("Cuisine_Avant_Porte_1", 'y', 6.62, 7.36, x0c+.01, 1, "blanc"); vieille_porte("Cuisine_Avant_Porte_2", 'y', 5.52, 6.26, x0c+.01, 1, "beige", cadre="beige")
    vieille_porte("Cuisine_Avant_Porte_vitree", 'y', 5.02, 5.84, LX-.01, -1, "pin_v", vitre=True, cadre="pin_v")
    convecteur("Cuisine_Avant_Convecteur", 'y', 6.25, 6.95, LX-.01, -1, .2, .62)
    sp_ = [vu_dessous(uni("AVANT Solives blanches", "#e0dacd", .75))]
    x = x0c+.24; i = 0
    while x < LX-.1: i += 1; solive(f"Cuisine_Avant_Solive_{i:02d}", (x-.045, yn+.01, H-.12), (x+.045, LY-.01, H), 1, 9, sp_[0]); x += .40
    solive("Cuisine_Avant_Poutre", (x0c+.01, 6.36, H-.27), (LX-.01, 6.60, H-.06), 0, 9, sp_[0])
    plinthe("Cuisine_Avant_Plinthes", [((LX-.024, 5.92), (LX-.01, LY-.01)), ((x0c+.01, 7.44), (x0c+.024, LY-.01)), ((x0c+.01, 6.33), (x0c+.024, 6.55)), ((x0c+.01, yn+.01), (x0c+.024, 5.45)), ((11.95, LY-.024), (LX-.01, LY-.01))], M["plinthe_brune"])
with dans("ENTREE - Avant"): plinthe("Entree_Avant_Plinthes", [((x0e+.01, yn+.01), (x0e+.022, P_AE[0]-.05)), ((x0e+.01, P_AE[1]+.05), (x0e+.022, LY-.01)), ((XC-.022, P_SDB[1]+.05), (XC-.01, LY-.01))], M["blanc"])
with dans("PLAFONDS"):      # charpente gardée après travaux
    lz = {0: poutre("AVANT Poutre rosée", 0, 1.7, "#e6d4c3"), 1: poutre("AVANT Solives rosées", 1, 1.7, "#e6d4c3")}
    x = JX0+.24; i = 0
    while x < JX1-.1: i += 1; solive(f"Chambre2_Solive_{i:02d}", (x-.055, JY0+.01, HC-.16), (x+.055, JY1-.01, HC), 1, 14, lz[1]); x += .42
    solive("Chambre2_Poutre", (JX0+.01, -3.55, HC-.38), (JX1-.01, -3.27, HC-.10), 0, 12, lz[0])
with dans("CHAMBRE-2 - Avant"):
    g = .012; plinthe("Chambre2_Avant_Plinthes", [((JX0+g, JY0+g), (JX1-g, JY0+2*g)), ((JX1-2*g, JY0+g), (JX1-g, JY1-g)), ((JX0+g, JK1+g), (JX0+2*g, JY1-g)), ((JX0+g, JY0+g), (JX0+2*g, JK0-g)), ((JX0+JKP+g, JK0-g), (JX0+JKP+2*g, JK1+g)), ((JX0+g, JK1+g), (JX0+JKP+g, JK1+2*g)), ((JX0+g, JK0-2*g), (JX0+JKP+g, JK0-g)), ((JX0+g, JY1-2*g), (P_J[0]-.05, JY1-g))], M["pin"])
    convecteur("Chambre2_Avant_Convecteur", 'x', 1.75, 2.45, JY0+.01, 1, .22, .66)
    # sol : ancienne reprise au ciment, bord irrégulier
    rg = random.Random(12); bord = [(4.40, -3.05), (3.75, -3.0), (3.35, -2.75), (3.12, -2.25), (2.95, -1.7), (2.72, -1.2), (2.62, -.72), (2.6, -.33), (4.40, -.33)]; pts = []
    for q0, q1 in zip(bord, bord[1:]+bord[:1]):
        k = 14 if q0[0] < 4.39 or q1[0] < 4.39 else 1
        pts += [(q0[0]+(q1[0]-q0[0])*t/k+(rg.uniform(-.035, .035) if t else 0), q0[1]+(q1[1]-q0[1])*t/k+(rg.uniform(-.03, .03) if t else 0), .0025) for t in range(k)]
    pts = [(min(max(x, .02), 4.40), min(max(y, JY0+.02), -.32), z) for x, y, z in pts]
    maillage("Chambre2_Avant_Reprise_ciment", pts, [tuple(range(len(pts)))[::-1]], rustine())
    with groupe("Chambre2_Avant_Prises"): [boite("p", (x-.04, JY0+.01, .24), (x+.04, JY0+.022, .32), M["blanc"], .004) for x in (.62, .71, 3.5)]; boite("p", (JX0+JKP+.01, -4.62, .22), (JX0+JKP+.022, -4.48, .38), M["blanc"], .004)
    with groupe("Chambre2_Avant_Ampoule"): tube("p", [(1.55, -3.24, HC-.3), (1.56, -3.23, HC-.46)], .003, M["noir"]); cyl("p", (1.56, -3.23, HC-.51), .017, .06, M["blanc"]); coussin("p", (1.56, -3.23, HC-.555), (.065, .065, .085), M["ampoule"], exp=1, creux=0)
with dans("BUANDERIE - Avant"):
    YM = 5.35      # marche et vieux pan de bois : on passe du couloir à l'arrière
    boite("Buanderie_Avant_Marche", (.01, YM, 0), (XA-.01, LY-.01, .20), A_["beton"], .012)
    pan("Buanderie_Avant_Soubassement", 'O', .01, .01, YM, 0, .34, chape("AVANT Soubassement ciment", "#4c4e4e", "#6a6b69", 0, .3), (), .035)
    with groupe("Buanderie_Avant_Pan_de_bois"):
        vb = M["vieux_bois"]
        for x in (.02, .70, 2.36): boite("p", (x, YM, .0 if x != .70 else .2), (x+.15, YM+.15, H), vb, .012)
        boite("p", (.02, YM-.01, 2.12), (XA-.02, YM+.16, 2.34), M["vb_x"], .015)
        o = boite("p", (-.05, -.05, -.62), (.05, .05, .62), vb, .01); o.matrix_basis = Matrix.Translation((2.86, YM+.07, 1.62)) @ Matrix.Rotation(math.radians(40), 4, 'Y')
        boite("p", (.17, YM+.05, .2), (.70, YM+.10, 2.12), A_["sale"], 0)
    with groupe("Buanderie_Avant_Echelle"):
        p0, p1 = Vector((1.62, 6.55, .2)), Vector((1.88, 7.35, H-.02))
        for s in (-.24, .24): tube("p", [p0+Vector((s, 0, 0)), p1+Vector((s*.94, 0, 0))], .026, vb)
        for k in range(1, 10): c = p0.lerp(p1, k/10); boite("p", (c.x-.24, c.y-.045, c.z-.011), (c.x+.24, c.y+.045, c.z+.011), M["pin"], .003)
    # bâche plastique tendue contre le mur de droite
    M["bac"] = uni("AVANT Bac plastique", "#34383b", .45); n, k = 46, 26; V = [(XA-.05-.05*abs(math.sin(6*u/n*3+2.2*math.sin(3*v/k)))-.10*(1-v/k)**2, 4.02+u/n*1.30, .02+v/k*1.95-.22*math.sin(math.pi*u/n)*(v/k)) for u in range(n+1) for v in range(k+1)]
    maillage("Buanderie_Avant_Bache", V, [(u*(k+1)+v, (u+1)*(k+1)+v, (u+1)*(k+1)+v+1, u*(k+1)+v+1) for u in range(n) for v in range(k)], M["bache"], lisse=True)
    with groupe("Buanderie_Avant_Poubelle"):
        V = [(sx*(.21+.05*t), sy*(.25+.05*t), .06+.86*t) for t in (0, 1) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]; V = [(x+2.86, y+4.62, z) for x, y, z in V]
        maillage("p", V, [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], M["bac"]); boite("p", (2.57, 4.29, .92), (3.15, 4.95, .98), M["bac"], .02); tube("p", [(2.64, 4.98, .93), (3.08, 4.98, .93)], .016, M["bac"]); [cyl("p", (x, 4.9, .09), .09, .05, M["bac"], 'X') for x in (2.60, 3.06)]
    with groupe("Buanderie_Avant_Tuyau_PVC"): tube("p", [(XA-.10, 3.86, 0), (XA-.10, 3.86, 2.02), (XA-.12, 3.2, 2.2), (XA-.12, .4, 2.26)], .05, M["pvc"], .12); [cyl("p", (XA-.10, 3.86, z), .056, .06, M["pvc"]) for z in (.55, 1.7)]
    boite("Buanderie_Avant_Panne", (XA-.32, .02, 2.28), (XA-.14, YM, 2.48), vu_dessous(M["vb_y"]), .012)
    with groupe("Buanderie_Avant_Rampant"):      # morceau de plafond en pente et fenêtre de toit
        vp = vu_dessous(M["placo_nu"]); R = Matrix.Translation((XA-.30, 0, 2.20)) @ Matrix.Rotation(math.radians(9), 4, 'Y'); n0 = len(CAPTURE[-1])
        for a, b in (((-1.9, 1.95, 0), (0, 2.45, .02)), ((-1.9, 3.35, 0), (0, 3.9, .02)), ((-1.9, 2.45, 0), (-1.40, 3.35, .02)), ((-.62, 2.45, 0), (0, 3.35, .02))): boite("p", a, b, vp, 0)
        cad = vu_dessous(bois("AVANT Cadre velux", "#7a4526", "#a3663b", 1))
        for a, b in (((-1.42, 2.43, -.03), (-1.36, 3.37, .05)), ((-.66, 2.43, -.03), (-.60, 3.37, .05)), ((-1.40, 2.43, -.03), (-.62, 2.49, .05)), ((-1.40, 3.31, -.03), (-.62, 3.37, .05))): boite("p", a, b, cad, .004)
        boite("p", (-1.38, 2.47, .02), (-.64, 3.33, .03), vu_dessous(M["jour"]) if False else M["jour"], 0)
        for o in CAPTURE[-1][n0:]: o.matrix_basis = R @ o.matrix_basis
    vieille_porte("Buanderie_Avant_Porte_fond", 'x', P_GAR[0]+.02, P_GAR[1]-.02, LY+.02, -1, "beige", vitre=True, cadre="vieux_bois")
    boite("Buanderie_Avant_Carton", (3.05, 1.7, 0), (3.33, 1.73, .8), M["carton"], .002, rot=74)
    with groupe("Buanderie_Avant_Hublot"): cyl("p", (XA-.05, 3.0, 1.85), .11, .04, M["blanc"], 'X', n=40); cyl("p", (XA-.07, 3.0, 1.85), .085, .03, M["emaille"], 'X', n=40)
    ampoule("Ampoule_Buanderie", 1.5, 4.6)
with dans("STRUCTURE"): vieille_porte("Porte_buanderie_exterieure", 'x', P_GAR[0]+.02, P_GAR[1]-.02, LY+.20, 1, "bleu", cadre="anthra")
with dans("FINITIONS (cachées)"):
    g = .012; plinthe("Chambre2_Plinthes", [((JX0+g, JY0+g), (JX1-g, JY0+2*g)), ((JX1-2*g, JY0+g), (JX1-g, JY1-g)), ((JX0+g, JK1+g), (JX0+2*g, JY1-g)), ((JX0+JKP+g, JK0-g), (JX0+JKP+2*g, JK1+g))], M["blanc"])
# le fichier est enregistré "avant travaux"
for p in PIECES:
    if p not in ("CHAMBRE", "TERRASSE"): c = COL[p+" - Chantier"] if p+" - Chantier" in COL else None; c and (setattr(c, "hide_render", True), setattr(c, "hide_viewport", True))
for o in COL["SALON - Mobilier"].objects[:]+COL["CUISINE - Mobilier"].objects[:]+[o for o in COL["SALLE-DE-BAIN - Mobilier"].objects if o.name in GARDE]: o["pas_avant"] = 1; o.hide_render = o.hide_viewport = True

# ------------------------------------------------------------------ lumières
AZ, EL = math.radians(148), math.radians(43)          # soleil sud-est
dirs = Vector((math.sin(AZ)*math.cos(EL), math.cos(AZ)*math.cos(EL), math.sin(EL)))
with dans("LUMIERES"):
    l = bpy.data.lights.new("Soleil", 'SUN'); l.energy = 5.0; l.angle = math.radians(1.2); l.color = (1, .94, .85)
    o = lier(bpy.data.objects.new("Soleil", l)); o.rotation_euler = dirs.to_track_quat('Z', 'Y').to_euler(); o.location = (6, -4, 9)
    def appoint(nom, loc, taille, watts, vers=(0, 0, -1), couleur=(1, .97, .93)):
        l = bpy.data.lights.new(nom, 'AREA'); l.shape = 'RECTANGLE'; l.size, l.size_y = taille; l.color = couleur
        o = lier(bpy.data.objects.new(nom, l)); o.location = loc; o.rotation_euler = (-Vector(vers)).to_track_quat('Z', 'Y').to_euler()
        o.visible_camera = False; o.visible_glossy = False
        for f in range(1, FIN+1): l.energy = watts*smooth((f-38)/28); l.keyframe_insert("energy", frame=f)
    ciel = (.93, .97, 1)
    for n, (a, b, c, d) in PL.items():
        s = (c-a)*(d-b); appoint("Appoint_"+n, ((a+c)/2, (b+d)/2, H-.14 if n in ("Cuisine", "Chambre2") else H-.03), ((c-a)*.8, (d-b)*.8), s*{"SDB": 5.0, "Entree": 5.0, "Buanderie": 4.0, "Chambre2": 3.6, "Salon": 3.2, "Cuisine": 4.0, "Chambre": 3.2}[n])
    def jour(nom, axe, o, prof, vers, w):
        a, b, z0, z1 = o; appoint("Jour_"+nom, P(axe, (a+b)/2, prof, (z0+z1)/2), ((b-a)*.9, (z1-z0)*.9), w*(b-a)*(z1-z0), vers, ciel)
    jour("Baie_salon", 'x', BAIE, -.05, (0, 1, -.15), 22); jour("Fenetre_salon_sud", 'x', F_SAL_S, -.05, (0, 1, -.15), 22); jour("Porte_chambre", 'y', P_CH, LX+.05, (-1, 0, -.15), 22)
    jour("Fenetre_chambre_1", 'y', F_CH1, HX1+.05, (-1, 0, -.15), 26); jour("Fenetre_chambre_2", 'y', F_CH2, HX1+.05, (-1, 0, -.15), 26)
    jour("Fenetre_cuisine_est", 'y', F_CUI_E, LX+.05, (-1, 0, -.15), 22); jour("Fenetre_cuisine_nord", 'x', F_CUI_N, LY+.05, (0, -1, -.15), 22)
    jour("Fenetre_SDB", 'x', F_SDB, LY+.05, (0, -1, -.15), 45); jour("Porte_entree", 'x', (4.95, 5.2, .1, 2.1), LY+.05, (0, -1, -.1), 45); jour("Porte_buanderie", 'x', (1.25, 1.88, 1.1, 1.95), LY+.05, (0, -1, -.15), 40); jour("Fenetre_chambre2", 'x', F_J, JY0-.05, (0, 1, -.15), 34)
w = bpy.data.worlds.new("Ciel"); sc.world = w; w.use_nodes = True; nt = w.node_tree
sky = nt.nodes.new("ShaderNodeTexSky"); sky.sky_type = 'MULTIPLE_SCATTERING'; sky.sun_disc = False; sky.sun_elevation = EL; sky.sun_rotation = AZ
hs = nt.nodes.new("ShaderNodeHueSaturation"); hs.inputs["Saturation"].default_value = .5; nt.links.new(sky.outputs[0], hs.inputs["Color"])
nt.links.new(hs.outputs[0], nt.nodes["Background"].inputs[0]); nt.nodes["Background"].inputs[1].default_value = .18

# ------------------------------------------------------------------ caméras d'ouverture
CENTRE = Vector((7.6, 1.15, .9))
AZC, ELC, DIST, F0 = math.radians(40), math.radians(47), 43.0, 38
DEPART = CENTRE+DIST*Vector((math.cos(ELC)*math.cos(AZC), -math.cos(ELC)*math.sin(AZC), math.sin(ELC)))
VISEE0 = CENTRE+Vector((0, 0, 1.3))
#        nom affiché        arrivée             point visé           focale décalage vertical
VUES = {
 "salle-de-bain": ("salle-de-bain", (8.05, 5.12, 1.55), (6.75, 8.0, 1.18), 21, -.04),
 "salon":         ("salon",         (9.15, 3.95, 1.55), (5.0, 1.55, .95), 23, -.04),
 "cuisine":       ("cuisine",       (11.55, 5.15, 1.60), (9.65, 7.5, 1.12), 21, -.04),
 "entree":        ("entree",        (4.95, 5.16, 1.55), (4.45, 8.2, 1.05), 21, -.04),
 "buanderie":        ("buanderie",        (2.35, .75, 1.60), (1.62, 6.2, .98), 22, -.04),
 "chambre":       ("chambre",       (13.0, -.85, 1.50), (15.75, 4.7, 1.22), 16, -.02),
 "chambre-2":     ("chambre-2",     (3.98, -.72, 1.60), (1.75, -6.1, 1.05), 16, -.02),
 "terrasse":      ("terrasse",      (11.4, -5.0, 1.70), (6.6, -.9, 1.15), 23, -.02),
}
ARR = 84      # image d'arrivée ; 84 à 90 = plan fixe
def herm(t, a, b, ma, mb): return (2*t**3-3*t*t+1)*a+(t**3-2*t*t+t)*ma+(-2*t**3+3*t*t)*b+(t**3-t*t)*mb
def avance(f):
    if f <= 30: t = (f-1)/29; return herm(t, 0, .035, .02, .09)
    t = min((f-30)/(ARR-30), 1); return herm(t, .035, 1, .09*54/29, 0)
CAMS = {}
with dans("CAMERAS"):
    for cle, (nom, arr, vis, foc, dec_) in VUES.items():
        cd = bpy.data.cameras.new("Cam_"+nom); cam = lier(bpy.data.objects.new("Cam_Ouverture_"+nom, cd))
        cd.sensor_fit = 'VERTICAL'; cd.sensor_height = 36; cd.clip_start = .05; cd.clip_end = 300; cam.rotation_mode = 'QUATERNION'
        A, Vz = Vector(arr), Vector(vis); haut = A+Vector((0, 0, 9 if cle != "terrasse" else 6)); c1 = DEPART.lerp(haut, .55)+Vector((0, 0, 1.5))
        qp = None; prev = None
        for f in range(1, FIN+1):
            s = avance(f); i = 1-s
            p = DEPART*i**3+c1*3*i*i*s+haut*3*i*s*s+A*s**3
            v = VISEE0.lerp(Vz, smooth(min(s*1.18, 1)))
            q = (v-p).to_track_quat('-Z', 'Y')
            if qp: q.make_compatible(qp)
            qp = q; cam.location = p; cam.rotation_quaternion = q; cd.lens = F0+(foc-F0)*smooth(s); cd.shift_y = dec_*smooth(s)
            cam.keyframe_insert("location", frame=f); cam.keyframe_insert("rotation_quaternion", frame=f); cd.keyframe_insert("lens", frame=f); cd.keyframe_insert("shift_y", frame=f)
            if cle != "terrasse" and p.z < 2.95:      # la caméra ne traverse aucun mur
                a, b, c, d = PL[{"salle-de-bain": "SDB", "salon": "Salon", "cuisine": "Cuisine", "entree": "Entree", "buanderie": "Buanderie", "chambre": "Chambre", "chambre-2": "Chambre2"}[cle]]
                assert a+.08 < p.x < c-.08 and b+.08 < p.y < d-.08, (cle, f, p)
        CAMS[cle] = cam
sc.camera = CAMS["salon"]

# ------------------------------------------------------------------ rendu
r = sc.render; r.engine = 'CYCLES'; r.resolution_x, r.resolution_y, r.resolution_percentage = 1080, 1920, 100
r.fps = 30; sc.frame_start, sc.frame_end = 1, FIN; r.use_motion_blur = True; r.motion_blur_shutter = .35
cy = sc.cycles; cy.samples = 32; cy.use_adaptive_sampling = True; cy.adaptive_threshold = .03; cy.use_denoising = True; cy.denoiser = 'OPENIMAGEDENOISE'
cy.max_bounces = 8; cy.diffuse_bounces = 4; cy.glossy_bounces = 4; cy.transparent_max_bounces = 16; cy.sample_clamp_indirect = 4; cy.caustics_reflective = cy.caustics_refractive = False
r.use_persistent_data = True
sc.view_settings.view_transform = 'AgX'
try: sc.view_settings.look = 'AgX - Medium High Contrast'
except TypeError: print("look indisponible")
sc.view_settings.exposure = 0
sc.unit_settings.system = 'METRIC'
sc.frame_set(1)
bpy.data.orphans_purge(do_recursive=True)
if __name__ == "__main__":
    bpy.ops.wm.save_as_mainfile(filepath=SORTIE, compress=True)
    print("OK", SORTIE, len(bpy.data.objects), "objets")
