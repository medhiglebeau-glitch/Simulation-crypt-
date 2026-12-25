"""Images des deux animations : tout ce qui est plat est posé en perspective sur la photo, les outils 3D par-dessus.
    python animation.py <dossier outils> <sortie.png> A60 B120 ...   (planche de contrôle)"""
import sys
from commun import *; import deroule as dr
D = f"{ICI}/textures"; lire = lambda n: cv2.imread(f"{D}/{n}.png"); rng = np.random.default_rng(5); flou = lambda a, s: cv2.GaussianBlur(a, (0, 0), s)
doux = lambda x: (lambda u: u*u*(3-2*u))(min(max(x, 0.), 1.))
def bruit(sy, sx, f=8): b = cv2.GaussianBlur(rng.standard_normal((NY//f+2, NX//f+2)).astype(np.float32), (0, 0), max(sx/f, .5), sigmaY=max(sy/f, .5)); return cv2.resize(b/b.std(), (NX, NY), interpolation=cv2.INTER_CUBIC)
def carte(n, prof, b):               # instant (0..1) du passage : allers-retours du fond vers la porte
    h = prof/n; k = np.clip(np.floor((-GY+b)/h), 0, n-1); u = np.clip((GX-XG+b*.6)/(XD-XG), 0, 1); return ((k+np.where(k % 2 == 0, u, 1-u))/n).astype(np.float32)
def voir(t, M, plus=False):          # carte de valeurs -> image, sans mélange entre voisins
    return cv2.warpPerspective(t, M, (L, H), flags=cv2.INTER_NEAREST, borderMode=cv2.BORDER_CONSTANT, borderValue=9 if t.dtype != np.int16 else -1)
def fondre(a, b, m): m = m[..., None]; return a*(1-m)+b*m
F32 = lambda a: a.astype(np.float32)
class Scene: pass
def preparer():
    s = Scene(); s.photo = [F32(cadre(photo(i), i)) for i in range(3)]; un = np.ones((NY, NX), np.float32)
    # ---- A
    M = sol(0); s.solA = cv2.erode(poser(un, M), np.ones((3, 3))); s.solA = flou(s.solA, 1); s.depart = fondre(s.photo[0], F32(poser(lire("depart"), M)), s.solA); rag = lire("ragreage"); s.rag = F32(poser(rag, M))
    s.TA = voir(carte(dr.NA, -dr.YA, .035*bruit(70, 90)+.010*bruit(16, 16)), M); s.reflet = flou(poser(np.clip(.5+.35*bruit(60, 220)+.2*bruit(14, 90), 0, 1.4), M), 2)
    # ---- B
    M = sol(1); MH = sol(1, .010); s.TC = np.full((NY, NX), 99, np.float32); y = np.clip(-GY/-dr.YF, 0, 1.2)+.012*bruit(30, 6)
    for c in range(-6, 6):
        a, d, se = dr.passe_colle(c); m = (GX >= (c*LARG if c > -6 else -9)) & (GX < ((c+1)*LARG if c < 5 else 9)); s.TC[m] = (a+d*(y if se == 0 else 1-y))[m]
    s.TC = voir(s.TC, M); s.TC[s.TC == 9] = 99; s.colle = F32(poser(lire("colle"), M))
    z = np.load(f"{D}/lames.npz"); s.p = [tuple(p) for p in z["p"]]; s.tx = [z[f"t{i}"] for i in range(len(s.p))]; tri = sorted((i for i in range(len(s.p)) if s.p[i][3] > -2.95), key=lambda i: (-s.p[i][0], -s.p[i][3])); s.t0 = {}
    for zn in range(4):
        for j, i in enumerate([i for i in tri if divmod(5-int(s.p[i][0]), 3)[0] == zn]): s.t0[i] = dr.POSE_Z[zn]+j*dr.DECALE
    mos = np.zeros((NY, NX, 3), np.uint8); ident = np.full((NY, NX), -1, np.int16); s.boite = []
    for i, p in enumerate(s.p):
        x0, y0 = round((p[1]-XG)/MM), round(-p[3]/MM); q = s.tx[i][:NY-y0, :NX-x0]; mos[y0:y0+q.shape[0], x0:x0+q.shape[1]] = q
        if i in s.t0: ident[y0+1:y0+q.shape[0]-1, x0+1:x0+q.shape[1]-1] = i
    joint = F32(ident < 0); joint[-GY > 2.95] = 0; ligne = np.clip(flou(joint, 1.0)*1.35, 0, 1); s.teinte = z["teinte"]*.66; vide = np.array([112, 116, 118], np.float32)
    lum = cv2.resize(F32(cv2.resize(mos, (NX//20, NY//20), interpolation=cv2.INTER_AREA)).mean(2), (NX, NY)); lum = (lum/lum[:2900].mean())[..., None]
    GAIN = np.array([.90, .93, .95], np.float32); s.gain = GAIN; g = lambda c: np.clip(fondre(F32(mos)*GAIN, c*(.4+.6*lum), ligne), 0, 255)
    s.sans = poser(g(vide), MH); s.avec = poser(g(s.teinte), MH); plein = np.full((NY, NX), -1, np.int16)
    for i in s.t0: p = s.p[i]; plein[round(-p[3]/MM):round(-p[4]/MM), round((p[1]-XG)/MM):round((p[2]-XG)/MM)] = i
    s.id, s.idbas = voir(plein, MH), voir(plein, M); s.sol = flou(cv2.erode(poser(un, MH), np.ones((3, 3))), .8)
    # plinthes : pièces coupées aux mêmes endroits que sur la photo
    s.pl = []; Z0, Z1, E = .010, .078, .011; n = 0
    for nom, o, u, coupes in (("droite", (XD-E, 0), (0, -1), (0, .53, 1.02, 1.9, 2.8)), ("fond", (XG, -E), (1, 0), (2.71, 2.03, 1.13, .22, 0)), ("gauche", (XG+E, 0), (0, -1), (0, .67, 1.58, 2.5, 3.0))):
        im = lire("plinthe_"+nom)
        for a, b in zip(coupes, coupes[1:]): a, b = sorted((a, min(b, im.shape[1]/1000) if b > a else b)); q = im[:, round(a*1000):round(b*1000)].copy(); q[:, :2] = q[:, :2]//2; s.pl.append((q, (o[0]+u[0]*a, o[1]+u[1]*a), u, dr.PLINTHE+n*dr.DPL)); n += 1
    s.plfixe = {}
    # joints
    NJ = dr.NJ; pj = -dr.YF; s.T1, s.T2 = voir(carte(NJ, pj, .009*bruit(14, 14)), MH), voir(carte(NJ, pj, .008*bruit(10, 10)), MH); k = np.floor(-GY/(pj/NJ)); ra = np.hypot(GX-np.where(k % 2 == 0, -1.3, 1.3), GY+(k+.1)*pj/NJ); f1 = flou(rng.standard_normal((1, 6000)).astype(np.float32), 6)[0]; f1 /= f1.std()
    s.film = poser(np.clip(.70+.05*f1[np.clip((ra*1000+k*131).astype(int), 0, 5999)]+.08*bruit(45, 45)+.03*bruit(5, 5), .45, .92).astype(np.float32), MH)*s.sol; s.frais = np.array([74, 82, 90], np.float32); return s
S = None
def outils(im, dos, seq, n):
    f = f"{dos}/{seq}_{n:04d}.png"
    if dr.outil(seq, n/dr.IPS) is None: return im
    o = cv2.imread(f, cv2.IMREAD_UNCHANGED)
    if o is None:
        if os.environ.get("SANS_OUTIL"): return im
        raise SystemExit("outil manquant : "+f)
    y, x = np.nonzero(o[..., 3]); 
    if len(y) == 0: return im
    a, b, c, d = y.min(), y.max()+1, x.min(), x.max()+1; q = F32(o[a:b, c:d]); al = q[..., 3:]/255; im[a:b, c:d] = im[a:b, c:d]*(1-al)+q[..., :3]*al; return im
def quad(im, tex, P3, cam, alpha=1.):
    """Pose une texture sur un rectangle 3D (haut-gauche, haut-droite, bas-droite, bas-gauche)."""
    q = projeter(cam, P3).astype(np.float32); a, b = np.floor(q.min(0)).astype(int)-2, np.ceil(q.max(0)).astype(int)+3; a = np.maximum(a, 0); b = np.minimum(b, (L, H))
    if (b <= a).any(): return
    h, w = tex.shape[:2]; n = 2; M = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), (q-a.astype(np.float32))*n); t = np.dstack([tex.astype(np.float32), np.full((h, w), 255, np.float32)]); W_, H_ = (b-a)
    r = cv2.resize(cv2.warpPerspective(t, M, (int(W_)*n, int(H_)*n), flags=cv2.INTER_LINEAR), (int(W_), int(H_)), interpolation=cv2.INTER_AREA); al = r[..., 3:]/255; z = im[a[1]:b[1], a[0]:b[0]]; z[:] = z*(1-al*alpha)+r[..., :3]*alpha
def image_a(t, dos):
    s = S; im = fondre(s.photo[0], s.depart, np.full((H, L), doux(t/.55), np.float32)); a, b = dr.RAGREAGE; q = (t-a)/(b-a)
    if q > 0:
        m = np.clip((q-s.TA)*dr.NA*9+.5, 0, 1); m = flou(m, 1.3)*s.solA; age = np.clip((q-s.TA)*(b-a)/2.2, 0, 1) if q < 1 else np.clip((t-a-s.TA*(b-a))/2.2, 0, 1); frais = (1-age)*(s.TA < 5)
        c = s.rag*(1-.20*frais[..., None])+(np.array([255, 246, 236], np.float32)*(s.reflet*.13*frais)[..., None]); im = fondre(im, c, m)
        e = m-np.roll(flou(m, 2.2), -4, 0); im += (np.clip(e, -1, 1)*(m > .02)*s.solA)[..., None]*(-46); om = np.clip(np.roll(flou(m, 5), 5, 0)-m, 0, 1)*s.solA; im *= 1-.38*om[..., None]
    return np.clip(outils(im, dos, "A", int(round(t*dr.IPS))), 0, 255).astype(np.uint8)
def plinthe(im, j, e):
    tex, (x, y), u, _ = S.pl[j]; l = tex.shape[1]/1000; z = .28*(1-e); nx, ny = (0, 1) if u[0] else ((1, 0) if x > 0 else (-1, 0)); al = min(1., e*3); a, b = (x, y), (x+u[0]*l, y+u[1]*l); g = tex.astype(np.float32)*S.gain
    dessus = np.full((4, 40, 3), g[:6].mean((0, 1))*1.18, np.float32); quad(im, dessus, [(a[0]+nx*.011, a[1]+ny*.011, .078+z), (b[0]+nx*.011, b[1]+ny*.011, .078+z), (*b, .078+z), (*a, .078+z)], 1, al)
    quad(im, g, [(*a, .078+z), (*b, .078+z), (*b, .0102+z), (*a, .0102+z)], 1, al)
def image_b(t, dos):
    s = S; im = s.photo[1].copy(); fini = t >= dr.PLINTHE-.05
    if not fini:
        m = flou(np.clip((t-s.TC)*22+.5, 0, 1)*(s.TC < 90), .9); im *= 1-.30*(np.clip(np.roll(flou(m, 3), 3, 0)-m, 0, 1))[..., None]; im = fondre(im, s.colle, m)
    pose = np.array([1. if t >= s.t0.get(i, 1e9)+dr.POSE else 0. for i in range(len(s.p))]+[0.], np.float32); haut, bas = pose[s.id], pose[s.idbas]
    if fini: m = s.sol*haut
    else:
        cote = np.clip(cv2.max(bas, haut)-haut, 0, 1); om = np.clip(flou(bas, 5)-bas, 0, 1); im *= 1-.55*om[..., None]; im = fondre(im, np.array([62, 72, 82], np.float32), flou(cote, .6)); m = flou(haut, .6)*np.clip(s.sol, 0, 1)
    j1, j2 = (t-dr.JOINT[0])/(dr.JOINT[1]-dr.JOINT[0]), (t-dr.EPONGE[0])/(dr.EPONGE[1]-dr.EPONGE[0]); sol_ = s.sans
    if j1 > 0:
        m1 = flou(np.clip((j1-s.T1)*220+.5, 0, 1), .8) if j1 < 1.05 else np.ones((H, L), np.float32); sol_ = fondre(F32(s.sans), F32(s.avec), m1)
        r = 1. if j2 <= 0 else 1-flou(np.clip((j2-s.T2)*220+.5, 0, 1), .8)*(1-.15*np.clip(1-(j2-s.T2)*3.5/.8, 0, 1)); f = s.film*m1*r; sol_ = fondre(sol_, s.frais, f)
    im = fondre(im, F32(sol_), m)
    if not fini:
        for i, t0 in sorted(s.t0.items(), key=lambda x: -x[1]):
            u = (t-t0)/dr.POSE
            if 0 <= u < 1:
                p = s.p[i]; e = 1-(1-u)**2.6; cx, cy = (p[1]+p[2])/2, (p[3]+p[4])/2; w, h = (p[2]-p[1])/2-.0015, (p[3]-p[4])/2-.0015; an = .30*(1-e); z = .010+.40*(1-e); dy = -.20*(1-e); R = cv2.Rodrigues(np.array([an, .04*(1-e), 0]))[0]
                co = [(R@np.array(v)+(cx, cy+dy, z+h*math.sin(an))) for v in ((-w, h, 0), (w, h, 0), (w, -h, 0), (-w, -h, 0))]; o = np.zeros((H, L), np.float32); cv2.fillConvexPoly(o, np.int32(projeter(1, [(c[0]-.10*(1-e), c[1]-.05*(1-e), 0) for c in co])), 1); im *= 1-(.42*flou(o, 3+22*(1-e)))[..., None]
                quad(im, np.full((8, 8, 3), (58, 68, 78), np.float32), [co[3], co[2], co[2]-(0, 0, .009), co[3]-(0, 0, .009)], 1); quad(im, s.tx[i]*s.gain, co, 1)
    if t >= dr.PLINTHE:
        n = sum(t >= x[3]+.45 for x in s.pl)
        if n not in s.plfixe:                                        # plinthes déjà en place : calque gardé en mémoire
            c = np.zeros((H, L, 3), np.float32); d = np.full((H, L, 3), 255, np.float32); [plinthe(q, j, 1.) for j in range(n) for q in (c, d)]; s.plfixe.clear(); s.plfixe[n] = (c, 1-np.clip((d-c)/255, 0, 1).mean(2, keepdims=True))
        c, a = s.plfixe[n]; im = im*(1-a)+c
        for j, x in enumerate(s.pl):
            u = (t-x[3])/.45
            if 0 <= u < 1: plinthe(im, j, 1-(1-u)**2.6)
    return np.clip(outils(im, dos, "B", int(round(t*dr.IPS))), 0, 255).astype(np.uint8)
import math
if __name__ == "__main__":
    import time; a = time.time(); S = preparer(); print("préparation", round(time.time()-a, 1)); v = []
    for x in sys.argv[3:]: a = time.time(); v.append((image_a if x[0] == "A" else image_b)(int(x[1:])/30, sys.argv[1])); print(x, round(time.time()-a, 2))
    k = 5; v += [0*v[0]]*(-len(v) % k); v = [cv2.resize(i, None, fx=.42, fy=.42, interpolation=cv2.INTER_AREA) for i in v]; cv2.imwrite(sys.argv[2], np.vstack([np.hstack(v[i:i+k]) for i in range(0, len(v), k)]))
