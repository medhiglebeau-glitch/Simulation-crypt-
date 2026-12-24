"""Images 3D (fond transparent) posées sur les photos du chantier.
    <python avec bpy> chantiers/wc-natte/images.py -- <dossier> <échelle %> <échantillons> A|B|C [n1,n2,... | pas de]
IPSRENDU=15 : une image sur deux. REPRISE=1 : saute les images déjà faites. La caméra est celle de la photo.
"""
import bpy, math, os, random, sys
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import *; import deroule as dr
DOS, ECH, ECHANT, SEQ = sys.argv[sys.argv.index("--")+1:][:4]; RESTE = sys.argv[sys.argv.index("--")+5:]
TEX = os.path.join(ICI, "textures"); os.makedirs(DOS, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; col = sc.collection
r = sc.render; r.engine = "CYCLES"; cy = sc.cycles; cy.samples = int(ECHANT); cy.use_denoising = True; cy.max_bounces = 3; cy.transparent_max_bounces = 12; cy.use_adaptive_sampling = True
r.film_transparent = True; r.use_persistent_data = True; r.image_settings.file_format = "PNG"; r.image_settings.color_mode = "RGBA"
r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, int(ECH); sc.view_settings.view_transform = "Standard"
if os.environ.get("COEURS"): r.threads_mode = "FIXED"; r.threads = int(os.environ["COEURS"])
i = 0 if SEQ == "A" else 1; R, o = camera(i)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); col.objects.link(cam); sc.camera = cam
M = np.eye(4); M[:3, :3] = R.T@np.diag([1, -1, -1]); M[:3, 3] = o; cam.matrix_world = Matrix(M.tolist())
cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 24; cam.data.lens = FOC/H*24; cam.data.clip_start = .02
r.use_border = True; r.border_min_x, r.border_max_x = .05, .87; r.border_min_y, r.border_max_y = 0, .72
# lumière étalonnée : une surface plate éclairée garde exactement la couleur de la photo
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; w.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1); w.node_tree.nodes["Background"].inputs[1].default_value = .55
s = bpy.data.lights.new("s", "SUN"); s.angle = math.radians(14); so = bpy.data.objects.new("s", s); col.objects.link(so); d = Vector((-.35, -.75, -.72)).normalized(); so.rotation_euler = d.to_track_quat("-Z", "Y").to_euler(); s.energy = .45*math.pi/abs(d.z)
# ------------------------------------------------------------------ matières
def image(n, donnees=False):
    im = bpy.data.images.load(f"{TEX}/{n}"); im.colorspace_settings.name = "Non-Color" if donnees else "sRGB"; return im
def matiere(nom, tex=None, coul=None, metal=0, rug=.5, bruit=None):
    m = bpy.data.materials.new(nom); m.use_nodes = True; n, l = m.node_tree.nodes, m.node_tree.links; n.clear(); out = n.new("ShaderNodeOutputMaterial")
    if metal: b = n.new("ShaderNodeBsdfPrincipled"); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rug; c = b.inputs["Base Color"]
    else: b = n.new("ShaderNodeBsdfDiffuse"); c = b.inputs["Color"]
    if tex: t = n.new("ShaderNodeTexImage"); t.image = image(tex); t.interpolation = "Cubic"; t.extension = "EXTEND"; l.new(t.outputs[0], c)
    elif bruit:
        t = n.new("ShaderNodeTexNoise"); t.inputs["Scale"].default_value = bruit[0]; t.inputs["Detail"].default_value = 6; x = n.new("ShaderNodeValToRGB"); x.color_ramp.elements[0].position = .35; x.color_ramp.elements[1].position = .7
        x.color_ramp.elements[0].color = (*coul, 1); x.color_ramp.elements[1].color = (*bruit[1], 1); g = n.new("ShaderNodeNewGeometry"); l.new(t.outputs[0], x.inputs[0]); l.new(x.outputs[0], c)
    else: c.default_value = (*coul, 1)
    l.new(b.outputs[0], out.inputs[0]); return m
def rendre_progressif(m, source):
    """Le matériau n'apparaît que là où `source` <= valeur du nœud « t »."""
    n, l = m.node_tree.nodes, m.node_tree.links; out = next(x for x in n if x.type == "OUTPUT_MATERIAL"); b = out.inputs[0].links[0].from_node
    v = n.new("ShaderNodeValue"); v.name = "t"; q = n.new("ShaderNodeMath"); q.operation = "LESS_THAN"; tr = n.new("ShaderNodeBsdfTransparent"); mx = n.new("ShaderNodeMixShader")
    if source == "attribut": a = n.new("ShaderNodeAttribute"); a.attribute_name = "T"; l.new(a.outputs["Fac"], q.inputs[0])
    else: g = n.new("ShaderNodeNewGeometry"); x = n.new("ShaderNodeSeparateXYZ"); k = n.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = -1; l.new(g.outputs["Position"], x.inputs[0]); l.new(x.outputs["Y"], k.inputs[0]); l.new(k.outputs[0], q.inputs[0])
    l.new(v.outputs[0], q.inputs[1]); l.new(q.outputs[0], mx.inputs[0]); l.new(tr.outputs[0], mx.inputs[1]); l.new(b.outputs[0], mx.inputs[2]); l.new(mx.outputs[0], out.inputs[0]); return v.outputs[0]
def maillage(nom, v, f, mat, uv=None, lisse=False):
    me = bpy.data.meshes.new(nom); me.from_pydata([tuple(x) for x in v], [], f); ob = bpy.data.objects.new(nom, me); col.objects.link(ob)
    for m in (mat if isinstance(mat, list) else [mat]): me.materials.append(m)
    if uv is not None: u = me.uv_layers.new(); idx = np.empty(len(me.loops), int); me.loops.foreach_get("vertex_index", idx); u.data.foreach_set("uv", np.asarray(uv, np.float32)[idx].ravel())
    if lisse: me.polygons.foreach_set("use_smooth", [True]*len(me.polygons))
    return ob
uvsol = lambda x, y: ((x-X0)/(X1-X0), (y-Y0)/(Y1-Y0))
def colle(nom, haut):
    z = np.load(f"{TEX}/{nom}.npz"); h, T = z["h"], z["T"]; ny, nx = h.shape; x = X0+(np.arange(nx)+.5)*2*MM; y = Y1-(np.arange(ny)+.5)*2*MM; gx, gy = np.meshgrid(x, y)
    co = np.stack([gx, gy, .0008+haut*h], -1).reshape(-1, 3).astype(np.float32); a = np.arange(nx*ny).reshape(ny, nx); q = np.stack([a[1:, :-1], a[1:, 1:], a[:-1, 1:], a[:-1, :-1]], -1).reshape(-1, 4)
    q = q[(T.reshape(-1)[q] < 1.5).all(1)]; me = bpy.data.meshes.new(nom); me.vertices.add(len(co)); me.vertices.foreach_set("co", co.ravel()); me.loops.add(q.size); me.loops.foreach_set("vertex_index", q.ravel().astype(np.int32))
    me.polygons.add(len(q)); me.polygons.foreach_set("loop_start", np.arange(0, q.size, 4, dtype=np.int32)); me.polygons.foreach_set("loop_total", np.full(len(q), 4, np.int32)); me.polygons.foreach_set("use_smooth", np.ones(len(q), bool))
    me.update(); u = me.uv_layers.new(); uv = np.stack(uvsol(gx, gy), -1).reshape(-1, 2).astype(np.float32); u.data.foreach_set("uv", uv[q.ravel()].ravel()); at = me.attributes.new("T", "FLOAT", "POINT"); at.data.foreach_set("value", T.ravel())
    ob = bpy.data.objects.new(nom, me); col.objects.link(ob); m = matiere(nom, tex=nom+".png"); me.materials.append(m); return rendre_progressif(m, "attribut")
def boite(nom, a, b, mat, uv=False):
    v = [(x, y, z) for z in (a[2], b[2]) for y in (a[1], b[1]) for x in (a[0], b[0])]; f = [(4, 5, 7, 6), (0, 2, 3, 1), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    return maillage(nom, v, f, mat, [uvsol(x, y) for x, y, _ in v] if uv else None)
def capteur():
    ob = maillage("ombres", [(X0, Y0-.6, 0), (X1, Y0-.6, 0), (X1, Y1, 0), (X0, Y1, 0)], [(0, 1, 2, 3)], matiere("ombres", coul=(.4, .4, .4))); ob.is_shadow_catcher = True
def outil(peigne):
    """Peigne ou lisseuse : lame inox, dos et poignée. L'arête de travail est l'axe Y local, à z = 0."""
    p = bpy.data.objects.new("outil", None); col.objects.link(p); inox = matiere("inox", coul=(.62, .63, .65), metal=1, rug=.32); manche = matiere("manche", coul=(.75, .20, .03)); gris = matiere("gris", coul=(.10, .10, .11)); LO, LA = .28, .12
    if peigne:                                                                       # dents carrées de 10 mm
        pts = [(-LO/2, LA), (LO/2, LA)]; y = LO/2
        while y > -LO/2+.001: pts += [(y, 0), (y-.0045, 0), (y-.0045, .009), (y-.010, .009)]; y -= .010
        n = len(pts); v = [(0, a, b) for a, b in pts]+[(.0012, a, b) for a, b in pts]; f = [tuple(range(n)), tuple(range(2*n-1, n-1, -1))]+[(k, (k+1) % n, (k+1) % n+n, k+n) for k in range(n)]
    else: v = [(x, y, z) for x in (0, .0012) for y, z in ((-LO/2, 0), (LO/2, 0), (LO/2, LA), (-LO/2, LA))]; f = [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
    obs = [maillage("lame", v, f, inox), boite("dos", (.001, -.10, .050), (.012, .10, .072), gris)]
    for y in (-.05, .05): obs.append(boite("patte", (.010, y-.008, .054), (.045, y+.008, .068), gris))
    bpy.ops.mesh.primitive_cylinder_add(radius=.016, depth=.14, vertices=32, location=(.052, 0, .061), rotation=(math.pi/2, 0, 0)); c = bpy.context.object; c.data.materials.append(manche); c.data.polygons.foreach_set("use_smooth", [True]*len(c.data.polygons)); obs.append(c)
    for q in obs: q.parent = p
    return p
def placer(p, x, y, z, sens, incl, visible=True):
    """sens = +1 : avance vers la droite. La lame penche dans le sens de la marche, poignée au-dessus."""
    p.matrix_world = Matrix.Translation((x, y, z))@Matrix.Rotation(0 if sens > 0 else math.pi, 4, "Z")@Matrix.Rotation(math.radians(-incl), 4, "Y")
    for q in p.children: q.hide_render = not visible
def tas(mat):
    """Le bourrelet de colle poussé devant le peigne."""
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1); b = bpy.context.object; rnd = random.Random(2)
    from mathutils import noise
    for v in b.data.vertices: v.co *= 1+.22*noise.noise(v.co*3.1)+.10*noise.noise(v.co*8)
    b.data.polygons.foreach_set("use_smooth", [True]*len(b.data.polygons)); b.data.materials.append(mat); return b
doux = lambda x: (lambda x: x*x*(3-2*x))(min(max(x, 0), 1)); part = lambda t, a: (t-a[0])/(a[1]-a[0])
def peigner(p, b, q, n, bandes, t, actif):
    """Place le peigne pour une avancée q (0..1) sur n bandes : même loi que la carte d'instants."""
    k = min(int(q*n), n-1); u = q*n-k; sens = 1 if k % 2 == 0 else -1; x = X0+(X1-X0)*(u if sens > 0 else 1-u); x = min(max(x, X0+.03), X1-.03); a, c = bandes[k]; y = max((a+c)/2, Y0+.05)
    fond = YC-.16+(Y1-YC)*doux((x-XC-.03)/.18); y = min(y, fond)          # contourne le coffrage des WC
    placer(p, x, y, .004, sens, 35, actif); b.hide_render = not actif; b.location = (x+sens*.022, y, .010); b.scale = (.020*(1-.45*u), .125, .016*(1-.45*u))
# ------------------------------------------------------------------ scènes
capteur()
if SEQ == "A":
    t_colle = colle("colle_blanche", .0042); L = .29; NB = math.ceil((Y1-Y0)/L); BA = [(Y1-(k+1)*L, Y1-k*L) for k in range(NB)]
    pg, lis = outil(True), outil(False); bl = tas(matiere("tas", coul=(.72, .71, .68)))
    XS = -.415; toison = dict(coul=(.62, .20, .075), bruit=(38, (.72, .30, .14))); les = []
    for nom, xa, xb, yf in (("le1", XS, X1-.004, Y1-.004), ("le2", X0+.004, XS+.006, YC-.004)):
        zz = .0072 if nom == "le2" else .0066; v, f = [], []; 
        for (a, b, c, d_) in (((XC+.002, xb, YC, yf), (xa, xb, Y0, YC-.004)) if nom == "le1" else ((xa, xb, Y0, yf),)):
            k = len(v); v += [(a, c, zz), (b, c, zz), (b, d_, zz), (a, d_, zz)]; f.append((k, k+1, k+2, k+3))
        m = matiere(nom, tex="natte.png"); maillage(nom, v, f, m, [uvsol(x, y) for x, y, _ in v]); tv = rendre_progressif(m, "y")
        # rouleau : spirale fermée, toison orange à l'extérieur
        n = 260; tours = 5; pr = []
        for j in range(n+1): a = 2*math.pi*tours*j/n; rr = .30+.70*j/n; pr.append((rr*math.cos(a), rr*math.sin(a)))
        vv = [(x, y, z) for x in (xa, xb) for y, z in pr]; ff = [(j, j+1, j+n+2, j+n+1) for j in range(n)]; ro = maillage("rl_"+nom, vv, ff, matiere("t_"+nom, **toison), lisse=True); so_ = ro.modifiers.new("e", "SOLIDIFY"); so_.thickness = .03
        les.append((tv, ro, zz, YC-.03))
    def etat(t):
        q = min(max(part(t, dr.COLLE), 0), 1); t_colle.default_value = q if q < 1 else 1.4; peigner(pg, bl, q, NB, BA, t, dr.COLLE[0]-.25 < t < dr.COLLE[1]+.05)
        for (tv, ro, zz, dep), fen in zip(les, (dr.LE1, dr.LE2)):
            p = part(t, fen); ro.hide_render = not (0 <= p < 1)
            if p < 0: tv.default_value = -99; continue
            if p >= 1: tv.default_value = 99; continue
            chute = min(p/.09, 1); e = max((p-.09)/.91, 0); e = .55*e+.45*doux(e); y = dep-(dep-Y0+.42)*e; ray = math.sqrt(.066**2*(1-e)+.024**2*e)
            tv.default_value = -y if e > 0 else -99; ro.scale = (1, ray, ray); ro.location = (0, y, zz+ray+.30*(1-chute)**2); ro.rotation_euler = (-(dep-y)/ray*-1, 0, 0)
        p = part(t, dr.MAROUFLE); n = 5; q = min(max(p, 0), .9999)*n; k = int(q); u = doux(q-k); se = 1 if k % 2 == 0 else -1; larg = (Y1-Y0)/n
        placer(lis, X0+.05+(X1-X0-.10)*(u if se > 0 else 1-u), min(1.62, Y1-larg*(k+.5)), .0080, se, 48, 0 < p < 1)
    FIN = dr.FIN_A
else:
    t_colle = colle("colle_grise", .0048) if SEQ == "B" else None; BA = [(1.8-.3*k, (2.2 if k == 0 else 2.1-.3*k)) for k in range(8)]; pg = outil(True); bl = tas(matiere("tas", coul=(.27, .265, .255)))
    top, cote, cx = matiere("carreau", tex="carreaux.png"), matiere("tranche", coul=(.20, .175, .15)), []
    for k in range(8):
        a, b = 1.8-.3*k, min(2.1-.3*k, YB-.003); axe = 0. if (6-k) % 2 == 0 else .3; xs = sorted({X0+.003, X1-.003}|{axe+.6*j for j in range(-3, 4) if X0+.02 < axe+.6*j < X1-.02}); n = 0
        for xa, xb in zip(xs, xs[1:]):
            if k == 0: xa = max(xa, XC+.003)
            if xb-xa < .03: continue
            g = .0011; ob = boite(f"c{k}_{n}", (xa+g, a+g, .0012), (xb-g, b-g, .0082), [top, cote], True); [setattr(ob.data.polygons[j], "material_index", 1) for j in range(1, 6)]
            c = Vector(((xa+xb)/2, (a+b)/2, 0)); ob.data.transform(Matrix.Translation(-c)); cx.append((ob, c, dr.rang(k)+dr.DECALE*n)); n += 1
    def etat(t):
        q = 0; actif = False; k = 0
        for j in range(8):
            a, b = dr.bande_colle(j)
            if t >= a: k = j; p = min((t-a)/(b-a), 1); q = (j+p)/8; actif = t < b+.08
        t_colle.default_value = q if q < 1 else 1.4; peigner(pg, bl, min(q, (k+.9999)/8), 8, BA, t, actif)
        for ob, c, t0 in cx:
            p = (t-t0)/dr.POSE; ob.hide_render = p < 0; e = 1-(1-min(max(p, 0), 1))**2.6
            ob.location = c+Vector((0, -.22*(1-e), .42*(1-e))); ob.rotation_euler = (.42*(1-e), .05*(1-e), 0)
    FIN = dr.FIN_B
if SEQ == "C":                       # carreaux tous posés ; tout le joint tient dans une image du sol redessinée à chaque instant
    r.use_persistent_data = False                                               # sinon l'image du joint reste figée
    for q in [bl, *pg.children]: q.hide_render = True
    sol = [[(XC+.002, X1-.002, YC, Y1-.002), (X0+.002, X1-.002, Y0, YC)]]
    def plaque(nom, z, mat):
        v, f = [], []
        for a, b, c, d_ in sol[0]: k = len(v); v += [(a, c, z), (b, c, z), (b, d_, z), (a, d_, z)]; f.append((k, k+1, k+2, k+3))
        return maillage(nom, v, f, mat, [uvsol(x, y) for x, y, _ in v])
    plaque("fond_colle", .0011, matiere("fond_colle", tex="colle_grise.png"))
    for ob, c, _ in cx: ob.location = c
    from scipy.ndimage import gaussian_filter, zoom as agrandir
    from PIL import Image
    ny, nx = round((Y1-Y0)/MM), round((X1-X0)/MM); gx, gy = np.meshgrid(X0+(np.arange(nx)+.5)*MM, Y1-(np.arange(ny)+.5)*MM); rn = np.random.default_rng(4)
    def bruit(sy, sx): b = gaussian_filter(rn.standard_normal((ny//4+2, nx//4+2)), (sy/4, sx/4)); b = agrandir(b/b.std(), 4, order=1)[:ny, :nx]; return b.astype(np.float32)
    NJ, LJ = 8, (Y1-Y0)/8
    def carte(b):                    # instant (0..1) où l'outil passe sur chaque point : allers-retours du fond vers la porte
        k = np.clip(np.floor((Y1-gy+b)/LJ), 0, NJ-1); u = np.clip((gx-X0+b*.5)/(X1-X0), 0, 1); return ((k+np.where(k % 2 == 0, u, 1-u))/NJ).astype(np.float32)
    T1, T2 = carte(.007*bruit(12, 12)), carte(.006*bruit(9, 9))
    kb = np.clip(np.floor((Y1-gy)/LJ), 0, NJ-1); ra = np.hypot(gx-np.where(kb % 2 == 0, -1.1, 1.1), gy-(Y1-LJ*(kb+.1))); f1 = gaussian_filter(rn.standard_normal(4000), 5); f1 /= f1.std()
    traine = np.clip(.66+.05*f1[np.clip((ra*1000+kb*131).astype(int), 0, 3999)]+.09*bruit(45, 45)+.03*bruit(4, 4), .40, .90)      # traces en arc, carreaux devinés dessous
    ligne = np.zeros((ny, nx), np.float32)                                      # les joints : tout ce qui n'est pas carreau
    dedans = np.zeros((ny, nx), bool)
    for ob, c, _ in cx: vs = np.array([(ob.matrix_basis @ v.co)[:2] for v in ob.data.vertices])+0; x0, y0 = vs.min(0); x1, y1 = vs.max(0); dedans |= (gx > x0-.0002) & (gx < x1+.0002) & (gy > y0-.0002) & (gy < y1+.0002)
    ligne = np.clip(gaussian_filter((~dedans).astype(np.float32), .6)*1.5, 0, 1)
    ph = np.asarray(Image.open(f"{TEX}/carreaux.png").convert("RGB").resize((nx, ny))).astype(np.float32)/255; lum = ph.mean(-1); zone = (gaussian_filter((~dedans).astype(np.float32), 2) > .1) & (gy < 1.7) & (abs(gx) < .7); teinte = np.median(ph[zone & (lum < np.percentile(lum[zone], 25))], 0)
    print("teinte du joint", (teinte*255).round(), flush=True); FRAIS = np.array([84, 78, 72])/255; grain = (1+.05*bruit(2, 2))[..., None]
    IMJ = bpy.data.images.new("joint", nx, ny, alpha=True, float_buffer=False); IMJ.alpha_mode = "CHANNEL_PACKED"
    m = matiere("joint", coul=(1, 1, 1)); n_, l_ = m.node_tree.nodes, m.node_tree.links; tx = n_.new("ShaderNodeTexImage"); tx.image = IMJ; tx.interpolation = "Linear"; tx.extension = "EXTEND"; tr = n_.new("ShaderNodeBsdfTransparent"); mx = n_.new("ShaderNodeMixShader"); df = next(x for x in n_ if x.type == "BSDF_DIFFUSE"); ou = next(x for x in n_ if x.type == "OUTPUT_MATERIAL")
    l_.new(tx.outputs[0], df.inputs[0]); l_.new(tx.outputs[1], mx.inputs[0]); l_.new(tr.outputs[0], mx.inputs[1]); l_.new(df.outputs[0], mx.inputs[2]); l_.new(mx.outputs[0], ou.inputs[0]); plaque("joint", .0085, m)
    # taloche en caoutchouc et éponge
    noir, orange, jaune = matiere("caoutchouc", coul=(.035, .035, .04)), matiere("manche2", coul=(.75, .20, .03)), matiere("eponge", coul=(.80, .50, .06), bruit=(90, (.90, .66, .16)))
    tal = bpy.data.objects.new("taloche", None); col.objects.link(tal); obs = [boite("semelle", (0, -.14, 0), (.012, .14, .11), noir), boite("plaque", (.012, -.135, .004), (.018, .135, .106), matiere("alu", coul=(.6, .6, .62)))]
    for y in (-.05, .05): obs.append(boite("patte2", (.018, y-.008, .048), (.052, y+.008, .062), noir))
    bpy.ops.mesh.primitive_cylinder_add(radius=.016, depth=.15, vertices=32, location=(.060, 0, .055), rotation=(math.pi/2, 0, 0)); c = bpy.context.object; c.data.materials.append(orange); c.data.polygons.foreach_set("use_smooth", [True]*len(c.data.polygons)); obs.append(c)
    for q in obs: q.parent = tal
    epo = bpy.data.objects.new("eponge", None); col.objects.link(epo); q = boite("mousse", (-.075, -.12, 0), (.075, .12, .058), jaune); bv = q.modifiers.new("b", "BEVEL"); bv.width = .014; bv.segments = 5; q.parent = epo
    pate = tas(matiere("pate", coul=tuple(float(x)**2.2 for x in FRAIS)))
    def ou_est(q): k = min(int(q*NJ), NJ-1); u = q*NJ-k; s_ = 1 if k % 2 == 0 else -1; x = X0+(X1-X0)*(u if s_ > 0 else 1-u); return k, u, s_, x
    def bord(x, y, d=.15): return min(max(y, Y0+.05), YC-d+(Y1-YC)*doux((x-XC-.03)/.18))
    def etat(t):
        a, b = part(t, dr.JOINT), part(t, dr.EPONGE); q1, q2 = min(max(a, 0), 1), min(max(b, 0), 1)
        mis = np.ones_like(T1) if a >= 1 else (T1 <= q1)*float(a > 0); reste = np.ones_like(T1) if b <= 0 else np.where(T2 > q2, 1, .16*np.clip(1-((b-T2)*(dr.EPONGE[1]-dr.EPONGE[0]))/.7, 0, 1))
        film = mis*reste*traine; al = np.maximum(film, mis*ligne); part_l = np.where(film > 0, np.clip(film, 0, 1), 0)[..., None]*(reste[..., None] > .5)
        rgb = np.clip((FRAIS*part_l+teinte*(1-part_l))*grain, 0, 1); px = np.concatenate([rgb, al[..., None]], -1).astype(np.float32)[::-1]; IMJ.pixels.foreach_set(px.ravel()); IMJ.update()
        vis = 0 < a < 1; k, u, s_, x = ou_est(q1); y = bord(x, Y1-LJ*(k+.5)); x = min(max(x, X0+.04), X1-.04); placer(tal, x, y, .0088, s_, 42, vis); pate.hide_render = not vis; pate.location = (x+s_*.020, y, .013); pate.scale = (.018, .125, .013)
        vis = 0 < b < 1; k, u, s_, x = ou_est(q2); y = bord(x, Y1-LJ*(k+.5)); epo.matrix_world = Matrix.Translation((min(max(x, X0+.09), X1-.09), y, .0088))@Matrix.Rotation(.12*math.sin(t*9), 4, "Z"); epo.children[0].hide_render = not vis
    FIN = dr.FIN_C
# ------------------------------------------------------------------ calcul
pas = dr.IPS//int(os.environ.get("IPSRENDU", dr.IPS)); N = [int(x) for x in RESTE[0].split(",")] if RESTE else range(0, int(FIN*dr.IPS)+1, pas)
for n in sorted({dr.image_utile(SEQ, n) for n in N}):
    f = f"{DOS}/{SEQ}_{n:04d}.png"; verrou = f[:-4]+".encours"
    if os.environ.get("REPRISE"):
        if os.path.exists(f): continue
        try: os.close(os.open(verrou, os.O_CREAT | os.O_EXCL))
        except FileExistsError: continue
    etat(n/dr.IPS); r.filepath = f; bpy.ops.render.render(write_still=True); print("fait", SEQ, n, flush=True)
