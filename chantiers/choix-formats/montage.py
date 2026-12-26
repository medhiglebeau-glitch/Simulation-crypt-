"""Monte « Petit ou grand carreau » (1080x1920, 30 i/s, 55 s, sans audio).
    python montage.py <dossier images 3D> <sortie.mp4>
    TEST=1,5.5,12 python montage.py <dossier> <planche.png>     # seulement ces instants
"""
import functools, json, math, os, subprocess, sys
from multiprocessing import Pool
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
ICI = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [ICI, os.path.join(ICI, "..", "..", "explications")]
import minutage as M, personnage
cv2.setNumThreads(1); DOS, SORTIE = sys.argv[1:3]; L, H = 1080, 1920; K = 1.1; LK, HK = round(L*K), round(H*K); BL, OR = (255, 255, 255), (255, 128, 20)
F = functools.lru_cache(None)(lambda t: ImageFont.truetype(os.path.join(ICI, "..", "..", "polices", "Inter-ExtraBold.otf"), t))
def doux(x): x = min(max(x, 0), 1); return x*x*(3-2*x)
def rampe(t, a, b): return min(max((t-a)/(b-a), 0), 1)
# ------------------------------------------------------------------ géométrie des caméras fixes (pixels à l'échelle K)
CAM = json.load(open(f"{DOS}/cameras.json"))
def projeter(c, P):
    v = np.array(CAM[c]["vue"]); P = np.asarray(P, float); q = P@v[:3, :3].T+v[:3, 3]; z = -q[..., 2]; f = CAM[c]["f"]*H
    return np.stack([(L/2-CAM[c]["dec"]*H+f*q[..., 0]/z)*K, (H/2-f*q[..., 1]/z)*K], -1), z
@functools.lru_cache(None)
def fixe(n):
    a = cv2.imread(f"{DOS}/{n}.png"); s = f"{DOS}/{n}_spot.png"
    if os.path.exists(s):
        b = cv2.imread(s); m = cv2.GaussianBlur(cv2.erode((b.max(2) > 0).astype(np.uint8), np.ones((31, 31), np.uint8)).astype(np.float32), (0, 0), 6)[..., None]; a = (a*(1-m)+b*m+.5).astype(np.uint8)
    return cv2.resize(cv2.cvtColor(a, cv2.COLOR_BGR2RGB), (LK, HK), interpolation=cv2.INTER_AREA)
@functools.lru_cache(None)
def zcarte(c): return cv2.resize(np.load(f"{DOS}/z_{c}.npy"), (LK, HK), interpolation=cv2.INTER_NEAREST)
def invz(p, z): return np.linalg.lstsq(np.c_[p, np.ones(len(p))], 1/z, rcond=None)[0]       # 1/profondeur est affine à l'écran
YY, XX = np.mgrid[0:HK, 0:LK].astype(np.float32)
# ------------------------------------------------------------------ surfaces carrelées
def grille(o, u, v, n, du, dv, l, h, hors=()):
    """Carreaux d'un rectangle : origine, 2 directions, normale, étendues, format. Coupes comprises."""
    o, u, v, n = map(lambda a: np.array(a, float), (o, u, v, n)); T = []
    for i in range(math.floor(du[0]/l+1e-6), math.ceil(du[1]/l-1e-6)):
        for j in range(math.floor(dv[0]/h+1e-6), math.ceil(dv[1]/h-1e-6)):
            a0, a1, b0, b1 = max(i*l, du[0]), min((i+1)*l, du[1]), max(j*h, dv[0]), min((j+1)*h, dv[1])
            if (i, j) not in hors: T.append((np.array([o+u*a+v*b for a, b in ((a0, b0), (a1, b0), (a1, b1), (a0, b1))]), n))
    return T
def creux(T):
    for q, _ in T:
        px = np.maximum(abs(q[:, 0]-M.BX)-.05, 0)/.58; py = np.maximum(abs(q[:, 1]-M.BY)-.05, 0)/.80; q[:, 2] = -M.PENTE*(1-np.maximum(px, py).clip(0, 1))
    return T
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
S10 = creux(grille((M.BX-.05, M.BY-.05, 0), X, Y, Z, (M.DX[0]-M.BX+.05, M.DX[1]-M.BX+.05), (M.DY[0]-M.BY+.05, M.DY[1]-M.BY+.05), .1, .1, {(0, 0)}))
SM = grille((5.75, 8.32, 0), (0, -1, 0), Z, X, (0, 3.4), (0, 2.5), .6, .3)+grille((5.74, 8.31, 0), X, Z, (0, -1, 0), (0, 3.0), (0, 2.5), .6, .3)
def salon(l): return grille((M.SAL_X[0], 0, 0), X, Y, Z, (0, M.SAL_X[1]-M.SAL_X[0]), (0, 4.8), l, l)
def swc(l): return grille((M.WC_X[0], M.WC_Y[0], .004), X, Y, Z, (0, 1.8), (0, 1.2), l, l)
def ordre_sol(cam):
    c = -np.array(CAM[cam]["vue"])[:3, :3].T@np.array(CAM[cam]["vue"])[:3, 3]
    return lambda q: (round(-np.linalg.norm((q.mean(0)-c)*(1, .35, 0)), 1), q.mean(0)[1])      # rang par rang, du fond vers la caméra
def ordre_mur(q): m = q.mean(0); return (round(m[2]/.3), m[0]-m[1]*1.001)      # rang par rang, du bas vers le haut
class Pose:
    def __init__(s, cam, avant, apres, T, ordre, fen, chute=.42, haut=.32):
        s.cam, s.av, s.ap, s.fen, s.chute, s.haut = cam, avant, apres, fen, chute, haut; z = zcarte(cam); s.C = []; s.sur = np.zeros((HK, LK), np.uint8)
        plans = {}
        for q, n in T: plans.setdefault((tuple(n), round(float((q@n).mean()), 1)), []).append((q, n))
        for q, n in T:
            p, d = projeter(cam, q)
            if d.min() < .06:          # carreau en partie derrière la caméra : coupé avant l'objectif
                continue
            x0, y0 = np.floor(p.min(0)).astype(int); x1, y1 = np.ceil(p.max(0)).astype(int)+1; x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, LK), min(y1, HK)
            if x1-x0 < 2 or y1-y0 < 2: continue
            m = np.zeros((y1-y0, x1-x0), np.uint8); cv2.fillConvexPoly(m, np.round(p-(x0, y0)).astype(np.int32), 1); a = invz(p, d); zp = 1/(a[0]*XX[y0:y1, x0:x1]+a[1]*YY[y0:y1, x0:x1]+a[2])
            vu = m & (abs(z[y0:y1, x0:x1]-zp) < .035).astype(np.uint8); s.sur[y0:y1, x0:x1] |= vu
            if vu.sum() > 6: s.C.append((q, n, p))
        s.C.sort(key=lambda c: ordre(c[0])); N = len(s.C); s.t0 = fen[0]+(fen[1]-fen[0]-chute)*np.arange(N)/max(N-1, 1)
        s.surf = cv2.GaussianBlur(cv2.dilate(s.sur, np.ones((3, 3), np.uint8)).astype(np.float32), (0, 0), .7)
        b = fixe(apres).astype(np.float32); w = cv2.erode(s.sur, np.ones((3, 3), np.uint8)).astype(np.float32); g = lambda a: cv2.resize(cv2.GaussianBlur(cv2.resize(a, None, fx=.125, fy=.125, interpolation=cv2.INTER_AREA), (0, 0), 6), (LK, HK))
        plein = g(b*w[..., None])/(g(w)[..., None]+1e-4); s.tex = b*w[..., None]+plein*(1-w[..., None])
    def image(s, t):
        if t <= s.fen[0]: return fixe(s.av).copy()
        if t >= s.fen[1]+.35: return fixe(s.ap).copy()
        A, B = fixe(s.av).astype(np.float32), fixe(s.ap).astype(np.float32); m = np.zeros((HK, LK), np.uint8); vol = []
        for (q, n, p), t0 in zip(s.C, s.t0):
            u = (t-t0)/s.chute
            if u >= 1: cv2.fillConvexPoly(m, np.round(np.clip(p, -9000, 9000)).astype(np.int32), 1)
            elif u > 0: vol.append((q, n, p, u))
        g = rampe(t, *s.fen); fin = rampe(t, s.fen[1], s.fen[1]+.35); mf = cv2.GaussianBlur(m.astype(np.float32), (0, 0), .6); w = s.surf*np.maximum(mf, fin)+(1-s.surf)*g; w = w[..., None]; o = A+(B-A)*w
        for q, n, p, u in vol: s.poser(o, q, n, p, u)
        return np.clip(o+.5, 0, 255).astype(np.uint8)
    def poser(s, o, q, n, p, u):
        h = s.haut*(1-u*u); n = np.asarray(n); vis = min(u/.25, 1); d = np.array([1, 1, -1, -1])*.10*h; q2 = q+n*(h+d)[:, None]; p2, z2 = projeter(s.cam, q2)
        if z2.min() < .06: return
        r = np.r_[p, p2]; e = 26; x0, y0 = np.maximum(np.floor(r.min(0)-e).astype(int), 0); x1, y1 = np.minimum(np.ceil(r.max(0)+e).astype(int), (LK, HK))
        if x1-x0 < 2 or y1-y0 < 2: return
        R = np.s_[y0:y1, x0:x1]; w, hh = x1-x0, y1-y0; dec = np.array([x0, y0]); f8 = lambda a: np.round((a-dec)*16).astype(np.int32)
        om = np.zeros((hh, w), np.uint8); cv2.fillConvexPoly(om, f8(p), 255, cv2.LINE_AA, 4); fl = 2+40*h; om = cv2.GaussianBlur(om, (0, 0), fl).astype(np.float32)/255*s.surf[R]; o[R] *= (1-.42*vis*om)[..., None]      # ombre au sol
        a = invz(p2, z2); zt = 1/np.maximum(a[0]*XX[R]+a[1]*YY[R]+a[2], 1e-3); libre = (zcarte(s.cam)[R] > zt-.04).astype(np.float32)          # les meubles devant cachent le carreau
        def coller(pts, coul):
            k = np.zeros((hh, w), np.uint8); cv2.fillConvexPoly(k, f8(pts), 255, cv2.LINE_AA, 4); k = (k.astype(np.float32)/255*libre*vis)[..., None]; o[R] = o[R]*(1-k)+coul*k
        coller(projeter(s.cam, q2-n*.010)[0], np.array([112, 108, 102], np.float32))         # tranche
        G = cv2.getPerspectiveTransform(p.astype(np.float32)-0, (p2-dec).astype(np.float32)); coller(p2, cv2.warpPerspective(s.tex, G, (w, hh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)*(1+.10*h))
@functools.lru_cache(None)
def pose(n):
    return {"10": lambda: Pose("douche", "douche_nu", "douche_10", S10, lambda q: (-round((q.mean(0)[1]-M.BY)/.1), q.mean(0)[0]), M.POSE10, .34, .22),
            "30": lambda: Pose("murs", "murs_nu", "murs_30", SM, ordre_mur, M.POSE_MUR, .42, .17),
            "60": lambda: Pose("salon", "salon_nu", "salon_60", salon(.6), ordre_sol("salon"), M.POSE60),
            "120": lambda: Pose("salon", "salon_60", "salon_120", salon(1.2), ordre_sol("salon"), M.POSE120, .55, .40),
            "wc20": lambda: Pose("wc", "wc_nu", "wc_20", swc(.2), lambda q: (round(q.mean(0)[0]/.2), q.mean(0)[1]), M.POSE_WC, .34, .22),
            "wc60": lambda: Pose("wc", "wc_nu", "wc_60", swc(.6), lambda q: (round(q.mean(0)[0]/.6), q.mean(0)[1]), M.POSE_WC, .42, .30)}[n]()
# ------------------------------------------------------------------ l'eau : elle tombe, suit la pente et part dans la bonde
NX, NY = 316, 426; DOU = (6.50, 6.98, .21)
@functools.lru_cache(None)
def eau_hauteur():
    ch = f"{DOS}/eau.npy"
    if os.path.exists(ch): return np.load(ch)
    g = np.random.default_rng(4); n = round((M.EAU[1]-M.EAU[0])*M.IPS); P = np.empty((0, 2)); V = np.empty((0, 2)); W = np.zeros((NY, NX)); R = []; fl = lambda a, s: cv2.GaussianBlur(a, (0, 0), s)
    veine = fl(g.normal(size=(NY, NX)), 11); veine /= veine.std(); vy, vx = np.gradient(veine)
    for k in range(n):
        for _ in range(3):
            if k < n-26: m = 170; a = g.uniform(0, 6.283, m); q = np.sqrt(g.uniform(0, 1, m))*DOU[2]; P = np.r_[P, np.c_[DOU[0]+q*np.cos(a), DOU[1]+q*np.sin(a)]]; V = np.r_[V, np.c_[np.cos(a), np.sin(a)]*g.uniform(.1, .6, (m, 1))]
            d = np.array([M.BX, M.BY])-P; di = np.linalg.norm(d, axis=1, keepdims=True)+1e-6; ix = np.clip(((P[:, 0]-M.DX[0])/1.26*NX).astype(int), 0, NX-1); iy = np.clip(((P[:, 1]-M.DY[0])/1.70*NY).astype(int), 0, NY-1)
            V += (d/di*1.7-np.c_[vx[iy, ix], vy[iy, ix]]*-7.0-V*2.6+g.normal(size=P.shape)*.6)/90; P = P+V/90; ok = di[:, 0] > .05; P, V = P[ok], V[ok]
            P[:, 0] = np.clip(P[:, 0], M.DX[0]+.01, M.DX[1]-.01); P[:, 1] = np.clip(P[:, 1], M.DY[0]+.01, M.DY[1]-.01)
        h = np.histogram2d(P[:, 1], P[:, 0], bins=(NY, NX), range=(M.DY, M.DX))[0]; W = W*.84+fl(h, 3.2)*.16; R.append(fl(W, 1.6).astype(np.float32))
    np.save(ch, np.array(R)); return np.array(R)
@functools.lru_cache(None)
def eau_carte():
    """Pour chaque pixel du receveur : sa position (m) sur le sol en pente."""
    c = CAM["douche"]; v = np.array(c["vue"]); o = -v[:3, :3].T@v[:3, 3]; f = c["f"]*H; d = np.stack([(XX/K-L/2)/f, -(YY/K-H/2)/f, -np.ones_like(XX)], -1)@v[:3, :3]; z = np.zeros((HK, LK))
    for _ in range(4):
        s = (z-o[2])/np.minimum(d[..., 2], -1e-3); x, y = o[0]+d[..., 0]*s, o[1]+d[..., 1]*s; z = -M.PENTE*(1-np.maximum(np.maximum(abs(x-M.BX)-.05, 0)/.58, np.maximum(abs(y-M.BY)-.05, 0)/.80).clip(0, 1))
    return ((x-M.DX[0])/1.26*NX-.5).astype(np.float32), ((y-M.DY[0])/1.70*NY-.5).astype(np.float32)
@functools.lru_cache(None)
def eau_bruit():
    g = np.random.default_rng(2); b = g.normal(size=(512, 512)).astype(np.float32); b = np.tile(b, (3, 3)); a = cv2.GaussianBlur(b, (0, 0), 7)[512:1024, 512:1024]; return a/a.std()
def eau(im, t):
    j = min(int((t-M.EAU[0])*M.IPS), round((M.EAU[1]-M.EAU[0])*M.IPS)-1); W = eau_hauteur(); part = 1-doux(rampe(t, M.EAU[1]-.35, M.EAU[1]-.02)); u, v = eau_carte(); h = W[j]
    gx, gy = np.meshgrid(np.linspace(*M.DX, NX), np.linspace(*M.DY, NY)); dx, dy = gx-M.BX, gy-M.BY; dist = np.hypot(dx, dy); ang = np.arctan2(dy, dx); s = t-M.EAU[0]
    on = cv2.remap(eau_bruit(), (ang*82).astype(np.float32) % 511, ((dist*330+s*150) % 511).astype(np.float32), cv2.INTER_LINEAR)       # rides qui filent vers la bonde
    lourd = np.clip(h/1.0, 0, 1); H_ = np.sqrt(np.clip(h, 0, None))*.8+on*.42*lourd; mouille = np.clip(W[:j+1].max(0)/.16, 0, 1).astype(np.float32); eau_ = np.clip((h-.05)/.30, 0, 1)
    ny, nx = np.gradient(cv2.GaussianBlur(H_.astype(np.float32), (0, 0), 1.0)); R = lambda a: cv2.remap(a.astype(np.float32), u, v, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    sol = (abs(zcarte("douche")-projz()) < .05).astype(np.float32); m, e, nx, ny = R(mouille)*sol*part, R(eau_)*sol*part, R(nx), R(ny)
    b = cv2.remap(im, (XX+nx*9*e), (YY+ny*9*e), cv2.INTER_LINEAR).astype(np.float32); b *= 1-.20*m[..., None]; b = b*(1-e[..., None]*np.array([.13, .05, .01], np.float32))
    n = 1/np.sqrt(1+(nx*7)**2+(ny*7)**2); lum = (nx*7*-.45+ny*7*.72+1*.53)*n; sp = np.clip((lum-.70)/.26, 0, 1)**2*e; ciel = np.clip(.5-lum, 0, 1)*e; b = b*(1-.5*ciel[..., None]*.35)+(np.array([250, 253, 255], np.float32)-b)*(sp*.85)[..., None]
    # gouttes et éclaboussures
    q = np.random.default_rng(1000+j); c = np.zeros((HK, LK), np.uint8)
    if t < M.EAU[1]-26/M.IPS:
        a = q.uniform(0, 6.283, 46); r = np.sqrt(q.uniform(0, 1, 46))*DOU[2]; z = q.uniform(0, 1.15, 46); x, y = DOU[0]+r*np.cos(a), DOU[1]+r*np.sin(a); p0, _ = projeter("douche", np.c_[x, y, z]); p1, _ = projeter("douche", np.c_[x, y, z+.11])
        for i in range(46): cv2.line(c, *[tuple(int(k*16) for k in p) for p in (p0[i], p1[i])], int(q.uniform(90, 200)), 2, cv2.LINE_AA, 4)
        for age in range(3):
            q2 = np.random.default_rng(1000+j-age); a = q2.uniform(0, 6.283, 14); r = np.sqrt(q2.uniform(0, 1, 14))*DOU[2]; ray = .012+.013*age
            for x, y in zip(DOU[0]+r*np.cos(a), DOU[1]+r*np.sin(a)): w = np.linspace(0, 6.283, 22); p, _ = projeter("douche", np.c_[x+ray*np.cos(w), y+ray*np.sin(w), np.full(22, -.01)]); cv2.polylines(c, [np.round(p*16).astype(np.int32)], True, (150, 90, 45)[age], 1, cv2.LINE_AA, 4)
    c = cv2.GaussianBlur(c, (0, 0), .8).astype(np.float32)[..., None]/255; return np.clip(b+(255-b)*c*.5, 0, 255).astype(np.uint8)
@functools.lru_cache(None)
def projz():
    p, z = projeter("douche", [(x, y, -.01) for x in M.DX for y in M.DY]); a = invz(p, z); return 1/np.maximum(a[0]*XX+a[1]*YY+a[2], 1e-3)
# ------------------------------------------------------------------ habillage
@functools.lru_cache(None)
def titre(blanc, orange):
    voile = 0 if "chez" in orange else .42 if "osez" in orange else .62; y = np.linspace(1, 0, H); a = np.clip((y-.60)/.26, 0, 1); a = a*a*(3-2*a)*voile*255; c = np.zeros((H, L, 4), np.uint8); c[..., 3] = a[:, None]; c = Image.fromarray(c); f = F(96)
    li = [(x, k) for x, k in ((blanc, BL), (orange, OR)) if x]; o = Image.new("RGBA", (L, H)); q = ImageDraw.Draw(o)
    for i, (x, _) in enumerate(li):
        assert q.textlength(x, font=f) <= L-100, x; q.text((L/2, 178+i*111), x, font=f, fill=(0, 0, 0, 200), anchor="ma")
    c = Image.alpha_composite(c, o.filter(ImageFilter.GaussianBlur(8))); d = ImageDraw.Draw(c)
    for i, (x, k) in enumerate(li): d.text((L/2, 174+i*111), x, font=f, fill=k, anchor="ma")
    return c
@functools.lru_cache(None)
def pastille(t, taille=52, fond=(15, 19, 22, 225), coul=BL):
    f = F(taille); w = int(ImageDraw.Draw(Image.new("L", (1, 1))).textlength(t, font=f))+taille; h = int(taille*1.62); S = 4; m = Image.new("L", (w*S, h*S)); ImageDraw.Draw(m).rounded_rectangle([0, 0, w*S-1, h*S-1], h*S*.32, fill=fond[3]); o = Image.new("RGBA", (w, h)); o.paste(fond[:3], (0, 0), m.resize((w, h), Image.LANCZOS)); ImageDraw.Draw(o).text((w/2, h/2), t, font=f, fill=coul, anchor="mm"); return o
def opacite(c, a):
    if a >= .999: return c
    c = c.copy(); c.putalpha(c.getchannel("A").point(lambda v: int(v*a))); return c
def coller(im, p, cx, cy, e=1.):
    if e <= .02: return
    if e < 1: z = .8+.2*personnage._elan(e); p = opacite(p.resize((max(1, int(p.width*z)), max(1, int(p.height*z))), Image.BICUBIC), min(1, e*2))
    im.alpha_composite(p, (int(cx-p.width/2), int(cy-p.height/2)))
# début, blanc, orange, personnage
PLANS = [(0, "Petit ou grand", "carreau ?", "pense"), (5, "Sol de douche :", "petit format", "sourire"), (13, "Murs :", "30x60", "sourire"), (20, "", "Salon", "sourire"), (22, "60x60 :", "la valeur sûre", "sourire"),
         (29, "120x120 :", "effet grand espace", "sourire"), (38, "Petite pièce :", "osez le grand", "sourire"), (45, "", "Et chez vous ?", "clin"), (50, None, None, None)]
DEB = [p[0] for p in PLANS]+[M.DUREE]; ROLES = [p[3] for p in PLANS]
def cadrer(a, z=1.):            # échelle K -> 1080x1920, avec zoom au centre (= même effet que changer la focale)
    s = z/K; return cv2.warpAffine(a, np.array([[s, 0, L/2-LK/2*s+.5*s-.5], [0, s, H/2-HK/2*s+.5*s-.5]]), (L, H), flags=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
def video(k): return cv2.resize(cv2.cvtColor(cv2.imread(f"{DOS}/v_{k:04d}.png"), cv2.COLOR_BGR2RGB), (L, H), interpolation=cv2.INTER_CUBIC)
def zoom(n, t, a, b): return 1+(M.ZOOM[n]-1)*(lambda x: x if n != "wc" else 0)(doux(rampe(t, a, b)))
def regle(t):
    j = round(rampe(t, *M.REGLE)*21); r = cv2.imread(f"{DOS}/r_{j:02d}.png", cv2.IMREAD_UNCHANGED); r = cv2.resize(r, (LK, HK), interpolation=cv2.INTER_AREA); v = (r[..., :3].max(2) > 0).astype(np.uint8); m = cv2.GaussianBlur(cv2.erode(v, np.ones((25, 25), np.uint8)).astype(np.float32), (0, 0), 5)[..., None]
    return (fixe("salon_120")*(1-m)+cv2.cvtColor(r[..., :3], cv2.COLOR_BGR2RGB)*m+.5).astype(np.uint8)
@functools.lru_cache(None)
def fond_formats(): a = np.asarray(Image.open(f"{DOS}/formats.png").convert("RGB").resize((L, H), Image.LANCZOS)); return Image.fromarray(np.r_[a[240:], np.repeat(a[-1:], 240, 0)])
def formats(t):
    u = t-M.FORMATS[0]; a = fond_formats(); g = a.crop((0, 0, L, 1920)); fond = Image.new("RGB", (L, H), a.getpixel((20, 1500))); im = fond.convert("RGBA")
    CA = [(59, 308, "10x10"), (559, 308, "30x60"), (59, 808, "60x60"), (559, 808, "120x120")]
    for i, (x, y, n) in enumerate(CA):
        e = rampe(u, .10+i*.28, .55+i*.28)
        if e > 0:
            c = g.crop((x-9, y-9, x+471, y+471)).convert("RGBA"); im.alpha_composite(opacite(c, min(1, e*1.8)), (x-9, int(y-9+46*(1-doux(e))))); coller(im, pastille(n, 58), x+231, y+395, rampe(u, .4+i*.28, .75+i*.28))
    e = rampe(u, 1.7, 2.1)
    if e > 0:
        d = Image.new("RGBA", (L, H)); q = ImageDraw.Draw(d); y = 1312; q.line([(566, y), (1014, y)], fill=OR, width=6)
        for x, s in ((560, 1), (1020, -1)): q.polygon([(x, y), (x+22*s, y-13), (x+22*s, y+13)], fill=OR)
        im = Image.alpha_composite(im, opacite(d, e)); coller(im, pastille("1,20 m", 44, (255, 128, 20, 255)), 790, 1312, e)
    return im
@functools.lru_cache(None)
def carte():
    a = cadrer(fixe("salon_120"), M.ZOOM["salon"]); b = cv2.GaussianBlur(a, (0, 0), 26).astype(np.float32)*.80; x0, y0, x1, y1 = 80, 560, 1000, 1290; S = 3; m = Image.new("L", (L*S//3, H*S//3)); ImageDraw.Draw(m).rounded_rectangle([x0, y0, x1, y1], 56, fill=255); m = np.asarray(m.filter(ImageFilter.GaussianBlur(.7)), np.float32)[..., None]/255
    om = cv2.GaussianBlur(np.roll(m[..., 0], 18, 0), (0, 0), 30)[..., None]; f0 = b*(1-.35*om*(1-m)); grain = np.random.default_rng(1).normal(size=(H, L, 1)).astype(np.float32)*2.2; verre = cv2.GaussianBlur(a, (0, 0), 60).astype(np.float32)*.46+np.array([30, 34, 38], np.float32)+grain
    haut = np.clip(1-(YY[:H, :L]-y0)/420, 0, 1)[..., None]*16; o = Image.fromarray(np.clip(f0*(1-m)+(verre+haut)*m, 0, 255).astype(np.uint8)).convert("RGBA"); c = Image.new("RGBA", (L, H)); ImageDraw.Draw(c).rounded_rectangle([x0, y0, x1, y1], 56, outline=(255, 255, 255, 120), width=3); return Image.fromarray(np.clip(b, 0, 255).astype(np.uint8)).convert("RGBA"), Image.alpha_composite(o, c)
def fin(t):
    u = t-M.FIN[0]; f, p = carte(); im = Image.blend(f, p, doux(u/.45)); d = Image.new("RGBA", (L, H)); q = ImageDraw.Draw(d)
    q.text((540, 690), "Votre projet", font=F(104), fill=BL, anchor="mm"); im = Image.alpha_composite(im, opacite(d, doux((u-.25)/.35))); coller(im, pastille("06 61 86 05 22", 82, (255, 128, 20, 255)), 540, 880, rampe(u, .5, .95))
    d = Image.new("RGBA", (L, H)); q = ImageDraw.Draw(d); q.text((540, 1060), "EURL Glebeau · Père et Fils", font=F(54), fill=BL, anchor="mm"); q.text((540, 1150), "Carreleur · Lusanger (44)", font=F(48), fill=(232, 234, 236), anchor="mm"); return Image.alpha_composite(im, opacite(d, doux((u-.8)/.4)))
def wc(t):
    y0 = 684; e = doux(rampe(t, *M.PARTAGE)); a = cadrer(pose("wc20").image(t)); im = a.copy(); d = round(y0*e); im[:H-d] = a[d:]; yb = round(H-960*e)
    if e > 0: b = cadrer(pose("wc60").image(t)); im[yb:] = b[y0:y0+H-yb]; im[max(yb-4, 0):yb+4] = 255
    im = Image.fromarray(im).convert("RGBA"); p = rampe(t, M.PARTAGE[1]-.1, M.PARTAGE[1]+.3); coller(im, pastille("20x20", 58), 160, 880, p); coller(im, pastille("60x60", 58, (255, 128, 20, 255)), 160, 1040, p); return im
def base(t, k):
    if k < 150: return video(k)
    if t < M.VOL_MUR[0]-1e-6:
        a = pose("10").image(t); a = eau(a, t) if t >= M.EAU[0] else a; return cadrer(a, zoom("douche", t, 5, 13))
    if t < M.VOL_MUR[1]-1e-6: return video(k)
    if t < M.VOL_SALON[0]-1e-6: return cadrer(pose("30").image(t), zoom("murs", t, 14, 20))
    if t < M.VOL_SALON[1]-1e-6: return video(k)
    if t < M.VOL_WC[0]-1e-6: return cadrer(pose("60").image(t) if t < M.POSE120[0] else pose("120").image(t) if t < M.REGLE[0] else regle(t), zoom("salon", t, 22, 38))
    if t < M.VOL_WC[1]-1e-6: return video(k)
    if t < M.FORMATS[0]-1e-6: return wc(t)
    return formats(t) if t < M.FIN[0]-1e-6 else fin(t)
def image(k):
    t = k/M.IPS; im = base(t, k); im = im if isinstance(im, Image.Image) else Image.fromarray(im).convert("RGBA")
    for c in (M.FORMATS[0], M.FIN[0]):        # deux seuls fondus : vers la comparaison, vers la carte de fin
        if c <= t < c+.3: a = base(c-1/M.IPS, round(c*M.IPS)-1); im = Image.blend(a if isinstance(a, Image.Image) else Image.fromarray(a).convert("RGBA"), im, (t-c)/.3)
    i = next(i for i in range(len(PLANS)) if DEB[i] <= t+1e-6 < DEB[i+1]); u = t-DEB[i]; _, b, o, _ = PLANS[i]; e = doux(u/.22) if i else 1
    if e < 1 and PLANS[i-1][1] is not None: im = Image.alpha_composite(im, opacite(titre(*PLANS[i-1][1:3]), 1-e))
    if b is not None: im = Image.alpha_composite(im, opacite(titre(b, o), e))
    if 35.7 <= t < 38: coller(im, pastille("Règle de 2 m", 48), 700, 1420, rampe(t, 35.7, 36.05)*(1-rampe(t, 37.7, 37.95)))
    personnage.ajouter(im, ROLES, i, u+(1 if i == 0 else 0), DEB[i+1]-DEB[i]+(1 if i == 0 else 0)); return im.convert("RGB")
def octets(k): return image(k).tobytes()
if __name__ == "__main__":
    if os.environ.get("TEST"):
        T = [float(x) for x in os.environ["TEST"].split(",")]; l = int(os.environ.get("LARGE", 270)); c = int(os.environ.get("COL", 7)); h = l*16//9; eau_hauteur()
        with Pool(4) as p: I = p.map(image, [round(x*M.IPS) for x in T], 1)
        m = Image.new("RGB", (c*l, -(-len(I)//c)*h)); [m.paste(i.resize((l, h), Image.LANCZOS), (j % c*l, j//c*h)) for j, i in enumerate(I)]; m.save(SORTIE); sys.exit()
    eau_hauteur(); n = round(M.DUREE*M.IPS); f = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(M.IPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p", "-movflags", "+faststart", SORTIE], stdin=subprocess.PIPE)
    with Pool(4) as p:
        for b in p.imap(octets, range(n), 12): f.stdin.write(b)
    f.stdin.close(); f.wait(); print("Vidéo prête :", SORTIE)
