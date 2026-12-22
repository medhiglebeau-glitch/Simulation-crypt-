"""Le personnage carreleur, ajouté au montage (planche : personnage/planche.png).

Rôle par plan : None (absent), "pied", ou une pastille "pense", "sourire", "clin".
S'il garde la même place d'un plan à l'autre il reste, sinon il entre et sort.
"""
import math, os
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
PLANCHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "personnage", "planche.png")
L, H, BAS = 1080, 1920, 250; D = 290; HP = 1130; XP, YP = 60, H-BAS-D-34; ENTREE, SORTIE = .35, .22
TETES = {"sourire": (12, 15, 262, 383), "clin": (12, 410, 272, 768), "pense": (12, 790, 284, 1208)}
CONTOUR = [(285, 5), (640, 5), (640, 290), (686, 350), (697, 400), (697, 455), (690, 474), (670, 493), (616, 497), (632, 560), (646, 595), (660, 640), (660, 715), (654, 740), (654, 850), (643, 870), (648, 1000), (662, 1125), (690, 1148), (765, 1165), (765, 1240), (285, 1240)]
def _pied():
    A = Image.open(PLANCHE).convert("RGB"); k = A.width/1254; x0, y0 = 285, 5; im = A.crop([int(v*k) for v in (x0, y0, 765, 1240)]); a = np.asarray(im).astype(int)
    m = Image.new("L", im.size, 0); ImageDraw.Draw(m).polygon([((x-x0)*k, (y-y0)*k) for x, y in CONTOUR], fill=255)
    clair, sat = a.min(2), a.max(2)-a.min(2); yy = np.arange(a.shape[0])[:, None]/k+y0; fond = ((clair > 232) & (sat < 14)) | (np.asarray(m) == 0)
    g = Image.new("L", (im.width+2, im.height+2), 255); g.paste(Image.fromarray((fond*255).astype(np.uint8)), (1, 1)); ImageDraw.floodfill(g, (0, 0), 128); f = np.asarray(g)[1:-1, 1:-1] == 128
    f = f | ((yy > 640) & (clair > 225) & (sat < 14)) | ((yy > 1090) & (clair > 150) & (sat < 13))
    im.putalpha(Image.fromarray(((~f)*255).astype(np.uint8)).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(.8)))
    im = im.resize((int(im.width*HP/im.height), HP), Image.LANCZOS); o = Image.new("RGBA", (im.width+60, HP+40)); ImageDraw.Draw(o).ellipse([45, HP-60, im.width+35, HP+18], fill=(0, 0, 0, 125)); o = o.filter(ImageFilter.GaussianBlur(14)); o.alpha_composite(im, (30, 0)); return o
def _pastille(n):
    A = Image.open(PLANCHE).convert("RGB"); k = A.width/1254; x0, y0, x1, y1 = [int(v*k) for v in TETES[n]]; w = min(x1-x0, y1-y0); c = A.crop((x0, y0, x0+w, y0+w)).resize((D, D), Image.LANCZOS)
    def rond(d, S=4): m = Image.new("L", (d*S, d*S), 0); ImageDraw.Draw(m).ellipse([0, 0, d*S-1, d*S-1], fill=255); return m.resize((d, d), Image.LANCZOS)
    o = Image.new("RGBA", (D+68, D+68)); o.paste((0, 0, 0, 120), (26, 32), rond(D+24)); o = o.filter(ImageFilter.GaussianBlur(10)); q = Image.new("RGBA", o.size)
    q.paste((255, 128, 20, 255), (22, 22), rond(D+24)); q.paste(c, (34, 34), rond(D)); o.alpha_composite(q); return o
IMAGES = {n: _pastille(n) for n in TETES}; IMAGES["pied"] = _pied()
def _elan(t): t = min(max(t, 0), 1); return 1+2.2*(t-1)**3+1.2*(t-1)**2       # arrive avec un léger rebond
def ajouter(im, roles, k, u, duree):
    r = roles[k]
    if not r: return
    lieu = lambda i: None if not 0 <= i < len(roles) or not roles[i] else "pied" if roles[i] == "pied" else "pastille"
    e = _elan(u/ENTREE) if lieu(k-1) != lieu(k) else 1
    if lieu(k+1) != lieu(k) and k+1 < len(roles): e = min(e, max((duree-u)/SORTIE, 0))
    if e <= .02: return
    p = IMAGES[r]
    if r == "pied": im.alpha_composite(p, (int(-p.width+(20+p.width)*min(e, 1.03)), H-BAS-HP)); return
    change = lieu(k-1) == lieu(k) and roles[k-1] != r and u < .3
    if change: p = Image.blend(IMAGES[roles[k-1]], p, u/.3)
    z = e*(1+.05*math.sin(math.pi*u/.3) if change else 1); w = max(2, int(p.width*z)); q = p if w == p.width else p.resize((w, w), Image.BICUBIC)
    c = p.width/2; x, y = XP-22+c-w/2, YP-22+c-w/2+3*math.sin(u*2.2)
    q = q.transform((w+2, w+2), Image.AFFINE, (1, 0, -(x-math.floor(x)), 0, 1, -(y-math.floor(y))), Image.BICUBIC); im.alpha_composite(q, (max(int(math.floor(x)), 0), int(math.floor(y))))
