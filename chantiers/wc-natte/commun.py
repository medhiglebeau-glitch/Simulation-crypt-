"""Géométrie commune : caméras des 3 photos, repère du sol (X droite, Y vers le fond, Z haut, en mètres)."""
import json, os
import numpy as np
ICI = os.path.dirname(os.path.abspath(__file__)); W, H = 1512, 2016
C = json.load(open(os.path.join(ICI, "calibration.json"))); FOC = C["f"]
XG, XD, YC, YB, XC, YF = C["salle"][:6]; YF = -.30          # murs gauche/droit, coffrage, fond, bord du coffrage, seuil
X0, X1, Y0, Y1, MM = XG, XD, YF, YB, .001                   # emprise des textures, 1 mm par pixel
def rot(v):
    v = np.asarray(v, float); a = np.linalg.norm(v); k = v/a; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3)+np.sin(a)*K+(1-np.cos(a))*K@K
def camera(i): c = C["cams"][i]; return rot(c[:3]), np.array(c[3:])            # rotation monde -> caméra, position
def projeter(i, P): R, o = camera(i); q = (np.asarray(P, float)-o)@R.T; return np.stack([W/2+FOC*q[..., 0]/q[..., 2], H/2+FOC*q[..., 1]/q[..., 2]], -1)
def homographie(R, o): K = np.array([[FOC, 0, W/2], [0, FOC, H/2], [0, 0, 1]]); return K@np.c_[R[:, 0], R[:, 1], -R@o]     # sol -> image
# ce qui passe devant le sol (montants de porte, tuyaux) sur les photos 1 et 2
POLY = {0: [[(0, 1421), (100, 1583), (196, 1750), (242, 1850), (221, 1896), (171, 1950), (150, 2016), (0, 2016)], [(1200, 1383), (1117, 1642), (1050, 1875), (1042, 1970), (1060, 2016), (1512, 2016), (1512, 600)]],
        1: [[(0, 1551), (100, 1655), (200, 1772), (308, 1897), (304, 1926), (298, 1959), (250, 2016), (0, 2016)], [(1300, 1763), (1258, 1805), (1200, 1888), (1158, 1951), (1167, 2016), (1512, 2016), (1512, 1500)]]}
TUBES = {0: [[(770, 960), (768, 1028)], [(785, 960), (783, 1030)], [(797, 960), (797, 1031)], [(810, 960), (810, 1031)], [(823, 960), (825, 1031)], [(850, 960), (852, 1026)], [(862, 960), (875, 1005), (885, 1030), (905, 1042), (930, 1035), (955, 1015)], [(872, 1010), (890, 998), (915, 990), (950, 1000)]],
         1: [[(795, 930), (793, 972)], [(810, 930), (809, 982)], [(822, 930), (822, 983)], [(835, 930), (836, 983)], [(850, 930), (853, 983)], [(882, 930), (882, 970)], [(900, 930), (915, 965), (925, 990), (945, 1008), (970, 1003), (1005, 968)], [(920, 975), (940, 975), (975, 968), (1005, 955)]]}
