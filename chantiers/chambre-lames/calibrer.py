"""Retrouve la caméra des 3 photos et les cotes de la pièce -> calibration.json.
Repère : X vers la droite (0 = joint central), Y vers le fond (0 = mur du fond), Z haut. Unité : largeur d'une lame, puis mètres."""
import numpy as np, json, os
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation as R
ICI = os.path.dirname(os.path.abspath(__file__)); LARG = .225; RAPPORT = 4.          # lame 22,5 x 90 (rapport mesuré : 4)
CENTRE = [(756, 1008), (1008, 756), (756, 1008)]
L = {0: [(727, 602), (712, 836), (703, 961), (692, 1158), (633, 2000)], 1: [(791, 602), (805, 836), (817, 986), (827, 1158), (851, 1513), (884, 2000)], 2: [(855, 600), (870, 676), (883, 750), (931, 986), (972, 1199), (1036, 1513), (1137, 2000)], 3: [(942, 676), (1001, 853), (1024, 914), (1167, 1337), (1390, 2000)], 4: [(1032, 709), (1130, 914), (1184, 1029), (1330, 1337), (1470, 1638)], 5: [(1297, 1029), (1369, 1135)],
     -1: [(651, 658), (622, 819), (594, 961), (562, 1121), (498, 1444), (406, 1890)], -2: [(583, 658), (551, 756), (472, 995), (431, 1121), (297, 1524), (177, 1890)], -3: [(487, 718), (391, 923), (359, 995), (198, 1346), (115, 1524)], -4: [(165, 1133), (40, 1347)]}
T = {0: [(750, 666), (755, 836), (757, 1158)], 1: [(840, 750), (873, 986), (940, 1513)], 2: [(906, 676), (950, 853), (1045, 1199)], 3: [(995, 709), (1075, 914), (1245, 1337)], 4: [(1110, 770), (1240, 1029), (1490, 1637)], 5: [(1430, 1134)], -1: [(675, 738), (650, 961), (585, 1444)], -2: [(615, 658), (585, 819), (495, 1121), (290, 1891)], -3: [(510, 756), (415, 995), (205, 1524)], -4: [(440, 718), (345, 923), (120, 1346)], -5: [(400, 663), (320, 827), (105, 1133)]}
G = [[(312, 575), (275, 700), (204, 850), (108, 1033), (17, 1242)], [(621, 631), (500, 802), (400, 939), (143, 1270)]]
D = [[(1071, 552), (1200, 693), (1342, 854), (1450, 975), (1508, 1046)], [(1271, 628), (1396, 756), (1521, 898), (1654, 1052), (1808, 1214), (2012, 1443)]]
F = [[(312, 575), (700, 568), (1071, 552)], [(621, 631), (900, 631), (1271, 628)]]
V = [[[(312, 575), (108, 0)], [(1054, 547), (1222, 0)]], [[(618, 625), (489, 0)], [(1258, 625), (1401, 0)]], [[(337, 577), (136, 0)], [(1111, 570), (1244, 0)]]]
PR = [[(462, 338), (925, 350), (1487, 775), (1410, 455)], [(768, 471), (1135, 483), (1629, 839), (1518, 574)], [(476, 383), (939, 385), None, (1430, 455)]]   # prises du fond (2), prise de droite, coin de fenêtre
cols = sorted(T); NC = len(cols)
# v = f(portrait), f(paysage), k, 3 caméras (6), XG, XD, prises (x,z)(x,z)(y,z)(y,z), décalages
def cam(v, i): return (v[1] if i == 1 else v[0])*1000, v[2], v[3+6*i:9+6*i]
def proj(v, i, P): f, k, c = cam(v, i); q = (np.atleast_2d(P)-c[3:])@R.from_rotvec(c[:3]).as_matrix().T; x = q[:, :2]/q[:, 2:]; return CENTRE[i]+f*x*(1+k*(x**2).sum(1)[:, None])
def rayon(v, i, p):
    f, k, c = cam(v, i); u = (np.atleast_2d(p)-CENTRE[i])/f; x = u.copy()
    for _ in range(12): x = u/(1+k*(x**2).sum(1)[:, None])
    return c[3:], np.c_[x, np.ones(len(x))]@R.from_rotvec(c[:3]).as_matrix()
def sol(v, i, p): o, d = rayon(v, i, p); return o-d*(o[2]/d[:, 2])[:, None]
def res(v, det=False):
    o = {}; xg, xd = v[21:23]; pr = v[23:31]; h = v[31:]; a = []
    for j, p in L.items(): q = sol(v, 2, p); q[:, 0] = j; a.append((proj(v, 2, q)-p)[:, 0])
    for i, c in enumerate(cols): q = sol(v, 2, T[c]); q[:, 1] = h[i]-RAPPORT*np.arange(2 if c == 5 else 0, (2 if c == 5 else 0)+len(q)); a.append((proj(v, 2, q)-T[c])[:, 1])
    o["lames"] = np.concatenate(a); a = []
    for i in (0, 1):
        for ps, x in ((G[i], xg), (D[i], xd)): q = sol(v, i, ps); q[:, 0] = x; a.append((proj(v, i, q)-ps)[:, 0])
        q = sol(v, i, F[i]); q[:, 1] = 0; a.append((proj(v, i, q)-F[i])[:, 1])
    for p, x in (((348, 606), xg+.045), ((1100, 592), xd-.045)): a.append((proj(v, 2, [x, -.045, 0])[0]-p))
    o["murs"] = np.concatenate(a)*.6; a = []
    for i in range(3):
        for (b, t), x in zip(V[i], (xg, xd)): z = np.linspace(0, 1, 2); w = proj(v, i, [[x, 0, 0], [x, 0, 9]]); s = (t[1]-w[0][1])/(w[1][1]-w[0][1]); a.append([w[0][0]+s*(w[1][0]-w[0][0])-t[0]])
        for m, p in enumerate(PR[i]):
            if p is not None: X = [pr[2*m], 0, pr[2*m+1]] if m < 2 else [xd, pr[2*m], pr[2*m+1]]; a.append(proj(v, i, X)[0]-p)
    o["hauteurs"] = np.concatenate(a)*.4; return o if det else np.concatenate(list(o.values()))
def pose(x, y, z, p): p = np.radians(p); return np.r_[R.from_matrix(np.array([[1, 0, 0], [0, -np.sin(p), -np.cos(p)], [0, np.cos(p), -np.sin(p)]])).as_rotvec(), x, y, z]
if __name__ == "__main__":
    best = None
    for p0 in (35, 45):
        v0 = np.r_[.83, .83, 0, pose(0, -12, 5.2, p0), pose(0, -12, 5.2, p0-8), pose(.5, -13, 5.2, p0), -6, 6, -3.5, 1.5, 2.5, 1.5, -6, 1.5, -4, 3.5, np.full(NC, -1.5)]
        s = least_squares(res, v0, loss="soft_l1", f_scale=3, x_scale="jac", max_nfev=400); print(p0, round(s.cost, 1))
        if best is None or s.cost < best.cost: best = s
    v = best.x; r = res(v, True)
    for k, a in r.items(): print(k, "rms", np.sqrt((a**2).mean()).round(2), "max", abs(a).max().round(1))
    print("f", v[:3].round(3), "\nmurs", v[21:23].round(3), "prises", v[23:31].round(2), "\ncaméras", *(v[6+6*i:9+6*i].round(2) for i in range(3)), "\ndécalages", v[31:].round(2))
    c = [list(np.r_[v[3+6*i:6+6*i], v[6+6*i:9+6*i]*LARG]) for i in range(3)]
    json.dump(dict(f=[v[0]*1000, v[1]*1000, v[0]*1000], k=v[2], cams=c, xg=v[21]*LARG, xd=v[22]*LARG, larg=LARG, rapport=RAPPORT, joints={str(j): h*LARG for j, h in zip(cols, v[31:])}), open(os.path.join(ICI, "calibration.json"), "w"))
