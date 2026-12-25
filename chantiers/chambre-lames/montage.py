"""Monte la vidéo de la chambre : ragréage puis carrelage imitation bois (1080x1920, 30 i/s, sans audio).
    python montage.py <dossier outils 3D> <dossier plongée de la maison> <sortie.mp4>      (TEST=1,3.5 : instants ; FINAL=1 : pleine qualité)
"""
import os, subprocess, sys
from multiprocessing import Pool
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFilter, ImageFont
DOS, MAISON, SORTIE = sys.argv[1:4]; ICI_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(1, os.path.join(ICI_, "..", "..", "explications"))
import personnage, deroule as dr, animation as an
from commun import *
IPS = 30; BL, OR = (255, 255, 255), (255, 128, 20); F = lambda t: ImageFont.truetype(os.path.join(ICI_, "..", "..", "polices", "Inter-ExtraBold.otf"), t)
def calque(blanc, orange, voile=.62):
    y = np.linspace(1, 0, H); a = np.clip((y-.60)/.26, 0, 1); a = a*a*(3-2*a)*voile*255; c = np.zeros((H, L, 4), np.uint8); c[..., 3] = a[:, None]; c = Image.fromarray(c); d = ImageDraw.Draw(c)
    def couper(x, f):
        o, c_ = [], ""
        for m in x.split():
            e = (c_+" "+m).strip()
            if c_ and d.textlength(e, font=f) > L-140: o.append(c_); c_ = m
            else: c_ = e
        return o+[c_]
    f = F(96); li = [(x, BL) for x in couper(blanc, f)]+[(x, OR) for x in couper(orange, f)]; o = Image.new("RGBA", (L, H)); q = ImageDraw.Draw(o)
    for i, (x, _) in enumerate(li): q.text((L/2, 178+i*111), x, font=f, fill=(0, 0, 0, 200), anchor="ma")
    c = Image.alpha_composite(c, o.filter(ImageFilter.GaussianBlur(8))); d = ImageDraw.Draw(c)
    for i, (x, col) in enumerate(li): d.text((L/2, 174+i*111), x, font=f, fill=col, anchor="ma")
    return c
# durée (s), source, texte blanc, texte orange, personnage
PLANS = [
 (2.5, "flou",       "Un effet parquet…", "en carrelage ?",          None),
 (3,   "maison",     "On entre dans",     "la chambre",              None),
 (3.5, "p0",         "Le départ :",       "un sol abîmé",            "pense"),
 (dr.FIN_A, ("A", 0), "Étape 1 :",        "le ragréage",             "sourire"),
 (3,   "p1",         "En vrai :",         "le sol est bien lisse",   "sourire"),
 (3.4, ("B", 0),     "Étape 2 :",         "la colle",                "sourire"),
 (12.1, ("B", 3.4),  "Étape 3 :",         "on pose les lames",       "sourire"),
 (3.8, ("B", 15.5),  "Étape 4 :",         "les plinthes",            "sourire"),
 (4.5, ("B", 19.3),  "Étape 5 :",         "les joints",              "sourire"),
 (dr.FIN_B-23.8, ("B", 23.8), "On nettoie", "à l'éponge",            "sourire"),
 (3.2, "p2",         "En vrai :",         "posé et jointé",          "sourire"),
 (6,   "avantapres", "Le résultat :",     "avant / après",           None),
 (3,   "p2",         "Un effet parquet",  "100 % carrelage",         "clin"),
]
ROLES = [p[4] for p in PLANS]; DEB = np.cumsum([0]+[p[0] for p in PLANS]); TOTAL = round(DEB[-1]*IPS); doux = an.doux
# d'une photo à l'autre : recalage sur les prises, les angles du mur du fond et le sol
def reperes(i):
    f = PRISES[i]; s = [projeter(i, p) for p in ((XG, 0, 0), (XD, 0, 0), (XG, -1.6, 0), (XD, -1.6, 0))]; return np.array(s+[((x-GAUCHE[i])*ECH[i], y*ECH[i]) for x, y in f])
from calibrer import PR; PRISES = [p[:2] for p in PR]
PTS = [reperes(i) for i in range(3)]
def homo(a, b): return cv2.findHomography(np.float32(a), np.float32(b), 0)[0]
def passer(im, i, j, e):             # image i déformée d'une fraction e vers le point de vue j
    return im if e <= 0 else cv2.warpPerspective(im, homo(PTS[i], PTS[i]*(1-e)+PTS[j]*e), (L, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
def fondu(a, i, b, j, e):            # a (vue i) devient b (vue j) ; là où l'une n'a pas d'image, l'autre la remplace
    def vue(im, x, y, f): m = np.zeros((H, L), np.float32); m[3:-3, 3:-3] = 1; m = cv2.warpPerspective(m, homo(PTS[x], PTS[x]*(1-f)+PTS[y]*f), (L, H)) if f > 0 else np.ones((H, L), np.float32); m = np.pad(m, 60, mode="edge"); return passer(im, x, y, f).astype(np.float32), np.clip(cv2.blur(cv2.erode(m, np.ones((61, 61))), (61, 61)), 0, 1)[60:-60, 60:-60]
    (a, ma), (b, mb) = vue(a, i, j, e), vue(b, j, i, 1-e); wa, wb = (1-e)*ma+1e-4, e*mb+1e-4; w = (wb/(wa+wb))[..., None]; return np.clip(a*(1-w)+b*w, 0, 255).astype(np.uint8)
def zoom(im, z, cy=.6): return cv2.warpAffine(im, np.array([[z, 0, (1-z)*L/2], [0, z, (1-z)*H*cy]]), (L, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
melange = lambda a, b, e: cv2.addWeighted(a, 1-e, b, e, 0)
def maison(u): return cv2.resize(cv2.imread(f"{MAISON}/plongee_{min(int(u*IPS), NP-1)+N0:03d}.png"), (L, H), interpolation=cv2.INTER_LANCZOS4)
if __name__ == "__main__":
    lst = sorted(int(f[8:11]) for f in os.listdir(MAISON) if f.startswith("plongee_") and f.endswith(".png")); N0, NP = lst[0], len(lst)
    an.S = an.preparer(); PH = [np.clip(p, 0, 255).astype(np.uint8) for p in an.S.photo]; TXT = [calque(p[2], p[3]) for p in PLANS]; FLOU = cv2.GaussianBlur(PH[2], (0, 0), 26)
AV = {}
def avant():                         # le départ vu depuis le point de vue de la photo finale
    if 0 not in AV: A = np.array([[ECH[0], 0, -GAUCHE[0]*ECH[0]], [0, ECH[0], 0], [0, 0, 1.]]); AV[0] = cv2.warpPerspective(photo(0), homo(PTS[0], PTS[2])@A, (L, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REFLECT_101)
    return AV[0]
TR = .8
def fond(k, u):
    duree, src = PLANS[k][:2]
    if src == "flou": return zoom(FLOU, 1+.03*u)
    if src == "maison":
        im = maison(u*.86); e = doux((u-duree+.45)/.45); return im if e <= 0 else melange(zoom(im, 1+.8*e, .5), zoom(PH[0], 1.30-.12*e), e)
    if src == "p0": return zoom(PH[0], 1+.18*(1-doux(u/1.2)))
    if src == "p1":
        e = doux(u/TR); return PH[1] if e >= 1 else fondu(an.image_a(dr.FIN_A, DOS), 0, PH[1], 1, e)
    if src == "p2" and k < len(PLANS)-1:
        e = doux(u/TR); return PH[2] if e >= 1 else fondu(an.image_b(dr.FIN_B, DOS), 1, PH[2], 2, e)
    if src == "p2": return zoom(PH[2], 1+.05*doux(u/duree))
    if src == "avantapres":
        im = PH[2].copy(); x = int(L*(1-.94*doux((u-.4)/1.7)+.94*doux((u-3.2)/1.9))); im[:, x:] = avant()[:, x:]; im = Image.fromarray(im[..., ::-1]); d = ImageDraw.Draw(im)
        if x < L-4:
            d.rectangle([x-5, 0, x+5, H], fill=OR); d.ellipse([x-38, 1010, x+38, 1086], fill=OR); [d.polygon([(x+s*24, 1048), (x+s*10, 1034), (x+s*10, 1062)], fill=BL) for s in (-1, 1)]
            for t, cx in (("Après", x-150), ("Avant", x+150)):
                if 80 < cx < L-80: d.rounded_rectangle([cx-95, 1500, cx+95, 1580], 18, fill=(20, 24, 28)); d.text((cx, 1540), t, font=F(48), fill=OR if t == "Après" else BL, anchor="mm")
        return np.asarray(im)[..., ::-1]
    return (an.image_a if src[0] == "A" else an.image_b)(src[1]+u, DOS)
def image(n):
    t = n/IPS; k = int(np.searchsorted(DEB, t+1e-6, side="right")-1); u = t-DEB[k]; im = Image.fromarray(np.ascontiguousarray(fond(k, u)[..., ::-1])).convert("RGBA"); im.alpha_composite(TXT[k]); personnage.ajouter(im, ROLES, k, u, PLANS[k][0]); return im.convert("RGB").tobytes()
if __name__ == "__main__":
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(IPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:v", "libx264", "-preset", *(("medium", "-crf", "16") if os.environ.get("FINAL") else ("veryfast", "-crf", "20")), "-pix_fmt", "yuv420p", "-movflags", "+faststart", SORTIE], stdin=subprocess.PIPE)
    choix = [int(float(x)*IPS) for x in os.environ["TEST"].split(",")] if "TEST" in os.environ else range(TOTAL)
    with Pool(max(1, os.cpu_count()-1)) as pool:
        for b in pool.imap(image, choix, chunksize=2): ff.stdin.write(b)
    ff.stdin.close(); sys.exit(ff.wait())
