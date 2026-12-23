"""Redresse le sol des photos (vue de dessus, 1 mm/pixel) et fabrique les reliefs de colle."""
import numpy as np, os
from PIL import Image, ImageDraw, ImageFilter
from commun import *
D = os.path.join(ICI, "textures"); nx, ny = int(round((X1-X0)/MM)), int(round((Y1-Y0)/MM))
gx, gy = np.meshgrid(X0+(np.arange(nx)+.5)*MM, Y1-(np.arange(ny)+.5)*MM)             # ligne 0 = fond
P = np.stack([gx, gy, 0*gx], -1)
def redresser(i):
    a = np.asarray(Image.open(f"{ICI}/photos/photo{i+1}.jpg")).astype(np.float32); p = projeter(i, P)-.5
    x = np.clip(p[..., 0], 0, W-1.01); y = np.clip(p[..., 1], 0, H-1.01); ix, iy = x.astype(int), y.astype(int); fx, fy = (x-ix)[..., None], (y-iy)[..., None]
    t = (a[iy, ix]*(1-fx)+a[iy, ix+1]*fx)*(1-fy)+(a[iy+1, ix]*(1-fx)+a[iy+1, ix+1]*fx)*fy
    m = Image.new("L", (W, H), 0); d = ImageDraw.Draw(m)
    polys = POLY.get(i, [[(0, 1500), (50, 1560), (180, 1720), (300, 1880), (285, 1975), (250, 2016), (0, 2016)], [(1300, 1720), (1240, 1800), (1172, 1905), (1190, 1965), (1200, 2016), (1512, 2016), (1512, 1500)]])
    for q in polys: d.polygon(q, fill=255)
    if i == 1: d.polygon([(50, 1602), (138, 1612), (290, 1682), (292, 1742), (135, 1746)], fill=255)          # la cale en bois
    m = np.asarray(m.filter(ImageFilter.MaxFilter(9)))[iy, ix] > 0; return t, m
def boucher(t, m, pas):
    """Remplit les zones cachées en recopiant la matière voisine, décalée de `pas` pixels (dx, dy)."""
    t, m = t.copy(), m.copy()
    for dx, dy in pas:
        s = np.roll(t, (dy, dx), (0, 1)); sm = np.roll(m, (dy, dx), (0, 1)); ok = m & ~sm; ok &= np.ones_like(ok)
        t[ok] = s[ok]; m[ok] = False
    return t
sauver = lambda a, n: Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(f"{D}/{n}")
osb, mo = redresser(0); natte, mn = redresser(1); car, mc = redresser(2)
osb = boucher(osb, mo, [(0, k) for k in (150, 300, 450, 600)]+[(200, 0), (-200, 0), (400, 0), (-400, 0)])
brut = natte; natte = boucher(natte, mn, [(0, 550), (0, 480), (0, 200), (0, 400), (0, 600), (150, 0), (-150, 0), (-300, 0), (300, 0)])
v = np.zeros_like(mn); v[1880:2318, 60:640] = True; vois = v & ~mn & (gx > X0+.12) & (gx < X0+.52); z = mn & v          # même teinte que la natte autour
natte[z] = (natte[z]-natte[z].mean(0))*1.35+brut[vois].mean(0); natte = np.clip(natte, 0, 255)
car = boucher(car, mc, [(0, 600), (600, 0), (-600, 0), (0, 300)])
for a, n in ((osb, "osb"), (natte, "natte"), (car, "carreaux")): sauver(a, n+".png")
def lumiere(a):
    g = Image.fromarray(a.mean(2).astype(np.uint8)).resize((nx//10, ny//10)).filter(ImageFilter.GaussianBlur(14)).resize((nx, ny), 3); g = (np.asarray(g)/255.)**2.2
    return np.clip(g/np.percentile(g, 75), .55, 1.1)
rng = np.random.default_rng(4)
def bruit(e): 
    b = Image.fromarray(rng.random((max(3, ny//e), max(3, nx//e))).astype(np.float32)).resize((nx, ny), 3); return np.asarray(b)-.5
def colle(coul, lum, fond, voile, nom, bandes):
    """Sillons de peigne (pas 10 mm) dans le sens du passage, + carte de l'instant où le peigne passe (0..1)."""
    h = np.zeros((ny, nx)); T = np.full((ny, nx), 2.); n = len(bandes)
    for k, (a, b) in enumerate(bandes):
        s = (gy >= a) & (gy < b); u = (gx-X0)/(X1-X0); u = u if k % 2 == 0 else 1-u
        v = gy+.012*np.sin(3*u+k*1.7)+.006*bruit(180)+.003*bruit(60)
        r = np.cos(2*np.pi*v/.010); h[s] = (np.clip(.5+.75*r, 0, 1)*(1+.5*bruit(25)))[s]; T[s] = ((k+u+.012*bruit(20))/n)[s]
    T[(gx < XC) & (gy > YC)] = 2.; bord = .004+.006*(bruit(40)+.5); T[(gx < X0+bord) | (gx > X1-bord)] = 2.
    h = np.clip(h+.10*bruit(12), 0, 1.2); vis = np.clip(voile+(1-voile)*h*1.3, 0, 1)[..., None]
    c = (np.asarray(coul)*lum[..., None]*(1+.05*bruit(30)[..., None]))*vis+(fond/255.)**2.2*(1-vis)
    sauver(255*np.clip(c, 0, 1)**(1/2.2), nom+".png"); np.savez_compressed(f"{D}/{nom}.npz", h=h[::2, ::2].astype(np.float32), T=T[::2, ::2].astype(np.float32))
L = .29; n = int(np.ceil((Y1-Y0)/L)); colle((.80, .79, .76), lumiere(osb), osb, .60, "colle_blanche", [(Y1-(k+1)*L, Y1-k*L) for k in range(n)])
colle((.33, .325, .315), lumiere(natte), natte, .72, "colle_grise", [(1.8-.3*k, (2.2 if k == 0 else 2.1-.3*k)) for k in range(8)])
print(nx, ny, n)
