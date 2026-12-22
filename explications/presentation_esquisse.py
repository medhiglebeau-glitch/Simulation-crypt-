"""Monte l'esquisse de la vidéo de présentation (1080x1920, 30 i/s, sans audio).
    python explications/presentation_esquisse.py <dossier images finies> <dossier plongée> <sortie.mp4>
Textes, ordre et durées : tableau PLANS.
"""
import os, subprocess, sys
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
FINI, PLONGEE, SORTIE = sys.argv[1:4]
sys.argv[1:] = [FINI, SORTIE]
from etancheite_esquisse import calque, F, L, H, IPS, ICI
AP = os.path.join(ICI, "..", "apercus")
CH = {"salon": "4-salon", "cuisine": "5-cuisine", "entree": "6-entree", "garage": "7-garage", "terrasse": "8-terrasse"}
ETAPES = ["Dépose", "Ragréage", "Étanchéité", "Pose", "Joints"]
# durée (s), image (~ = floue), arrivée en fondu (s), texte blanc, texte orange
PLANS = [
 (1.4, "salon_fini~",   0,   "Voilà", "où on va"),
 (1.3, "cuisine_fini~", .3,  "Voilà", "où on va"),
 (1.3, "sdb_fini~",     .3,  "Voilà", "où on va"),
 (3.5, "toit",          0,   "Et voilà", "d'où on part"),
 (3,   "haut_brut",        .4,  "Ma maison 3D", "à rénover"),
 (2.8, "sdb_brut",      .35, "Salle de bain :", "tout est à carreler"),
 (2.8, "salon",         .35, "Salon :", "chape brute"),
 (2.8, "cuisine",       .35, "Cuisine :", "l'ancien sol saute"),
 (2.2, "entree",        .35, "Entrée :", "sol à reprendre"),
 (2.2, "garage",        .35, "Garage :", "dalle béton"),
 (2.2, "terrasse",      .35, "Terrasse :", "dalle nue"),
 (6,   "haut_brut",        .4,  "Une étape", "par vidéo"),
 (4.5, "haut_fini~",    .6,  "Suis le chantier", "jusqu'au résultat"),
]
def ouvrir(n):
    flou = n.endswith("~"); n = n.rstrip("~")
    i = Image.open(os.path.join(AP, CH[n]+".png") if n in CH else os.path.join(FINI, n+".png")).convert("RGB").resize((L, H), Image.LANCZOS)
    return i.filter(ImageFilter.GaussianBlur(24 if "haut" not in n else 17)) if flou else i
def zoom(im, z): return im.transform((L, H), Image.AFFINE, (1/z, 0, (L-L/z)/2, 0, 1/z, (H-H/z)*.6), Image.BICUBIC)
DEB = np.cumsum([0]+[p[0] for p in PLANS]); TOTAL = int(round(DEB[-1]*IPS))
if __name__ == "__main__": FONDS = {p[1]: ouvrir(p[1]) for p in PLANS if p[1] != "toit"}; TXT = [calque(p[3], p[4]) for p in PLANS]
def vue(k, u):
    d, n = PLANS[k][:2]
    if n == "toit":                         # le toit se soulève : images 1 à 38, ralenties
        x = 1+min(u/d, 1)*37; i = int(x); a, b = (Image.open(os.path.join(PLONGEE, f"plongee_{min(j, 38):03d}.png")).convert("RGB").resize((L, H), Image.BICUBIC) for j in (i, i+1)); return Image.blend(a, b, x-i)
    return zoom(FONDS[n], 1.01+.016*u)
def pastilles(im, u):
    d = ImageDraw.Draw(im); f = F(50); h = 92; y0 = 1050
    for i, e in enumerate(ETAPES):
        a = min(max((u-.7-i*.65)/.3, 0), 1)
        if not a: continue
        x = int(110-60*(1-a)**2); y = y0+i*(h+22); c = Image.new("RGBA", (620, h), (0, 0, 0, 0)); q = ImageDraw.Draw(c)
        q.rounded_rectangle([0, 0, 619, h-1], 24, fill=(20, 24, 28, 235)); q.rounded_rectangle([0, 0, h, h-1], 24, fill=(255, 128, 20, 255))
        q.text((h/2, h/2), str(i+1), font=f, fill="white", anchor="mm"); q.text((h+28, h/2), e, font=f, fill="white", anchor="lm")
        c.putalpha(c.getchannel("A").point(lambda v: int(v*a))); im.alpha_composite(c, (x, y))
def image(n):
    t = n/IPS; k = int(np.searchsorted(DEB, t+1e-6, side="right")-1); u = t-DEB[k]; f = PLANS[k][2]; im = vue(k, u)
    if f and u < f: im = Image.blend(vue(k-1, PLANS[k-1][0]+u), im, u/f)
    im = im.convert("RGBA"); im.alpha_composite(TXT[k])
    if PLANS[k][3] == "Une étape": pastilles(im, u)
    return im.convert("RGB").tobytes()
if __name__ == "__main__":
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(IPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", SORTIE], stdin=subprocess.PIPE)
    with Pool(max(1, os.cpu_count()-1)) as pool:
        for b in pool.imap(image, range(TOTAL), chunksize=4): ff.stdin.write(b)
    ff.stdin.close(); sys.exit(ff.wait())
