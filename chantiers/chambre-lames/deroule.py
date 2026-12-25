"""Déroulé des deux animations (secondes) et trajet des outils. Lu par les outils 3D, l'animation et le montage."""
import math
from commun import XG, XD, LARG
IPS = 30; YF = -3.1                                             # au-delà, hors cadre
# A : ragréage, sur la photo de départ
RAGREAGE = (.8, 6.9); NA = 6; YA = -3.6; FIN_A = 7.8
# B : colle, lames, plinthes, joints, sur la photo du ragréage. On avance de droite à gauche, 3 rangées par zone.
PASSE = [.9, .42, .42, .42]; COLLE = [.4, 4.9, 7.8, 10.7]; POSE_Z = [3.5, 6.4, 9.3, 12.2]; POSE, DECALE = .55, .19
PLINTHE = 15.6; DPL = .3; JOINT = (19.4, 23.4); EPONGE = (24., 27.5); NJ = 7; FIN_B = 28.2
def passe_colle(c): z, r = divmod(5-c, 3); return COLLE[z]+r*PASSE[z], PASSE[z], (5-c) % 2                # début, durée, sens de la rangée c
def bandes(q, n, prof): k = min(int(q*n), n-1); u = q*n-k; s = 1 if k % 2 == 0 else -1; return XG+(XD-XG)*(u if s > 0 else 1-u), -prof/n*(k+.5), s
borne = lambda v, a, b: min(max(v, a), b)
def outil(seq, t):
    """(nom, x, y, z, angle de marche en degrés) ou None."""
    if seq == "A":
        q = (t-RAGREAGE[0])/(RAGREAGE[1]-RAGREAGE[0])
        if 0 < q < 1: x, y, s = bandes(q, NA, -YA); return "lisseuse", borne(x, XG+.06, XD-.06), borne(y+.05*math.sin(t*5), YA, -.23), .006, (0 if s > 0 else 180)+10*math.sin(t*3.1)
        return None
    for c in range(5, -7, -1):
        a, d, s = passe_colle(c); u = (t-a)/d
        if 0 <= u < 1: return "peigne", borne((c+.5)*LARG, XG+.13, XD-.13), borne(YF*(u if s == 0 else 1-u), YF, -.05), .003, -90 if s == 0 else 90
    for nom, (a, b) in (("taloche", JOINT), ("eponge", EPONGE)):
        q = (t-a)/(b-a)
        if 0 < q < 1: x, y, s = bandes(q, NJ, -YF); m = .08 if nom == "eponge" else .05; return nom, borne(x, XG+m, XD-m), borne(y, YF, -.16), .0105, (0 if s > 0 else 180)+(7*math.sin(t*9) if nom == "eponge" else 0)
