"""Monte l'esquisse de la vidéo étanchéité (1080x1920, 30 i/s, sans audio).
    python explications/etancheite_esquisse.py <dossier images> <sortie.mp4>
Demande Pillow, numpy et ffmpeg. Les textes et les durées sont dans PLANS.
"""
import json, math, os, subprocess, sys
from multiprocessing import Pool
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
    pts["Plaque"][1] = 1190/H      # visible au-dessus de la pastille du personnage
    pos = {"Plaque": (60, 1230), "Colle": (420, 1590), "Carreau": (720, 1500), "Joint": (800, 1180), "Étanchéité": (60, 800)}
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
def calque(blanc, orange, voile=.66):
    """Texte blanc puis orange, sous les 150 px libres du haut, sur dégradé sombre."""
    y = np.linspace(1, 0, H); a = np.clip((y-.60)/.26, 0, 1); a = a*a*(3-2*a)*voile*255
    c = np.zeros((H, L, 4), np.uint8); c[..., 3] = a[:, None]; c = Image.fromarray(c); d = ImageDraw.Draw(c)
    for t in range(96, 59, -2):
        f = F(t); li = [(x, BL) for x in couper(d, blanc, f)]+[(x, OR) for x in couper(d, orange, f)]
        if len(li) <= 4: break
    o = Image.new("RGBA", (L, H)); q = ImageDraw.Draw(o)
    for i, (x, _) in enumerate(li): q.text((L/2, 174+i*t*1.16+4), x, font=f, fill=(0, 0, 0, 200), anchor="ma")
    c = Image.alpha_composite(c, o.filter(ImageFilter.GaussianBlur(8))); d = ImageDraw.Draw(c)
    for i, (x, col) in enumerate(li): d.text((L/2, 174+i*t*1.16), x, font=f, fill=col, anchor="ma")
    return c

# ------------------------------------------------------------------ la pose, vue par la caméra
# Même caméra que Cam_Etancheite dans etancheite_images.py : on retrouve, pour chaque
# pixel, l'endroit du mur ou du sol, donc le moment où le rouleau y passe.
OEIL = np.array([7.85, 5.35, 1.5]); _d = np.array([6.3, 8.0, 1.12])-OEIL; AV = _d/np.linalg.norm(_d)
DR = np.cross(AV, [0, 0, 1]); DR /= np.linalg.norm(DR); HA = np.cross(DR, AV); FOC = 22/36*H
XO, YN, YS, XE, ZH, LR = 5.752, 8.308, 6.62, 7.0, 2.5, .25          # douche ; LR = largeur du rouleau
def ecran(p):
    q = np.asarray(p, float)-OEIL; z = q@AV; return L/2+FOC*(q@DR)/z, H/2-FOC*(q@HA)/z, FOC/z      # x, y, pixels par mètre
_x, _y = np.meshgrid(np.arange(L)+.5, np.arange(H)+.5)
RAY = AV[None, None]+((_x-L/2)/FOC)[..., None]*DR+((H/2-_y)/FOC)[..., None]*HA
def touche(axe, val):
    with np.errstate(divide="ignore", invalid="ignore"): t = (val-OEIL[axe])/RAY[..., axe]
    return OEIL+RAY*np.where(t > 0, t, np.nan)[..., None]
_n, _o, _s = touche(1, YN), touche(0, XO), touche(2, -.01)
with np.errstate(invalid="ignore"):
    NORD = (_n[..., 0] >= XO) & (_n[..., 0] <= XE) & (_n[..., 2] >= -.01) & (_n[..., 2] <= ZH)
    OUEST = (_o[..., 1] >= YS) & (_o[..., 1] <= YN) & (_o[..., 2] >= -.01) & (_o[..., 2] <= ZH) & ~NORD
    SOL = (_s[..., 0] >= XO) & (_s[..., 0] <= XE) & (_s[..., 1] >= YS) & (_s[..., 1] <= YN) & ~NORD & ~OUEST
# (début, fin, nb de bandes) : mur du fond de droite à gauche, mur de gauche en revenant, puis le sol en reculant
PARTS = {"N": (0, .36, math.ceil((XE-XO)/LR)), "O": (.36, .80, math.ceil((YN-YS)/LR)), "S": (.80, 1, math.ceil((YN-YS)/LR))}
def ordre_rouleau():
    T = np.full((H, L), np.nan, np.float32)
    for k, m, a, b in (("N", NORD, XE-_n[..., 0], _n[..., 2]/ZH), ("O", OUEST, YN-_o[..., 1], _o[..., 2]/ZH), ("S", SOL, YN-_s[..., 1], (_s[..., 0]-XO)/(XE-XO))):
        t0, t1, n = PARTS[k]; i = np.floor(a[m]/LR); v = np.clip(b[m], 0, 1); T[m] = t0+(t1-t0)*(i+np.where(i % 2, v, 1-v))/n
    return T
def ordre_bandes():
    T = np.full((H, L), np.nan, np.float32); w = .078
    for m, h, z, bord in ((NORD, _n[..., 0]-XO, _n[..., 2], XE-XO), (OUEST, YN-_o[..., 1], _o[..., 2], YN-YS)):
        a, zz = h[m], z[m]
        T[m] = np.select([a < w, zz < w, a > bord-w], [.34*(1-zz/ZH), .36+.2*a/bord, .58+.2*(1-zz/ZH)], np.where(zz > 1.6, .84, .95))
    T[SOL] = .36+.2*(YN-_s[..., 1][SOL])/(YN-YS); return T
ORDRES = {"rouleau": ordre_rouleau(), "bandes": ordre_bandes()}
def masque(ordre, p, doux):
    T = ORDRES[ordre]; m = np.clip((p*(1+doux)-T)/doux, 0, 1); m = np.where(np.isnan(T), p, m)     # hors douche : la lumière change peu à peu
    return Image.fromarray((m*255).astype(np.uint8))
def dessiner_rouleau(im, p, coul):
    k = next((k for k in "NOS" if PARTS[k][0] <= p < PARTS[k][1]), None)
    if not k: return
    t0, t1, n = PARTS[k]; q = (p-t0)/(t1-t0)*n; i = int(q); v = q-i; v = v if i % 2 else 1-v; a = (i+.5)*LR
    c, larg, nor, bas = {"N": ([XE-a, YN, v*ZH], [1, 0, 0], [0, -1, 0], [0, 0, -1]), "O": ([XO, YN-a, v*ZH], [0, 1, 0], [1, 0, 0], [0, 0, -1]), "S": ([XO+v*(XE-XO), YN-a, 0], [0, 1, 0], [0, 0, 1], [.35, -1, .5])}[k]
    c, larg, nor, bas = (np.array(x, float) for x in (c, larg, nor, bas)); c = c+nor*.035
    A, B = c-larg*.12, c+larg*.12; g = lambda P: ecran(P)[:2]; e = ecran(c)[2]
    calq = Image.new("RGBA", (L, H)); d = ImageDraw.Draw(calq)
    def trait(P, Q, ep, col): d.line([g(P), g(Q)], fill=col, width=max(2, int(ep*e))); [d.ellipse([x-ep*e/2, y-ep*e/2, x+ep*e/2, y+ep*e/2], fill=col) for x, y in (g(P), g(Q))]
    cote = B if k != "S" else A; ext = cote+larg*(.03 if k != "S" else -.03); m1 = ext+nor*.05+bas*.10; m2 = c+nor*.06+bas*.14; m3 = c+nor*.09+bas*.22; m4 = c+nor*.14+bas*.36
    for P, Q in ((cote, ext), (ext, m1), (m1, m2), (m2, m3)): trait(P, Q, .010, (150, 154, 158, 255))
    trait(m3, m4, .034, (240, 120, 24, 255))
    f = tuple(int(x*.72) for x in coul); trait(A, B, .068, (*f, 255)); trait(A+nor*.012, B+nor*.012, .046, (*coul, 255))
    omb = Image.new("RGBA", (L, H), (0, 0, 0, 0)); omb.putalpha(calq.getchannel("A").point(lambda x: x*.35)); omb = omb.filter(ImageFilter.GaussianBlur(9))
    im.paste(Image.new("RGB", (L, H)), (10, 16), omb.getchannel("A")); im.paste(calq, (0, 0), calq)

# ------------------------------------------------------------------ déroulé
# durée (s), image, arrivée, durée de l'arrivée (s), texte blanc, texte orange
PLANS = [
 (3,   "fini~",      "coupe",   0,   "Ta douche peut fuir", "sous un carrelage parfait"),
 (4,   "plongee",    "coupe",   0,   "L'étanchéité :", "pourquoi c'est si important ?"),
 (6,   "coupe_sans", "eau",     3.6, "À chaque douche,", "l'eau passe par les joints"),
 (4,   "coupe_sans", "suite",   0,   "Derrière, le mur", "boit cette eau"),
 (5,   "degats",     "fondu",   .5,  "Résultat : moisissures", "et carreaux qui tombent"),
 (4,   "entree_tache", "fondu", .5,  "Et de l'autre côté", "du mur, ça traverse"),
 (4,   "degats",     "fondu",   .5,  "Pour réparer,", "il faut tout casser"),
 (6,   "coupe_avec", "eau",     3.6, "Étanchéité =", "une barrière sous le carrelage"),
 (4,   "coupe_avec", "suite",   0,   "Le carrelage décore,", "l'étanchéité protège"),
 (3,   "avant",      "coupe",   0,   "Ici, l'ancienne", "salle de bain saute"),
 (3,   "brut",       "fondu",   .8,   "On part d'un support", "propre et sec"),
 (8,   "primaire",   "rouleau", 6.8, "Étape 1 :", "le primaire"),
 (8,   "bandes",     "bandes",  6.4, "Étape 2 :", "les bandes, angles et tuyaux"),
 (12,  "couche1",    "rouleau", 10.6, "Étape 3 :", "la 1re couche"),
 (11,  "couche2",    "rouleau", 9.6, "Étape 4 :", "2e couche, une fois sec"),
 (4,   "couche2",    "suite",   0,   "Prochaine étape :", "la pose du carrelage"),
]
# le personnage, plan par plan (voir personnage.py)
ROLES = [None, None, "pense", "pense", "pense", "pense", "pense", "sourire", "sourire", "pense", "pied", "sourire", "sourire", "sourire", "sourire", "clin"]
PEINTURE = {"primaire": (222, 178, 164), "couche1": (150, 190, 205), "couche2": (62, 132, 172)}
AVEC = not os.environ.get("SANS_PERSONNAGE")
if AVEC: import personnage; assert len(ROLES) == len(PLANS)
ZOOM = {"degats", "entree_tache"}
def fond(n):
    if n == "plongee": return None
    if n.endswith("~"): return img(n[:-1], 26)
    return etiquettes(n) if n.startswith("coupe") else img(n)
def avec_etiquettes_seches(n):      # le mur avant l'arrivée de l'eau, mêmes étiquettes
    import shutil; shutil.copy(os.path.join(DOS, n+".json"), os.path.join(DOS, n+"_sec.json")); return etiquettes(n+"_sec")
DEB = np.cumsum([0]+[p[0] for p in PLANS]); TOTAL = int(DEB[-1]*IPS)
YY, XX = np.arange(H)[:, None]/H, np.arange(L)[None]/L
if __name__ == "__main__":
    FONDS = [fond(p[1]) for p in PLANS]; TXT = [calque(p[4], p[5]) for p in PLANS]
    SECS = {n: avec_etiquettes_seches(n) for n in ("coupe_sans", "coupe_avec")}
def zoom(im, z):
    w, h = L/z, H/z; return im.transform((L, H), Image.AFFINE, (1/z, 0, (L-w)/2, 0, 1/z, (H-h)*.62), Image.BICUBIC)
def image(n):
    t = n/IPS; k = int(np.searchsorted(DEB, t+1e-6, side="right")-1); duree, nom, mode, dm, _, _ = PLANS[k]; u = t-DEB[k]
    im = FONDS[k] if FONDS[k] else img(f"plongee_{min(int(round(u*IPS))+1, 90):03d}")
    vue = lambda i, u_: zoom(FONDS[i], 1.02+.012*u_) if PLANS[i][1] in ZOOM else FONDS[i]
    if nom in ZOOM: im = vue(k, u)
    p = min(u/dm, 1) if dm else 1
    if mode == "fondu" and p < 1: im = Image.blend(vue(k-1, PLANS[k-1][0]+u), im, p)
    elif mode == "eau" and p < 1:
        o = ((1-XX)*1.0+YY*.35); o = (o-.25)/.95; m = np.clip((p*1.1-o)/.06, 0, 1); im = Image.composite(im, SECS[nom], Image.fromarray((np.broadcast_to(m, (H, L))*255).astype(np.uint8)))
    elif mode in ORDRES and p < 1:
        im = Image.composite(im, FONDS[k-1], masque(mode, p, .012 if mode == "rouleau" else .02))
        if mode == "rouleau": dessiner_rouleau(im, p, PEINTURE[nom])
    im = im.convert("RGBA"); im.alpha_composite(TXT[k])
    if AVEC: personnage.ajouter(im, ROLES, k, u, duree)
    return im.convert("RGB").tobytes()
if __name__ == "__main__":
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(IPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:v", "libx264", "-preset", *(("medium", "-crf", "16") if os.environ.get("FINAL") else ("veryfast", "-crf", "20")), "-pix_fmt", "yuv420p", "-movflags", "+faststart", SORTIE], stdin=subprocess.PIPE)
    choix = [int(x) for x in os.environ["TEST"].split(",")] if "TEST" in os.environ else range(TOTAL)
    with Pool(max(1, os.cpu_count()-1)) as pool:
        for b in pool.imap(image, choix, chunksize=4): ff.stdin.write(b)
    ff.stdin.close(); sys.exit(ff.wait())
