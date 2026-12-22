"""Monte la vidéo « chambre avant / après » (1080x1920, 30 i/s, sans audio).
    python explications/chambre_esquisse.py <dossier images> <sortie.mp4>
Images : chambre_images.py. Les textes et les durées sont dans PLANS. FINAL=1 : qualité finale. TEST=10,200 : seulement ces images.
"""
import math, os, sys
from multiprocessing import Pool
import subprocess
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from etancheite_esquisse import BL, F, H, IPS, L, OR, calque, img, zoom
import personnage
DOS, SORTIE = sys.argv[1], sys.argv[2]
HX0, HX1, HY0, HY1, HC, KX0, KX1, KP = 12.66, 17.06, -1.10, 4.70, 2.62, 13.95, 15.45, .42      # comme dans construire_maison.py

# ------------------------------------------------------------------ dans quel ordre chaque pixel change
R = np.load(os.path.join(DOS, "reperes.npz")); NOMS = list(R["noms"]); PROJ = R["proj"]
gros = lambda a: a.repeat(H//a.shape[0], 0).repeat(L//a.shape[1], 1)
X, Y, Z = (gros(R["pos"][..., i]) for i in range(3)); NUM = gros(R["num"])
def zone(*debuts): return np.isin(NUM, [i for i, n in enumerate(NOMS) if n.startswith(debuts)])
vide = lambda: np.full((H, L), np.nan, np.float32)
# les murs dépliés : on tourne de la gauche vers la droite. (nom, longueur, abscisse le long du mur, début des plaques)
Y0 = .8; MURS = [("Chambre_Mur_Ouest", HY1-Y0, Y-Y0, Y-HY0), ("Chambre_Mur_Nord_gauche", KX0-HX0, X-HX0, X-HX0), ("Chambre_Coffre_cote_ouest", KP, HY1-Y, HY1-Y), ("Chambre_Coffre_face", KX1-KX0, X-KX0, X-KX0),
        ("Chambre_Coffre_cote_est", KP, Y-HY1+KP, Y-HY1+KP), ("Chambre_Mur_Nord_droite", HX1-KX1, X-KX1, X-KX1), ("Chambre_Mur_Est", 3.5, HY1-Y, HY1-Y)]
LM = sum(m[1] for m in MURS); A = vide(); PL = vide(); d = 0
for n, lg, a, pl in MURS: z = zone(n); A[z] = d+np.clip(a[z], 0, lg-.001); PL[z] = d+np.floor(pl[z]/1.2)*1.2; d += lg
ZH = np.clip(Z/HC, 0, 1); SOL = zone("Chambre_Sol", "Chambre_Seuil"); SOLIVES = zone("Chambre_Solive"); PLAF = zone("Plafond"); POUTRE = zone("Chambre_Poutre"); POTEAU = zone("Chambre_Poteau", "Chambre_Lien")
def bandes_mur(lz, serpent):
    n = math.ceil(LM/lz); i = np.floor(A/lz); return (i+np.where((i % 2 == 1) & serpent, ZH, 1-ZH))/n
def o_arrache(): return bandes_mur(.53, False)
def o_poutres():
    T = vide(); T[POUTRE] = .25*(X[POUTRE]-HX0)/(HX1-HX0); k = np.round((X-HX0-.22)/.41); T[SOLIVES] = (.25+.65*(k+np.clip((Y-HY0)/(HY1-HY0), 0, 1))/11)[SOLIVES]; T[POTEAU] = (.9+.1*(1-ZH))[POTEAU]; return T
def o_placo():
    u = np.unique(PL[~np.isnan(PL)].round(3)); T = vide(); m = ~np.isnan(PL); T[m] = (np.searchsorted(u, PL[m].round(3))+.45*ZH[m])/len(u); return T
def o_bandes(): return (A+.5*(1-ZH))/(LM+.5)
def o_peint():
    T = bandes_mur(.5, True)*.62; pl = PLAF | SOLIVES | POUTRE; n = 9; i = np.floor((X-HX0)/(HX1-HX0)*n).clip(0, n-1); v = np.clip((Y-HY0)/(HY1-HY0), 0, 1); T[pl] = (.62+.35*(i+np.where(i % 2 == 1, v, 1-v))/n)[pl]; T[POTEAU] = (.97+.03*(1-ZH))[POTEAU]; return T
def o_sous():
    T = vide(); T[SOL] = ((np.floor((HX1-X)/1.0)+np.clip((HY1-Y)/(HY1-HY0), 0, 1))/5)[SOL]; return T
def o_lames():      # même découpe que la matière du sol : lames de 1,30 x 0,20 m, un rang sur deux décalé
    i = np.floor((HX1-X)/.2); u = Y-HY0+np.where(i % 2 == 0, .37*1.3, 0); j = np.floor(u/1.3); T = vide(); T[SOL] = (((i*5+j+.6*np.clip(u/1.3-j, 0, 1))/(22*5)))[SOL]; return T
def o_finitions():      # les plinthes font le tour, puis les baguettes des fenêtres
    T = vide(); z = zone("Chambre_Plinthes"); u = np.where(X < HX0+.1, Y-Y0, np.where(X > HX1-.1, 3.7+4.4+HY1-Y, 3.7+X-HX0)); T[z] = (.75*np.clip(u/(3.7+4.4+3.5), 0, 1))[z]; z = zone("Chambre_Baguettes"); T[z] = (.78+.2*np.clip((2.1-Z)/1.4, 0, 1))[z]; return T
# ordre, douceur du bord, quand change le reste de l'image (début, fin)
ORDRES = {"arrache": (o_arrache(), .012, (0, 1)), "poutres": (o_poutres(), .02, (0, 1)), "placo": (o_placo(), .012, (0, 1)), "bandes": (o_bandes(), .02, (0, .5)), "peint": (o_peint(), .012, (.40, .60)), "sous": (o_sous(), .012, (0, 1)), "lames": (o_lames(), .003, (0, 1)), "finitions": (o_finitions(), .02, (0, 1))}
def masque(mode, p):
    T, doux, (a, b) = ORDRES[mode]; m = np.clip((p*(1+doux)-T)/doux, 0, 1); m = np.where(np.isnan(T), np.clip((p-a)/(b-a), 0, 1), m); return Image.fromarray((m*255).astype(np.uint8))

# ------------------------------------------------------------------ le rouleau du peintre
def ecran(p): q = PROJ @ np.array([*p, 1.0]); return ((q[0]/q[3]+1)*L/2, (1-q[1]/q[3])*H/2) if q[3] > .05 else None
def rouleau(im, p):
    if p >= .97: return
    if p < .62:
        q = p/.62*math.ceil(LM/.5); i = int(q); a = min((i+.5)*.5, LM-.05); v = q-i; z = (v if i % 2 else 1-v)*HC
        for n, lg, *_ in MURS:
            if a < lg: break
            a -= lg
        c, w, nor = {"Chambre_Mur_Ouest": ((HX0, Y0+a), (0, 1, 0), (1, 0, 0)), "Chambre_Mur_Nord_gauche": ((HX0+a, HY1), (1, 0, 0), (0, -1, 0)), "Chambre_Coffre_cote_ouest": ((KX0, HY1-a), (0, 1, 0), (-1, 0, 0)), "Chambre_Coffre_face": ((KX0+a, HY1-KP), (1, 0, 0), (0, -1, 0)),
                     "Chambre_Coffre_cote_est": ((KX1, HY1-KP+a), (0, 1, 0), (1, 0, 0)), "Chambre_Mur_Nord_droite": ((KX1+a, HY1), (1, 0, 0), (0, -1, 0)), "Chambre_Mur_Est": ((HX1, HY1-a), (0, 1, 0), (-1, 0, 0))}[n]; c = (*c, z); bas = (0, 0, -1)
    else:
        q = (p-.62)/.35*9; i = int(q); v = q-i; v = v if i % 2 else 1-v; c = (HX0+(i+.5)*(HX1-HX0)/9, HY0+v*(HY1-HY0), HC-.17); w, nor, bas = (1, 0, 0), (0, 0, -1), (0, -.5, -.8)
        if c[1] < .6: return      # au-dessus de la caméra
    c, w, nor, bas = (np.array(t, float) for t in (c, w, nor, bas)); c = c+nor*.04; g1, g2 = ecran(c-w*.5), ecran(c+w*.5)
    if not g1 or not g2: return
    e = FOCALE/max(np.linalg.norm(c-OEIL), .5); calq = Image.new("RGBA", (L, H)); dr = ImageDraw.Draw(calq)
    def trait(a, b, ep, col):
        a, b = ecran(a), ecran(b); dr.line([a, b], fill=col, width=max(2, int(ep*e)))
        for x, y in (a, b): t = ep*e/2; dr.ellipse([x-t, y-t, x+t, y+t], fill=col)
    ext = c+w*.15; m1 = ext+bas*.12+nor*.04; m2 = c+bas*.17+nor*.06; m3 = c+bas*.28+nor*.09; m4 = c+bas*.75+nor*.2
    for a, b in ((c+w*.11, ext), (ext, m1), (m1, m2), (m2, m3)): trait(a, b, .012, (150, 154, 158, 255))
    trait(m3, m4, .034, (240, 120, 24, 255)); trait(c-w*.11, c+w*.11, .072, (190, 187, 180, 255)); trait(c-w*.11+nor*.012, c+w*.11+nor*.012, .048, (248, 246, 241, 255))
    omb = Image.new("RGBA", (L, H)); omb.putalpha(calq.getchannel("A").point(lambda x: x*.35)); omb = omb.filter(ImageFilter.GaussianBlur(9)); im.paste(Image.new("RGB", (L, H)), (10, 16), omb.getchannel("A")); im.paste(calq, (0, 0), calq)
OEIL = np.array([13.0, -.85, 1.5]); FOCALE = 16/36*H

# ------------------------------------------------------------------ déroulé
# durée (s), image, arrivée, durée de l'arrivée (s), texte blanc, texte orange
PLANS = [
 (3,   "fini~",      "coupe",   0,   "Cette chambre,", "tu ne vas pas la reconnaître"),
 (3.6, "plongee",    "coupe",   0,   "Dans ma maison :", "chambre à rénover"),
 (4,   "avant",      "coupe",   0,   "Avant travaux :", "orange et sol gris"),
 (6.5, "decape",     "arrache", 5.4, "Étape 1 :", "les murs à nu"),
 (6,   "poutres",    "poutres", 4.8, "Étape 2 :", "poutres décapées"),
 (5,   "isole",      "placo",   3.8, "Étape 3 :", "la laine de verre"),
 (5.5, "placo",      "placo",   4.3, "Étape 4 :", "pose du placo"),
 (4.5, "bandes",     "bandes",  3.4, "Étape 5 :", "les bandes à joint"),
 (9,   "peint",      "peint",   7.8, "Étape 6 :", "tout en blanc"),
 (4.5, "souscouche", "sous",    3.4, "Étape 7 :", "la sous-couche"),
 (10,  "stratifie",  "lames",   8.6, "Étape 8 :", "le stratifié, lame par lame"),
 (4.5, "fini",       "finitions", 3, "Étape 9 :", "plinthes et baguettes"),
 (6,   "fini",       "avantapres", 0, "Le résultat :", "avant / après"),
 (4,   "fini2",      "fondu",   .5,  "Chambre terminée,", "à la pièce suivante"),
]
ROLES = [None, None, "pense", "sourire", "sourire", "sourire", "sourire", "sourire", "sourire", "sourire", "sourire", "sourire", None, "clin"]
assert len(ROLES) == len(PLANS)
DEB = np.cumsum([0]+[p[0] for p in PLANS]); TOTAL = round(DEB[-1]*IPS)
if __name__ == "__main__": FONDS = [None if p[1] == "plongee" else img(p[1].strip("~"), 26 if "~" in p[1] else 0) for p in PLANS]; TXT = [calque(p[4], p[5], .34 if p[1] in ("poutres", "isole", "placo", "bandes") else .5) for p in PLANS]; AVANT = img("avant")
doux = lambda t: (lambda u: u*u*(3-2*u))(min(max(t, 0), 1))
def avant_apres(im, u):
    """Un trait orange découvre l'avant, puis revient sur l'après."""
    x = int(L*(1-.94*doux((u-.5)/1.7)+.94*doux((u-3.2)/1.9))); im = im.copy(); im.paste(AVANT.crop((x, 0, L, H)), (x, 0)); d = ImageDraw.Draw(im)
    if x < L-4:
        d.rectangle([x-5, 0, x+5, H], fill=OR); d.ellipse([x-38, 1010, x+38, 1086], fill=OR); [d.polygon([(x+s*24, 1048), (x+s*10, 1034), (x+s*10, 1062)], fill=BL) for s in (-1, 1)]
        for t, cx in (("Après", x-150), ("Avant", x+150)):
            if 80 < cx < L-80: d.rounded_rectangle([cx-95, 1500, cx+95, 1580], 18, fill=(20, 24, 28)); d.text((cx, 1540), t, font=F(48), fill=OR if t == "Après" else BL, anchor="mm")
    return im
def image(n):
    t = n/IPS; k = int(np.searchsorted(DEB, t+1e-6, side="right")-1); duree, nom, mode, dm, _, _ = PLANS[k]; u = t-DEB[k]
    im = FONDS[k] or (img(f"plongee_{min(round(u*IPS)+1, 84):03d}")); p = min(u/dm, 1) if dm else 1
    if mode == "fondu" and p < 1: im = Image.blend(FONDS[k-1], im, p)
    elif mode == "avantapres": im = avant_apres(im, u)
    elif mode in ORDRES and p < 1:
        im = Image.composite(im, FONDS[k-1], masque(mode, p))
        if mode == "peint": rouleau(im, p)
    im = im.convert("RGBA"); im.alpha_composite(TXT[k]); personnage.ajouter(im, ROLES, k, u, duree); return im.convert("RGB").tobytes()
if __name__ == "__main__":
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{L}x{H}", "-r", str(IPS), "-i", "-", "-an", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-c:v", "libx264", "-preset", *(("medium", "-crf", "16") if os.environ.get("FINAL") else ("veryfast", "-crf", "20")), "-pix_fmt", "yuv420p", "-movflags", "+faststart", SORTIE], stdin=subprocess.PIPE)
    choix = [int(x) for x in os.environ["TEST"].split(",")] if "TEST" in os.environ else range(TOTAL)
    with Pool(max(1, os.cpu_count()-1)) as pool:
        for b in pool.imap(image, choix, chunksize=4): ff.stdin.write(b)
    ff.stdin.close(); sys.exit(ff.wait())
