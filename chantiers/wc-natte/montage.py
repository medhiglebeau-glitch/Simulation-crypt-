"""Monte la vidéo « du bois au carrelage » (1080x1920, 30 i/s, sans audio).
    python montage.py <dossier images 3D> <dossier plongée de la maison> <sortie.mp4>
"""
import os, subprocess, sys
from multiprocessing import Pool
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
DOS, MAISON, SORTIE = sys.argv[1:4]; ICI_ = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(1, os.path.join(ICI_, "..", "..", "explications"))
import personnage, deroule as dr
from commun import W, H as HP_, projeter, X0, X1
from composer import PHOTO, BASE, composer
L, H, IPS = 1080, 1920, 30; BL, OR = (255, 255, 255), (255, 128, 20); F = lambda t: ImageFont.truetype(os.path.join(ICI_, "..", "..", "polices", "Inter-ExtraBold.otf"), t)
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
# durée (s), source, texte blanc, texte orange, personnage. Source : p1..p3 photo, A/B animation à partir de cet instant.
PLANS = [
 (2.5, "flou",       "Du carrelage",     "sur un sol en bois ?",      None),
 (3,   "maison",     "On entre dans",    "les toilettes",             None),
 (3.5, "p0",         "Le départ :",      "un sol en bois brut",       "pense"),
 (7.8, ("A", 0),     "Étape 1 :",        "la colle blanche",          "sourire"),
 (7.7, ("A", 7.8),   "Étape 2 :",        "la natte d'étanchéité",     "sourire"),
 (3.7, ("A", 15.5),  "On maroufle",      "pour chasser l'air",        "sourire"),
 (3,   "p1",         "En vrai :",        "la natte est posée",        "sourire"),
 (3.3, ("B", 0),     "Étape 3 :",        "la colle grise",            "sourire"),
 (dr.FIN_B-3.3, ("B", 3.3), "Étape 4 :", "le carrelage, rang par rang", "sourire"),
 (4.7, ("C", 0),     "Étape 5 :",        "les joints",                "sourire"),
 (dr.FIN_C-4.7, ("C", 4.7), "On nettoie", "à l'éponge",              "sourire"),
 (3,   "p2",         "En vrai :",        "posé et jointé",           "sourire"),
 (6,   "avantapres", "Le résultat :",    "avant / après",             None),
 (3,   "p2",         "Du carrelage",     "sur un sol en bois !",     "clin"),
]
ROLES = [p[4] for p in PLANS]; DEB = np.cumsum([0]+[p[0] for p in PLANS]); TOTAL = round(DEB[-1]*IPS); doux = lambda x: (lambda u: u*u*(3-2*u))(min(max(x, 0), 1))
# recalage d'une photo sur l'autre (coins du coffrage + bas des murs)
COINS = [[(360, 618), (652, 616), (433, 1032), (664, 1037)], [(337, 545), (657, 537), (444, 992), (690, 990)], [(320, 528), (645, 527), (421, 988), (670, 985)]]
PTS = [np.r_[np.array(c)*1.008, projeter(i, [(X0, .5, 0), (X1, .5, 0), (X0, 0, 0), (X1, 0, 0)])] for i, c in enumerate(COINS)]
CX = [95, 135, 125]; LV = HP_*L/H                # bord gauche du cadre vertical dans chaque photo
def affine(a, b): return np.linalg.lstsq(np.c_[a, np.ones(len(a))], b, rcond=None)[0].T          # 2x3 : a -> b
def cadrer(im, i, z=1., vers=None, s=0.):
    """Cadre vertical dans la photo i, zoom z ; s (0..1) déforme peu à peu vers le point de vue de la photo `vers`."""
    w = LV/z; h = HP_/z; j = i if vers is None else vers; x0 = CX[i]*(1-s)+CX[j]*s+(LV-w)/2; y0 = (HP_-h)*.6; A = np.array([[w/L, 0, x0], [0, h/H, y0], [0, 0, 1]])
    if s > 0: A = np.r_[affine(PTS[i]*(1-s)+PTS[j]*s, PTS[i]), [[0, 0, 1]]]@A
    m = 160; q = marge(im, m); A[0, 2] += m; A[1, 2] += m; return q.transform((L, H), Image.AFFINE, tuple(A[:2].ravel()), Image.BICUBIC)
def marge(im, m): return Image.fromarray(np.pad(np.asarray(im), ((m, m), (m, m), (0, 0)), "reflect"))
SUR = {"A": 0, "B": 1, "C": 1}; FINS = {"A": dr.FIN_A, "B": dr.FIN_B, "C": dr.FIN_C}      # photo qui porte chaque séquence, fin
PAS = 1 if os.path.exists(f"{DOS}/A_0001.png") else 2
def anim(s, t): n = int(t*IPS+.5); n = min(n-n % PAS, int(FINS[s]*IPS)//PAS*PAS); n = dr.image_utile(s, n); return composer(SUR[s], f"{DOS}/{s}_{n:04d}.png")
def zoom(im, z): w, h = L/z, H/z; return im.transform((L, H), Image.AFFINE, (1/z, 0, (L-w)/2, 0, 1/z, (H-h)/2), Image.BICUBIC)
def maison(u): return Image.open(f"{MAISON}/plongee_{min(int(u*IPS)+1, 85):03d}.png").convert("RGB").resize((L, H), Image.LANCZOS)
TR = .8
if __name__ == "__main__": TXT = [calque(p[2], p[3]) for p in PLANS]; FLOU = cadrer(PHOTO[2], 2).filter(ImageFilter.GaussianBlur(26))
def fond(k, u):
    src, duree = PLANS[k][1], PLANS[k][0]
    if src == "flou": return zoom(FLOU, 1+.03*u)
    if src == "maison":
        im = maison(u*.86); f = duree-.45
        return im if u < f else Image.blend(zoom(im, 1+.8*(u-f)/.45), cadrer(PHOTO[0], 0, 1.30-.12*doux((u-f)/.45)), doux((u-f)/.45))
    if src == "p0": return cadrer(PHOTO[0], 0, 1+.18*(1-doux(u/1.2)))
    if src in ("p1", "p2") and k < len(PLANS)-1:                    # l'animation se fond dans la vraie photo, au même point de vue
        i = int(src[1]); s, a = ("A", dr.FIN_A) if i == 1 else ("C", dr.FIN_C); e = doux(u/TR); fin = duree-.5
        if e < 1: return Image.blend(cadrer(anim(s, a), i-1, 1, i, e), cadrer(PHOTO[i], i, 1, i-1, 1-e), e)
        return Image.blend(PH[1], cadrer(BASE[1], 1), doux((u-fin)/.4)) if i == 1 and u > fin else cadrer(PHOTO[i], i)
    if src == "p2": return cadrer(PHOTO[2], 2, 1+.05*doux(u/duree))
    if src == "avantapres":
        im = cadrer(PHOTO[2], 2); x = int(L*(1-.94*doux((u-.4)/1.7)+.94*doux((u-3.2)/1.9))); av = cadrer(PHOTO[0], 0, 1, 2, 1.); im.paste(av.crop((x, 0, L, H)), (x, 0)); d = ImageDraw.Draw(im)
        if x < L-4:
            d.rectangle([x-5, 0, x+5, H], fill=OR); d.ellipse([x-38, 1010, x+38, 1086], fill=OR); [d.polygon([(x+s*24, 1048), (x+s*10, 1034), (x+s*10, 1062)], fill=BL) for s in (-1, 1)]
            for t, cx in (("Après", x-150), ("Avant", x+150)):
                if 80 < cx < L-80: d.rounded_rectangle([cx-95, 1500, cx+95, 1580], 18, fill=(20, 24, 28)); d.text((cx, 1540), t, font=F(48), fill=OR if t == "Après" else BL, anchor="mm")
        return im
    return cadrer(anim(src[0], src[1]+u), SUR[src[0]])
if __name__ == "__main__": PH = {1: cadrer(PHOTO[1], 1)}
def image(n):
    t = n/IPS; k = int(np.searchsorted(DEB, t+1e-6, side="right")-1); u = t-DEB[k]; im = fond(k, u).convert("RGBA"); im.alpha_composite(TXT[k]); personnage.ajouter(im, ROLES, k, u, PLANS[k][0]); return im.convert("RGB").tobytes()
if __name__ == "__main__":
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(IPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:v", "libx264", "-preset", *(("medium", "-crf", "16") if os.environ.get("FINAL") else ("veryfast", "-crf", "20")), "-pix_fmt", "yuv420p", "-movflags", "+faststart", SORTIE], stdin=subprocess.PIPE)
    choix = [int(float(x)*IPS) for x in os.environ["TEST"].split(",")] if "TEST" in os.environ else range(TOTAL)
    with Pool(max(1, os.cpu_count()-1)) as pool:
        for b in pool.imap(image, choix, chunksize=2): ff.stdin.write(b)
    ff.stdin.close(); sys.exit(ff.wait())
