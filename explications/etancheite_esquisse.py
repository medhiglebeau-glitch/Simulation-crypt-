"""Monte l'esquisse de la vidéo étanchéité (30 s, 1080x1920, 30 i/s, sans audio).
    python explications/etancheite_esquisse.py <dossier images> <sortie.mp4>
Demande Pillow, numpy et ffmpeg. Les textes et les durées sont dans PLANS.
"""
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
DOS, SORTIE = sys.argv[1], sys.argv[2]
ICI = os.path.dirname(os.path.abspath(__file__)); POL = os.path.join(ICI, "..", "polices", "Inter-ExtraBold.otf")
L, H, IPS = 1080, 1920, 30; BL, OR = (255, 255, 255), (255, 128, 20)
F = lambda t: ImageFont.truetype(POL, t)
def img(n, flou=0):
    i = Image.open(os.path.join(DOS, n+".png")).convert("RGB").resize((L, H), Image.LANCZOS)
    return i.filter(ImageFilter.GaussianBlur(flou)) if flou else i
def etiquettes(n):
    i = img(n); d = ImageDraw.Draw(i); f = F(40); pts = json.load(open(os.path.join(DOS, n+".json")))
    pos = {"Plaque": (60, 1500), "Colle": (330, 1580), "Carreau": (720, 1500), "Joint": (800, 1180), "Étanchéité": (60, 800)}
    for k, (x, y) in pts.items():
        w = d.textlength(k, font=f)+44; a, b = pos[k]; a = min(a, L-70-w); x, y = x*L, y*H
        d.line([(a+w/2, b+34), (x, y)], fill=(20, 24, 28), width=5); d.ellipse([x-10, y-10, x+10, y+10], fill=(20, 24, 28))
        d.rounded_rectangle([a, b, a+w, b+68], 16, fill=(255, 128, 20) if k == "Étanchéité" else (20, 24, 28)); d.text((a+22, b+34), k, font=f, fill=BL, anchor="lm")
    return i
def couper(d, txt, f):
    out, c = [], ""
    for m in txt.split():
        e = (c+" "+m).strip()
        if c and d.textlength(e, font=f) > L-140: out.append(c); c = m
        else: c = e
    return out+[c] if c else out
def calque(blanc, orange):
    """Texte blanc puis orange, sous les 150 px libres du haut, sur dégradé sombre."""
    y = np.linspace(1, 0, H); a = np.clip((y-.60)/.26, 0, 1); a = a*a*(3-2*a)*.66*255
    c = np.zeros((H, L, 4), np.uint8); c[..., 3] = a[:, None]; c = Image.fromarray(c); d = ImageDraw.Draw(c)
    for t in range(96, 59, -2):
        f = F(t); li = [(x, BL) for x in couper(d, blanc, f)]+[(x, OR) for x in couper(d, orange, f)]
        if len(li) <= 4: break
    o = Image.new("RGBA", (L, H)); q = ImageDraw.Draw(o)
    for i, (x, _) in enumerate(li): q.text((L/2, 174+i*t*1.16+4), x, font=f, fill=(0, 0, 0, 200), anchor="ma")
    c = Image.alpha_composite(c, o.filter(ImageFilter.GaussianBlur(8))); d = ImageDraw.Draw(c)
    for i, (x, col) in enumerate(li): d.text((L/2, 174+i*t*1.16), x, font=f, fill=col, anchor="ma")
    return c
#        début fin  image        arrivée de l'image    texte blanc               texte orange
PLANS = [
 (0,    2,    "fini~",      "coupe",   "Ta douche peut fuir", "sous un carrelage parfait"),
 (2,    5,    "plongee",    "coupe",   "Étanchéité :", "à quoi ça sert ?"),
 (5,    8,    "coupe_sans", "coupe",   "Carrelage et joints", "ne sont pas étanches"),
 (8,    11,   "coupe_avec", "fondu",   "Avec l'étanchéité,", "l'eau s'arrête là"),
 (11,   13,   "brut",       "coupe",   "Avant tout :", "un support propre et sec"),
 (13,   15.5, "primaire",   "rouleau", "Étape 1 :", "le primaire"),
 (15.5, 18.5, "bandes",     "fondu",   "Étape 2 :", "les bandes, angles et tuyaux"),
 (18.5, 21,   "couche1",    "rouleau", "Étape 3 :", "la 1re couche"),
 (21,   24,   "couche2",    "rouleau", "Étape 4 :", "une fois sec, la 2e couche"),
 (24,   27.5, "fini",       "rouleau", "Et seulement là,", "on carrelle"),
 (27.5, 30,   "fini",       "coupe",   "Prochaine étape :", "la pose"),
]
def fond(n):
    if n == "plongee": return None
    if n.endswith("~"): return img(n[:-1], 26)
    return etiquettes(n) if n.startswith("coupe") else img(n)
FONDS = [fond(p[2]) for p in PLANS]; TXT = [calque(p[4], p[5]) for p in PLANS]
YY = np.arange(H)[:, None]/H
ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(IPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", SORTIE], stdin=subprocess.PIPE)
for n in range(int(PLANS[-1][1]*IPS)):
    t = n/IPS; k = next(i for i, p in enumerate(PLANS) if p[0] <= t < p[1]); p = PLANS[k]; u = t-p[0]
    im = FONDS[k] or img(f"plongee_{min(int(round(u*IPS))+1, 90):03d}")
    if p[3] == "fondu" and u < .4: im = Image.blend(FONDS[k-1], im, u/.4)
    if p[3] == "rouleau" and u < 1.1:       # l'application monte du bas vers le haut
        s = u/1.1; s = 1.12*s*s*(3-2*s)-.06
        m = np.broadcast_to(np.clip((YY-(1-s))/.05+.5, 0, 1)*255, (H, L)).astype(np.uint8)
        im = Image.composite(im, FONDS[k-1], Image.fromarray(m))
    im = im.convert("RGBA"); im.alpha_composite(TXT[k]); ff.stdin.write(im.convert("RGB").tobytes())
ff.stdin.close(); sys.exit(ff.wait())
