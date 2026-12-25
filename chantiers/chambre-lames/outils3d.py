"""Outils en 3D (fond transparent + ombre), au cadre de la vidéo. <python avec bpy> outils3d.py -- <dossier> [n° de processus] [nb de processus]"""
import bpy, math, sys, os
import numpy as np
from mathutils import Matrix, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from commun import *; import deroule as dr
A = sys.argv[sys.argv.index("--")+1:]; DOS = A[0]; I, N = (int(A[1]), int(A[2])) if len(A) > 2 else (0, 1); CHOIX = A[3].split(",") if len(A) > 3 else None; os.makedirs(DOS, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True); sc = bpy.context.scene; col = sc.collection; r = sc.render; r.engine = "CYCLES"; cy = sc.cycles; cy.samples = 24; cy.use_denoising = True; cy.max_bounces = 3; r.film_transparent = True; r.use_persistent_data = True
r.image_settings.color_mode = "RGBA"; r.image_settings.compression = 40; r.resolution_x, r.resolution_y, r.resolution_percentage = L, H, 100; sc.view_settings.view_transform = "Standard"; r.threads_mode = "FIXED"; r.threads = max(1, os.cpu_count()//N)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); col.objects.link(cam); sc.camera = cam; cam.data.sensor_fit = "VERTICAL"; cam.data.sensor_height = 24; cam.data.clip_start = .02
def viser(i):
    R, o = camera(i); M = np.eye(4); M[:3, :3] = R.T@np.diag([1, -1, -1]); M[:3, 3] = o; cam.matrix_world = Matrix(M.tolist()); K = interne(i); cam.data.lens = K[0, 0]/H*24; cam.data.shift_x = (L/2-K[0, 2])/H; cam.data.shift_y = (K[1, 2]-H/2)/H
w = bpy.data.worlds.new("w"); sc.world = w; w.use_nodes = True; b = w.node_tree.nodes["Background"]; b.inputs[0].default_value = (1, .97, .92, 1); b.inputs[1].default_value = .5
s = bpy.data.lights.new("s", "SUN"); s.angle = math.radians(25); s.energy = 1.5; so = bpy.data.objects.new("s", s); col.objects.link(so); so.rotation_euler = Vector((-.55, .25, -.8)).to_track_quat("-Z", "Y").to_euler()       # la fenêtre est à droite
def matiere(nom, coul, metal=0, rug=.5):
    m = bpy.data.materials.new(nom); m.use_nodes = True; p = m.node_tree.nodes["Principled BSDF"]; p.inputs["Base Color"].default_value = (*coul, 1); p.inputs["Metallic"].default_value = metal; p.inputs["Roughness"].default_value = rug; return m
def maillage(nom, v, f, mat): me = bpy.data.meshes.new(nom); me.from_pydata(v, [], f); me.materials.append(mat); o = bpy.data.objects.new(nom, me); col.objects.link(o); return o
def boite(a, b, mat, bis=0):
    v = [(x, y, z) for z in (a[2], b[2]) for y in (a[1], b[1]) for x in (a[0], b[0])]; o = maillage("b", v, [(4, 5, 7, 6), (0, 2, 3, 1), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)], mat)
    if bis: q = o.modifiers.new("b", "BEVEL"); q.width = bis; q.segments = 4
    return o
INOX, ORANGE, NOIR, JAUNE = matiere("inox", (.62, .63, .65), 1, .32), matiere("manche", (.80, .20, .03)), matiere("noir", (.04, .04, .045)), matiere("eponge", (.85, .55, .07), 0, .9)
def poignee(x, z, l): bpy.ops.mesh.primitive_cylinder_add(radius=.016, depth=l, vertices=32, location=(x, 0, z), rotation=(math.pi/2, 0, 0)); c = bpy.context.object; c.data.materials.append(ORANGE); c.data.polygons.foreach_set("use_smooth", [True]*len(c.data.polygons)); return c
def monter(obs, incl):
    p = bpy.data.objects.new("o", None); col.objects.link(p)
    for o in obs: o.parent = p; o.hide_render = True
    return p, incl
def lame(lo, la, dents):
    pts = [(-lo/2, la), (lo/2, la)]; y = lo/2
    while dents and y > -lo/2+.001: pts += [(y, 0), (y-.0045, 0), (y-.0045, .009), (y-.010, .009)]; y -= .010
    if not dents: pts += [(lo/2, 0), (-lo/2, 0)]
    n = len(pts); return maillage("lame", [(0, a, b) for a, b in pts]+[(.0012, a, b) for a, b in pts], [tuple(range(n)), tuple(range(2*n-1, n-1, -1))]+[(k, (k+1) % n, (k+1) % n+n, k+n) for k in range(n)], INOX)
pattes = lambda x0, x1, z, e=.05: [boite((x0, y-.008, z-.007), (x1, y+.008, z+.007), NOIR) for y in (-e, e)]
OUT = {"peigne": monter([lame(.24, .12, True), boite((.001, -.09, .05), (.012, .09, .072), NOIR), *pattes(.01, .052, .061), poignee(.052, .061, .14)], 35),
       "lisseuse": monter([lame(.42, .13, False), boite((.001, -.17, .052), (.012, .17, .078), NOIR), *pattes(.01, .055, .065, .06), poignee(.055, .065, .16)], 52),
       "taloche": monter([boite((0, -.15, 0), (.012, .15, .11), NOIR), boite((.012, -.145, .004), (.018, .145, .106), matiere("alu", (.6, .6, .62), .6, .4)), *pattes(.018, .06, .055), poignee(.06, .055, .15)], 42),
       "eponge": monter([boite((-.075, -.12, 0), (.075, .12, .058), JAUNE, .014)], 0)}
ombre = maillage("sol", [(XG, -4, 0), (XD, -4, 0), (XD, 0, 0), (XG, 0, 0)], [(0, 1, 2, 3)], matiere("sol", (.4, .4, .4), 0, 1)); ombre.is_shadow_catcher = True
todo = [(q, n) for q, fin in (("A", dr.FIN_A), ("B", dr.FIN_B)) for n in range(int(fin*dr.IPS)+1) if dr.outil(q, n/dr.IPS)]
if CHOIX: todo = [x for x in todo if f"{x[0]}{x[1]}" in CHOIX]
for q, n in todo[I::N]:
    f = f"{DOS}/{q}_{n:04d}.png"
    if os.path.exists(f): continue
    nom, x, y, z, ang = dr.outil(q, n/dr.IPS); i = "AB".index(q); viser(i)
    for k, (p, _) in OUT.items():
        for o in p.children: o.hide_render = k != nom
    p, incl = OUT[nom]; p.matrix_world = Matrix.Translation((x, y, z))@Matrix.Rotation(math.radians(ang), 4, "Z")@Matrix.Rotation(math.radians(-incl), 4, "Y"); ombre.location.z = z-.002
    e = projeter(i, [[x+a, y+b, c] for a in (-.32, .32) for b in (-.32, .32) for c in (0, .2)]); r.use_border = True; a, b = e.min(0), e.max(0)
    r.border_min_x, r.border_max_x = np.clip([a[0]/L, b[0]/L], 0, 1); r.border_min_y, r.border_max_y = np.clip([1-b[1]/H, 1-a[1]/H], 0, 1)
    if r.border_max_x-r.border_min_x < .005 or r.border_max_y-r.border_min_y < .005: r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = 0, .01, 0, .01
    r.filepath = f+".tmp.png"; bpy.ops.render.render(write_still=True); os.replace(f+".tmp.png", f); print("fait", q, n, flush=True)
