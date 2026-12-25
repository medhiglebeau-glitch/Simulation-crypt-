"""Textures tirées des photos -> textures/*.png et lames.npz (à relancer après calibrer.py)."""
from commun import *
D = f"{ICI}/textures"; os.makedirs(D, exist_ok=True); rng = np.random.default_rng(3)
def redresser(i):
    M = sol(i, cadre=False); f = cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP
    return cv2.warpPerspective(photo(i), M, (NX, NY), flags=f), cv2.erode(cv2.warpPerspective(np.full(DIM[i][::-1], 255, np.uint8), M, (NX, NY), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP), np.ones((9, 9))) > 0
flou = lambda a, s: cv2.GaussianBlur(a, (0, 0), s)
def bruit(s, forme=(NY, NX)): b = flou(rng.standard_normal((forme[0]//4+1, forme[1]//4+1)).astype(np.float32), max(s/4, .6)); b = cv2.resize(b/b.std(), forme[::-1], interpolation=cv2.INTER_CUBIC); return b
def boucher(t, trou, pas, marge=28):
    """Remplit un trou avec le sol voisin, fondu dans la teinte des bords."""
    B = 60; t = cv2.copyMakeBorder(t, B, B, B, B, cv2.BORDER_REFLECT_101); m = np.pad(cv2.dilate(trou.astype(np.uint8)*255, np.ones((marge, marge))), B); y, x = np.nonzero(m); a, b, c, d = y.min(), y.max()+1, x.min(), x.max()+1; dx, dy = pas
    src = t[a+dy-20:b+dy+20, c+dx-20:d+dx+20]; mm = np.pad(m[a:b, c:d], 20); r = cv2.boundingRect(mm)
    return cv2.seamlessClone(src, t, mm, (c-20+r[0]+r[2]//2, a-20+r[1]+r[3]//2), cv2.NORMAL_CLONE)[B:-B, B:-B]
def bords(t, ok):                    # prolonge la matière hors de la photo (miroir vers l'intérieur)
    t = t.copy()
    for c in range(NX):
        l = np.nonzero(ok[:, c])[0]; n = l.max()
        if n < NY-1: k = np.arange(1, NY-n); k = np.minimum(k % (2*n-400), 2*n-400-k % (2*n-400)); t[n+1:, c] = t[n-k, c]
    return t
# 1. sol de départ sans les seaux ni les sacs. Polygones en 4 mm sur le sol redressé.
t, ok = redresser(0); t = bords(t, ok)
def trou(p): m = np.zeros((NY, NX), np.uint8); cv2.fillPoly(m, [np.array(p, np.int32)*4], 1); return m > 0
for p, pas in ((((196, 830), (296, 822), (300, 870), (196, 870)), (0, -280)), (((196, 215), (330, 215), (352, 285), (396, 275), (398, 330), (372, 420), (350, 492), (296, 492), (286, 455), (215, 455)), (0, 1440)),
               (((0, 500), (18, 462), (100, 452), (134, 484), (152, 560), (148, 604), (105, 612), (60, 602), (0, 632)), (0, -760)),
               (((56, 762), (100, 748), (152, 790), (142, 826), (66, 836)), (600, -160)), (((440, 806), (520, 802), (520, 880), (440, 880)), (-360, -360))):
    t = boucher(t, trou(p), pas)
cv2.imwrite(f"{D}/depart.png", bords(t, ok))
# 2. ragréage
r, ok = redresser(1); ok &= GY > -2.72; r = bords(r, ok); cv2.imwrite(f"{D}/ragreage.png", r)
# 3. colle : sillons de peigne (10 mm) dans la longueur, 1 mm par pixel
nx, ny = NX, NY; x = XG+(np.arange(nx)+.5)*.001; y = -(np.arange(ny)+.5)*.001; X = np.tile(x.astype(np.float32), (ny, 1)); Y = np.tile(y.astype(np.float32)[:, None], (1, nx)); b1, b2, b3 = bruit(160, (ny, nx)), bruit(45, (ny, nx)), bruit(9, (ny, nx))
PAS = LARG; pa = np.floor((XD-X)/PAS); ph = X+.010*np.sin(Y*3.1+pa*2.1)+.0022*b1+.0008*b2; h = np.clip(.5+.8*np.cos(2*np.pi*ph/.010), 0, 1)*(1+.12*b2); h = np.where((XD-X) % PAS < .006, .9, h)+.06*b3
g = cv2.Sobel(flou(h, 1.1), cv2.CV_32F, 1, 0, ksize=3)/8; lum = np.clip(.80+.62*g+.20*(h-.5), .3, 1.25)
lr = cv2.resize(flou(r.astype(np.float32).mean(2), 180), (nx, ny)); lr = np.clip(lr/np.median(lr), .8, 1.25); c = np.array([128, 131, 132], np.float32)*(lum*lr*(1+.02*b1))[..., None]; cv2.imwrite(f"{D}/colle.png", np.clip(c, 0, 255).astype(np.uint8))
# 4. lames : découpées une par une dans la photo finie
t, ok = redresser(2); t = t.astype(np.float32); hau = {int(k): v for k, v in C["joints"].items()}; hau[-6] = -.965; pl = []
for c in range(-6, 6):
    xa, xb = max(XG, c*LARG), min(XD, (c+1)*LARG); xa = XG if c == -6 else xa; xb = XD if c == 5 else xb; hh = hau[c]+(LONG if hau[c] < -LONG-.10 else 0); ys = [0.]+[v for v in hh-LONG*np.arange(6) if v < -.05]
    for a, b in zip(ys, ys[1:]):
        if a > -3.45: pl.append((c, xa, xb, a, b))
px = lambda p: (round((p[1]-XG)/MM), round((p[2]-XG)/MM), round(-p[3]/MM), round(-p[4]/MM))
eclat = np.zeros((NY, NX), bool); eclat[1760:2760, 2040:2280] = eclat[2560:2800, 1350:1500] = True; bonnes, entieres = [], []           # reflets de la fenêtre et de la lampe
for p in pl: a, b, c, d = px(p); d2 = min(d, NY); q = ok[c:d2, a:b]; e = eclat[c:d2, a:b]; bonnes.append(q.shape[0] > .8*(d-c) and q.mean() > .5 and e.mean() < .01); entieres.append(bonnes[-1] and q.mean() > .995)
pleines = [i for i, p in enumerate(pl) if entieres[i] and abs(p[3]-p[4]-LONG) < .01 and -4 < p[0] < 3 and p[3] < -.8]          # modèles : lames nettes, proches de l'appareil
complet = bords(t, ok)
print(len(pl), "lames,", sum(bonnes), "entières dans la photo,", len(pleines), "modèles")
tx = {}
petit = cv2.resize(t, (NX//10, NY//10), interpolation=cv2.INTER_AREA); mk = cv2.resize((ok & ~eclat).astype(np.float32), (NX//10, NY//10), interpolation=cv2.INTER_AREA); mk = (mk > .99).astype(np.float32)      # éclairage de la pièce
LUM = cv2.resize((flou(petit*mk[..., None], 22)+flou(petit*mk[..., None], 70)*.05+.02*petit[mk > 0].mean(0))/(flou(mk, 22)+flou(mk, 70)*.05+.02)[..., None], (NX, NY)); zone = lambda p: LUM[slice(*px(p)[2:]), slice(*px(p)[:2])].mean((0, 1))
for i, p in enumerate(pl):
    a, b, c, d = px(p)
    if bonnes[i]: q = complet[c:d, a:b]; q = np.concatenate([q, q[::-1][:d-c-len(q)]]) if len(q) < d-c else q
    else: q = t[slice(*px(pl[(j := pleines[(i*7) % len(pleines)])])[2:]), slice(*px(pl[j])[:2])]; q = cv2.resize(q[::-1, ::-1][:d-c], (b-a, d-c), interpolation=cv2.INTER_AREA) if d-c < q.shape[0]-3 else cv2.resize(q[::-1, ::-1], (b-a, d-c))
    if not bonnes[i]: q = q*np.clip(zone(p)/zone(pl[j]), .8, 1.2)
    if p[3] == 0: k = min(round(.062/MM), len(q)//2); q = q.copy(); q[:k] = q[k:2*k][::-1]                       # la plinthe cachait le bord
    if p[0] == -6: k = round(.05/MM); q = q.copy(); q[:, :k] = q[:, k:2*k][:, ::-1]
    if p[0] == 5: k = round(.05/MM); q = q.copy(); q[:, -k:] = q[:, -2*k:-k][:, ::-1]
    q = q.copy(); m = 6; q[:, :m] = q[:, m:m+1]; q[:, -m:] = q[:, -m-1:-m]; q[:m] = q[m:m+1]; q[-m:] = q[-m-1:-m]; tx[f"t{i}"] = np.clip(q, 0, 255).astype(np.uint8)      # sans le joint de la photo
lig = np.concatenate([t[:3000, round((c*LARG-XG)/MM)-6:round((c*LARG-XG)/MM)+7].min(1)[ok[:3000, round((c*LARG-XG)/MM)]] for c in range(-3, 4)]); teinte = np.median(lig, 0); print("teinte du joint (BGR)", teinte)
np.savez(f"{D}/lames.npz", p=np.array(pl), teinte=teinte, **tx)
# 5. plinthes (1 mm par pixel), sur leurs plans dans la photo 3
HP = .078; E = .011; ph3 = photo(2)
for nom, o, u, n in (("fond", (XG, -E, HP), (.001, 0, 0), round((XD-XG)*1000)), ("gauche", (XG+E, 0, HP), (0, -.001, 0), 3400), ("droite", (XD-E, 0, HP), (0, -.001, 0), 3400)):
    im = cv2.warpPerspective(ph3, plan(2, o, u, (0, 0, -.001), False), (n, round(HP*1000)), flags=cv2.INTER_CUBIC | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_CONSTANT); k = dict(fond=17, gauche=23, droite=0)[nom]; im = cv2.resize(im[k:], (n, 68)); f_ = int(np.nonzero(im.min((0, 2)) > 0)[0].max())-4; im[:, f_:] = im[:, f_-np.minimum(np.arange(n-f_), 2*f_-np.arange(n-f_)-1).clip(0, f_)]; cv2.imwrite(f"{D}/plinthe_{nom}.png", im)
