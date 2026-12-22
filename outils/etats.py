"""Passe une ou plusieurs pièces dans un état : avant (photos du vrai chantier), chantier (brut), fini.
    import etats; etats.mettre("fini", ["SALON"])      # sans liste : toute la maison
Ne fait que changer la scène ouverte : rien n'est enregistré."""
import bpy
D = bpy.data
PIECES = ["SALLE-DE-BAIN", "SALON", "CUISINE", "ENTREE", "BUANDERIE", "TERRASSE", "CHAMBRE", "CHAMBRE-2"]
PREFIXE = {"SDB": "SALLE-DE-BAIN", "Spots_SDB": "SALLE-DE-BAIN", "Porte_SDB": "SALLE-DE-BAIN", "Spots_Salon": "SALON", "Spots_Cuisine": "CUISINE", "Salon": "SALON", "Cuisine": "CUISINE", "Entree": "ENTREE", "Buanderie": "BUANDERIE", "Terrasse": "TERRASSE", "Chambre2": "CHAMBRE-2", "Chambre": "CHAMBRE"}
AMPOULES = {"SDB": "SALLE-DE-BAIN", "Salon_1": "SALON", "Salon_2": "SALON", "Cuisine": "CUISINE", "Entree": "ENTREE"}
def piece_de(nom): return next((p for k, p in PREFIXE.items() if nom.startswith(k+"_") or nom == k), None)
def montrer(x, oui): x.hide_render = x.hide_viewport = not oui
def mettre(etat, pieces=None):
    fi = D.collections["FINITIONS (cachées)"]
    if fi.hide_render:      # première fois : la collection s'ouvre, chaque objet est caché à part
        montrer(fi, True)
        for o in fi.objects: montrer(o, False)
    for o in fi.objects:
        if piece_de(o.name) in (pieces or PIECES): montrer(o, etat == "fini")
    for p in pieces or PIECES:
        for o in D.collections[p+" - A CARRELER"].objects:
            m = o.get({"fini": "finition"}.get(etat, etat))
            if m: o.data.materials[0] = D.materials[m]
        a, c = D.collections.get(p+" - Avant"), D.collections.get(p+" - Chantier")
        if a: montrer(a, etat == "avant")
        if c: montrer(c, etat == "chantier" or etat == "avant" and p in ("CHAMBRE", "TERRASSE"))
        for o in D.collections[p+" - Mobilier"].objects:
            if o.get("pas_avant"): montrer(o, etat != "avant")
    for k, p in AMPOULES.items():
        if p in (pieces or PIECES): montrer(D.objects["Ampoule_"+k], etat != "fini")
