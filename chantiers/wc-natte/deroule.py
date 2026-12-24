"""Déroulé des deux animations (secondes). Lu par les images 3D et par le montage."""
IPS = 30
# séquence A : sur la photo du sol en bois
COLLE = (.3, 7.3)            # la colle blanche est étalée
LE1 = (8.3, 11.7)            # 1er lé de natte (le grand, à droite)
LE2 = (12.2, 15.2)           # 2e lé, à gauche
MAROUFLE = (15.7, 18.7)      # on chasse l'air à la lisseuse
FIN_A = 19.2
# séquence B : sur la photo de la natte. Rang 0 = au fond.
def bande_colle(k):          # début, fin du passage de peigne du rang k
    return (.3+1.5*k, .3+1.5*k+1.4) if k < 2 else (3.5+1.7*(k-2)+.2, 3.5+1.7*(k-2)+1.35)
def rang(k): return 3.4+1.7*k
POSE, DECALE = .55, .33      # durée de descente d'un carreau, écart entre deux carreaux
FIN_B = 3.4+1.7*8+.4
# séquence C : les joints, sur le carrelage posé
JOINT = (.3, 4.5)            # la taloche étale le joint sur les carreaux
EPONGE = (5.1, 8.7)          # l'éponge enlève le surplus
FIN_C = 9.4
FIXES = {"A": [(COLLE[1]+.06, LE1[0]-.01), (LE1[1], LE2[0]-.01), (LE2[1], MAROUFLE[0]), (MAROUFLE[1], FIN_A)], "B": [(rang(7)+DECALE*3+POSE+.02, FIN_B)], "C": []}      # rien ne bouge
def image_utile(s, n):       # numéro de l'image à calculer (ou à relire) pour l'image n
    for a, b in FIXES[s]:
        i, j = int(a*IPS)+1, int(b*IPS)
        if i <= n <= j: return i+i % 2 if n >= i+i % 2 else n
    return n
