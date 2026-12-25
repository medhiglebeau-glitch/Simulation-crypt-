"""Géométrie commune : caméras des 3 photos, cadres verticaux 1080x1920, sol redressé à 1 mm/pixel."""
import json, os
import numpy as np, cv2
cv2.setNumThreads(1)
ICI = os.path.dirname(os.path.abspath(__file__)); C = json.load(open(f"{ICI}/calibration.json")); L, H = 1080, 1920
XG, XD, LARG, LONG = C["xg"], C["xd"], C["larg"], C["larg"]*C["rapport"]; Y0 = -3.6; MM = .001; NX, NY = round((XD-XG)/MM), round(-Y0/MM)
DIM = [(1512, 2016), (2016, 1512), (1512, 2016)]; GAUCHE = [180, 520, 185]                 # bord gauche du cadre dans chaque photo
ECH = [H/d[1] for d in DIM]
def camera(i): c = C["cams"][i]; return cv2.Rodrigues(np.array(c[:3]))[0], np.array(c[3:])
def interne(i, cadre=True):
    f = C["f"][i]; w, h = DIM[i]; K = np.array([[f, 0, w/2], [0, f, h/2], [0, 0, 1.]])
    return np.array([[ECH[i], 0, -GAUCHE[i]*ECH[i]], [0, ECH[i], 0], [0, 0, 1]])@K if cadre else K
def projeter(i, P, cadre=True): R, o = camera(i); q = (np.asarray(P, float)-o)@R.T@interne(i, cadre).T; return q[..., :2]/q[..., 2:]
def plan(i, o3, u, v, cadre=True):       # homographie (a, b) -> image du plan o3 + a u + b v
    R, o = camera(i); return interne(i, cadre)@R@np.c_[u, v, np.asarray(o3, float)-o]
def sol(i, z=0., cadre=True):            # pixel du sol redressé (colonne, ligne ; ligne 0 = fond) -> image
    return plan(i, (XG+MM/2, -MM/2, z), (MM, 0, 0), (0, -MM, 0), cadre)
GX, GY = np.meshgrid(XG+(np.arange(NX)+.5)*MM, -(np.arange(NY)+.5)*MM)
def photo(i):
    im = cv2.imread(f"{ICI}/photos/photo{i+1}.jpg")
    if i == 1:                           # les deux sorties de fils tombent à côté des titres et ressemblent à des points
        for x, y in ((772, 207), (1115, 218)): p = im[y-22:y+22, x-22:x+22].copy(); v = im[y-22:y+22, x-82:x-38]; m = cv2.GaussianBlur(cv2.circle(np.zeros((44, 44), np.float32), (22, 22), 14, 1, -1), (0, 0), 2)[..., None]; im[y-22:y+22, x-22:x+22] = p*(1-m)+v*m
    return im
def cadre(im, i): return cv2.warpAffine(im, np.array([[ECH[i], 0, -GAUCHE[i]*ECH[i]], [0, ECH[i], 0]]), (L, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
def poser(t, M, n=2):                    # texture -> cadre 1080x1920, sur-échantillonnée n fois
    r = cv2.warpPerspective(t, np.diag([n, n, 1.])@M, (L*n, H*n), flags=cv2.INTER_LINEAR); return cv2.resize(r, (L, H), interpolation=cv2.INTER_AREA)
