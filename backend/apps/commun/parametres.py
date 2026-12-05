"""Paramètres configurables par l'administrateur (avec valeurs par défaut)."""

import re

DEFAUTS = {
    "stock_negatif_autorise": ("0", "Autoriser un stock négatif (1 = oui, 0 = non)"),
    "jours_alerte_peremption": ("90", "Nombre de jours avant péremption pour l'alerte « bientôt périmé »"),
    "nom_pharmacie": ("PHARMACIE", "Nom affiché sur les reçus"),
    "nom_pharmacie_ar": ("", "Nom arabe de la pharmacie affiché sur les reçus et documents"),
    "sous_titre_pharmacie": ("", "Sous-titre sous le nom de la pharmacie (ex. Service de pharmacie) affiché sur les documents"),
    "sous_titre_pharmacie_ar": ("", "Sous-titre arabe affiché sous le nom arabe de la pharmacie"),
    "adresse_pharmacie": ("", "Adresse affichée sur les reçus"),
    "telephone_pharmacie": ("", "Téléphone affiché sur les reçus"),
    "telephone_pharmacie_2": ("", "Téléphone 2 affiché sur les reçus"),
    "telephone_pharmacie_3": ("", "Téléphone 3 affiché sur les reçus"),
    "whatsapp_pharmacie": ("", "WhatsApp 1 affiché sur les documents"),
    "whatsapp_pharmacie_2": ("", "WhatsApp 2 affiché sur les documents"),
    "email_pharmacie": ("", "Email affiché sur les documents"),
    "nif_pharmacie": ("", "NIF / registre de commerce affiché sur les documents"),
    "devise": ("MRU", "Devise affichée sur les montants"),
    "message_recu": ("Merci de votre visite", "Message en bas du reçu (texte riche)"),
    "message_devis": ("Devis valable 30 jours - Bon pour accord (signature du client)", "Message en bas des devis (texte riche)"),
    "message_bl": ("Merci de vérifier la conformité des quantités à la réception.", "Message en bas des bons de livraison (texte riche)"),
    "message_facture": ("", "Message en bas des factures (texte riche) ; vide = message du reçu"),
    "logo_pharmacie": ("", "Logo affiché sur les reçus (image encodée en base64)"),
    "entete_image": ("", "En-tête personnalisé des documents (image encodée en base64) ; vide = en-tête par défaut"),
    "afficher_logo_documents": ("1", "Afficher le logo sur les documents imprimés [1 = oui, 0 = non]"),
    "afficher_adresse_documents": ("1", "Afficher l'adresse sur les documents imprimés [1 = oui, 0 = non]"),
    "afficher_contacts_documents": ("1", "Afficher les téléphones, WhatsApp et e-mail sur les documents imprimés [1 = oui, 0 = non]"),
    "afficher_depot_documents": ("0", "Afficher le nom du dépôt sous le nom de la pharmacie sur les documents imprimés [1 = oui, 0 = non]"),
    "bl_afficher_prix": ("1", "Afficher les colonnes Prix et Total sur le bon de livraison [1 = oui, 0 = non]"),
    "afficher_copyright_documents": ("1", "Afficher le copyright et le contact de l'éditeur en bas des documents [1 = oui, 0 = non]"),
    "recu_format": ("demi_a4", "Format du reçu imprimé [80mm = ticket thermique 80 mm, 58mm = ticket thermique 58 mm, demi_a4 = demi-page A4]"),
    "recu_langue": ("bilingue", "Langue du reçu imprimé [fr = français, ar = arabe, bilingue = français et arabe]"),
    "entree_sortie_manuelle_active": ("1", "Autoriser les entrées et sorties manuelles de caisse [1 = oui, 0 = non]"),
    "facturation_active": ("1", "Activer les devis, bons de livraison et factures [1 = oui, 0 = non]"),
    "depenses_active": ("1", "Activer la gestion des dépenses [1 = oui, 0 = non]"),
    "gestion_rayonnages_active": ("0", "Activer la gestion des rayonnages (emplacement des médicaments) [1 = oui, 0 = non]"),
}

# Valeurs acceptées pour les paramètres à choix fermé (refusées par l'API des paramètres sinon).
VALEURS_AUTORISEES = {
    "recu_format": ("80mm", "58mm", "demi_a4"),
    "recu_langue": ("fr", "ar", "bilingue"),
}

# Paramètres contenant une image (data URL) : jamais recopiés tels quels dans le journal d'audit.
PARAMETRES_IMAGE = ("logo_pharmacie", "entete_image")


def obtenir_parametre(cle):
    from .models import Parametre

    valeur = Parametre.objects.filter(cle=cle).values_list("valeur", flat=True).first()
    return DEFAUTS[cle][0] if valeur is None else valeur


def obtenir_booleen(cle):
    return obtenir_parametre(cle).strip().lower() in ("1", "true", "oui", "vrai")


def exiger_parametre_actif(cle, message):
    """Refuse (HTTP 403) une opération dont la fonction a été désactivée par le propriétaire dans les paramètres."""
    if not obtenir_booleen(cle):
        from rest_framework.exceptions import PermissionDenied

        raise PermissionDenied(message)


def obtenir_entier(cle):
    try:
        return int(obtenir_parametre(cle))
    except (TypeError, ValueError):
        return int(DEFAUTS[cle][0])


def definir_parametre(cle, valeur):
    from .models import Parametre

    Parametre.objects.update_or_create(cle=cle, defaults={"valeur": str(valeur), "description": DEFAUTS[cle][1]})


def message_vide(texte):
    """Vrai si un message (texte riche HTML) ne contient rien d'imprimable."""
    return not re.sub(r"<[^>]*>|&nbsp;", " ", texte or "").strip()


def mise_en_page_recu():
    """Format et langue du reçu choisis dans les paramètres (valeur inconnue : réglage d'origine)."""
    resultat = {}
    for cle, autorisees in VALEURS_AUTORISEES.items():
        valeur = obtenir_parametre(cle).strip()
        resultat[cle.removeprefix("recu_")] = valeur if valeur in autorisees else DEFAUTS[cle][0]
    return resultat


def identite_documents():
    """Coordonnées de la pharmacie imprimées sur les reçus, devis, bons de livraison et factures."""
    logo = obtenir_parametre("logo_pharmacie") if obtenir_booleen("afficher_logo_documents") else ""
    adresse = obtenir_parametre("adresse_pharmacie") if obtenir_booleen("afficher_adresse_documents") else ""
    contacts = obtenir_booleen("afficher_contacts_documents")

    def contact(cle):
        return obtenir_parametre(cle) if contacts else ""
    return {
        "nom": obtenir_parametre("nom_pharmacie"), "nom_ar": obtenir_parametre("nom_pharmacie_ar").strip(),
        "sous_titre": obtenir_parametre("sous_titre_pharmacie").strip(),
        "sous_titre_ar": obtenir_parametre("sous_titre_pharmacie_ar").strip(),
        "afficher_depot": obtenir_booleen("afficher_depot_documents"),
        "adresse": adresse,
        "telephone": contact("telephone_pharmacie"),
        "telephone_2": contact("telephone_pharmacie_2"),
        "telephone_3": contact("telephone_pharmacie_3"),
        "whatsapp": contact("whatsapp_pharmacie"),
        "whatsapp_2": contact("whatsapp_pharmacie_2"),
        "email": contact("email_pharmacie"), "nif": obtenir_parametre("nif_pharmacie"),
        "devise": obtenir_parametre("devise"), "message": obtenir_parametre("message_recu"),
        "logo": logo, "entete_image": obtenir_parametre("entete_image"),
    }


def identite_documents_vente():
    """Identité des documents de vente : ajoute les messages propres au devis, au BL et à la facture."""
    message_facture = obtenir_parametre("message_facture")
    identite = identite_documents()
    identite.update({
        "message_devis": obtenir_parametre("message_devis"),
        "message_bl": obtenir_parametre("message_bl"),
        "message_facture": identite["message"] if message_vide(message_facture) else message_facture,
        "afficher_contacts_documents": ("1", "Afficher les téléphones, WhatsApp et e-mail sur les documents imprimés [1 = oui, 0 = non]"),
    "afficher_depot_documents": ("0", "Afficher le nom du dépôt sous le nom de la pharmacie sur les documents imprimés [1 = oui, 0 = non]"),
    "bl_afficher_prix": obtenir_booleen("bl_afficher_prix"),
    })
    return identite
