"""
Droits des rôles : un rôle = un nom + des permissions par module (« Voir » / « Gérer ») + quelques droits particuliers.

    Voir    consulter (lecture seule)
    Gérer   créer, modifier, annuler (inclut « Voir »)

Droits particuliers (cases à cocher) :
    prix_achat     voit les prix d'achat, la valeur du stock et les marges
    approbation    peut approuver par code PIN une opération sensible d'un autre utilisateur (ex. annulation d'une vente)
    voir_tout      voit les ventes, sessions et documents de tous les utilisateurs (sinon seulement les siens)

Les quatre rôles d'origine (Propriétaire, Pharmacien, Vendeur, Magasinier) sont des rôles « système » : leurs droits
par défaut ci-dessous reproduisent le comportement historique et le propriétaire reste verrouillé (tous les droits).
Les droits modifiés sont stockés dans le modèle Role ; ces valeurs servent d'amorce et de secours.
"""
from .constantes import ADMIN, CAISSIER, MAGASINIER, PHARMACIEN

VOIR, GERER = "voir", "gerer"
NIVEAUX = (VOIR, GERER)

# (code, libellé français) — l'ordre est celui de l'écran des rôles.
MODULES = [
    ("tableau_de_bord", "Tableau de bord"),
    ("ventes", "Ventes"),
    ("stock_etat", "État du stock"),
    ("stock_gestion", "Gestion du stock"),
    ("transferts", "Transferts"),
    ("medicaments", "Médicaments"),
    ("lots", "Lots"),
    ("achats", "Achats et fournisseurs"),
    ("caisse", "Caisse"),
    ("versements", "Versements"),
    ("depenses", "Dépenses"),
    ("facturation", "Facturation"),
    ("rapports", "Rapports"),
    ("administration", "Administration"),
]
CODES_MODULES = [code for code, _ in MODULES]

DROITS_PARTICULIERS = [
    ("prix_achat", "Voir les prix d'achat et les marges"),
    ("approbation", "Approuver par code PIN (annulations, retours)"),
    ("voir_tout", "Voir les données de tous les utilisateurs"),
]
CODES_PARTICULIERS = [code for code, _ in DROITS_PARTICULIERS]

_TOUT = {**{m: GERER for m in CODES_MODULES}, **{d: True for d in CODES_PARTICULIERS}}

DROITS_PAR_DEFAUT = {
    ADMIN: _TOUT,
    PHARMACIEN: {
        "tableau_de_bord": VOIR, "ventes": GERER, "stock_etat": VOIR, "stock_gestion": GERER, "transferts": GERER,
        "medicaments": VOIR, "lots": GERER, "caisse": GERER, "facturation": GERER,
        "approbation": True, "voir_tout": True,
    },
    CAISSIER: {
        "tableau_de_bord": VOIR, "ventes": GERER, "stock_etat": VOIR, "caisse": GERER, "facturation": GERER,
    },
    MAGASINIER: {
        "tableau_de_bord": VOIR, "stock_etat": VOIR, "stock_gestion": GERER, "transferts": GERER,
        "medicaments": VOIR, "lots": GERER, "facturation": GERER,
        "prix_achat": True, "voir_tout": True,
    },
}


def normaliser(droits):
    """Ne garde que les droits connus et valides ; « Gérer » inclut « Voir »."""
    propres = {}
    for module in CODES_MODULES:
        niveau = (droits or {}).get(module)
        if niveau in NIVEAUX:
            propres[module] = niveau
    for droit in CODES_PARTICULIERS:
        if (droits or {}).get(droit) is True:
            propres[droit] = True
    return propres


def droits_du_role(code):
    """Droits d'un rôle (code) : lus dans la table des rôles, sinon valeurs d'origine pour un rôle système."""
    if code == ADMIN:
        return dict(_TOUT)                      # le propriétaire ne peut jamais perdre un droit
    from apps.utilisateurs.models import Role

    role = Role.objects.filter(code=code).first()
    if role is not None:
        return normaliser(role.permissions)
    return normaliser(DROITS_PAR_DEFAUT.get(code, {}))


def droits_de(sujet):
    """Droits de l'utilisateur d'une requête (ou de l'utilisateur lui-même). Mis en cache sur la requête."""
    utilisateur = getattr(sujet, "user", sujet)
    if sujet is not utilisateur and hasattr(sujet, "_droits_role"):
        return sujet._droits_role
    droits = droits_du_role(getattr(utilisateur, "role", None))
    if sujet is not utilisateur:
        try:
            sujet._droits_role = droits
        except AttributeError:
            pass
    return droits


def niveau_module(sujet, module):
    return droits_de(sujet).get(module)


def peut_voir(sujet, module):
    return niveau_module(sujet, module) in NIVEAUX


def peut_gerer(sujet, module):
    return niveau_module(sujet, module) == GERER


def a_droit(sujet, droit):
    """Droit particulier : « prix_achat », « approbation » ou « voir_tout »."""
    return bool(droits_de(sujet).get(droit))


def modules_visibles(droits):
    """Modules du menu : ceux sur lesquels le rôle a au moins « Voir »."""
    return [m for m in CODES_MODULES if droits.get(m) in NIVEAUX]


def codes_avec_droit(droit):
    """Codes des rôles qui possèdent un droit particulier (ex. approuver) : sert à retrouver les approbateurs."""
    from apps.utilisateurs.models import Role

    codes = {ADMIN}
    en_base = set()
    for role in Role.objects.all():
        en_base.add(role.code)
        if normaliser(role.permissions).get(droit):
            codes.add(role.code)
    codes.update(c for c, d in DROITS_PAR_DEFAUT.items() if c not in en_base and d.get(droit))
    return codes
