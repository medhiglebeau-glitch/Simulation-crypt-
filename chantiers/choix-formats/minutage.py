"""Minutage (secondes) et cotes de la vidéo « Petit ou grand carreau ». Partagé par scene.py et montage.py."""
IPS = 30; DUREE = 55.0
OUV = (0, 5.0)              # toit puis plongée dans la salle de bain
POSE10 = (5.3, 9.6); EAU = (9.9, 13.0)
VOL_MUR = (13.0, 14.0); POSE_MUR = (14.1, 19.0)
VOL_SALON = (20.0, 22.0); POSE60 = (22.2, 27.6)
POSE120 = (29.2, 34.0); REGLE = (34.9, 35.6)
VOL_WC = (38.0, 39.5); PARTAGE = (39.5, 40.1); POSE_WC = (40.2, 43.2)
FORMATS = (45.0, 50.0); FIN = (50.0, 55.0)
# douche : bonde au centre, 4 pentes
DX, DY, BX, BY, PENTE = (5.74, 7.0), (6.62, 8.32), 6.37, 7.47, .022
SAL_X, SAL_Y = (3.52, 12.36), (0.0, 4.8)
WC_X, WC_Y = (1.5, 3.3), (1.2, 2.4)
ZOOM = {"douche": 1.05, "murs": 1.05, "salon": 1.06, "wc": 1.0}     # lente avancée pendant chaque plan fixe
