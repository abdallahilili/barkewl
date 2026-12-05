from decimal import Decimal

from django.db import transaction
from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.commun.audit import enregistrer_audit
from apps.commun.droits import a_droit
from apps.commun.exceptions import ErreurMetier
from apps.commun.references import prochaine_reference

from .models import (
    Caisse, ModePaiement, MouvementCaisse, SessionCaisse, StatutSession, StatutVersement, TypeMouvementCaisse,
    TypeModePaiement, Versement,
)

ZERO = Decimal("0")


MONNAIE = DecimalField(max_digits=16, decimal_places=2)


def _somme(qs):
    return qs.aggregate(t=Coalesce(Sum("montant"), Value(ZERO), output_field=MONNAIE))["t"]


def _somme_champ(qs, champ):
    return qs.aggregate(t=Coalesce(Sum(champ), Value(ZERO), output_field=MONNAIE))["t"]


def detail_par_mode(mouvements):
    """Ventes et remboursements (net), détaillés par mode de paiement, pour un queryset de MouvementCaisse
    (une session, ou plusieurs sessions pour une vue globale)."""
    lignes = (
        mouvements.filter(type_mouvement__in=[TypeMouvementCaisse.VENTE, TypeMouvementCaisse.REMBOURSEMENT])
        .values("mode_paiement_id", "mode_paiement__nom", "mode_paiement__type", "type_mouvement")
        .annotate(montant=Coalesce(Sum("montant"), Value(ZERO), output_field=MONNAIE))
    )
    par_mode = {}
    for ligne in lignes:
        cle = ligne["mode_paiement_id"]
        entree = par_mode.setdefault(cle, {
            "mode_paiement": cle, "mode_paiement_nom": ligne["mode_paiement__nom"],
            "mode_paiement_type": ligne["mode_paiement__type"], "ventes": ZERO, "remboursements": ZERO,
        })
        if ligne["type_mouvement"] == TypeMouvementCaisse.VENTE:
            entree["ventes"] += ligne["montant"]
        else:
            entree["remboursements"] += ligne["montant"]
    resultat = list(par_mode.values())
    for entree in resultat:
        entree["net"] = entree["ventes"] - entree["remboursements"]
    resultat.sort(key=lambda e: e["mode_paiement_nom"])
    return resultat


@transaction.atomic
def ouvrir_session(*, utilisateur, caisse_id, montant_initial):
    caisse = Caisse.objects.select_for_update().filter(pk=caisse_id).first()
    if caisse is None or not caisse.active:
        raise ErreurMetier("Caisse introuvable ou désactivée.")
    if montant_initial < 0:
        raise ErreurMetier("Le montant initial ne peut pas être négatif.")
    if SessionCaisse.objects.filter(caisse=caisse, statut=StatutSession.OUVERTE).exists():
        raise ErreurMetier("Une session est déjà ouverte sur cette caisse.")
    if SessionCaisse.objects.filter(caissier=utilisateur, statut=StatutSession.OUVERTE).exists():
        raise ErreurMetier("Vous avez déjà une session ouverte : clôturez-la avant d'en ouvrir une autre.")
    session = SessionCaisse.objects.create(caissier=utilisateur, caisse=caisse, montant_initial=montant_initial)
    enregistrer_audit(utilisateur, "OUVERTURE", "SessionCaisse", session.pk, reference=str(session),
                      nouvelle={"caisse": caisse.nom, "montant_initial": str(montant_initial)})
    return session


def calculer_resume(session):
    """Chiffres de la session, recalculés à partir des mouvements (immuables)."""
    mouvements = session.mouvements.all()
    ventes = mouvements.filter(type_mouvement=TypeMouvementCaisse.VENTE)
    ventes_especes = _somme(ventes.filter(mode_paiement__type=TypeModePaiement.ESPECES))
    ventes_autres = _somme(ventes.exclude(mode_paiement__type=TypeModePaiement.ESPECES))
    remboursements_especes = _somme(
        mouvements.filter(type_mouvement=TypeMouvementCaisse.REMBOURSEMENT, mode_paiement__type=TypeModePaiement.ESPECES)
    )
    entrees = _somme(mouvements.filter(type_mouvement=TypeMouvementCaisse.ENTREE_MANUELLE))
    sorties = _somme(mouvements.filter(type_mouvement=TypeMouvementCaisse.SORTIE_MANUELLE))
    from apps.ventes.models import RetourVente, Vente

    ventes_valides = Vente.objects.filter(session=session, statut="VALIDEE")
    total_ventes = ventes_valides.aggregate(
        t=Coalesce(Sum("total"), Value(ZERO), output_field=DecimalField(max_digits=16, decimal_places=2))
    )["t"]
    if session.statut == StatutSession.FERMEE:
        total_ventes = session.total_ventes
    attendu = session.montant_initial + ventes_especes + entrees - remboursements_especes - sorties
    retours = RetourVente.objects.filter(session=session)
    annulees = Vente.objects.filter(session=session, statut="ANNULEE")
    return {
        "nombre_annulations": annulees.count(),
        "total_annulations": _somme_champ(annulees, "total"),
        "nombre_ventes": ventes_valides.count(),
        "total_ventes": total_ventes,
        "total_especes": ventes_especes,
        "total_autres_paiements": ventes_autres,
        "remboursements_especes": remboursements_especes,
        "nombre_retours": retours.count(),
        "total_retours": _somme_champ(retours, "total"),
        "entrees_manuelles": entrees,
        "sorties_manuelles": sorties,
        "montant_attendu": attendu,
        "par_mode": detail_par_mode(mouvements),
    }


@transaction.atomic
def fermer_session(session_id, utilisateur, montant_reel, note=""):
    session = SessionCaisse.objects.select_for_update().get(pk=session_id)
    if session.statut != StatutSession.OUVERTE:
        raise ErreurMetier("Cette session est déjà clôturée.")
    if session.caissier_id != utilisateur.pk and not a_droit(utilisateur, "approbation"):
        raise ErreurMetier("Seul le caissier de la session (ou un administrateur) peut la clôturer.")
    if montant_reel < 0:
        raise ErreurMetier("Le montant compté ne peut pas être négatif.")
    resume = calculer_resume(session)
    session.total_ventes = resume["total_ventes"]
    session.total_especes = resume["total_especes"]
    session.total_autres_paiements = resume["total_autres_paiements"]
    session.montant_attendu = resume["montant_attendu"]
    session.montant_reel = montant_reel
    session.ecart = montant_reel - resume["montant_attendu"]
    session.date_fermeture = timezone.now()
    session.statut = StatutSession.FERMEE
    session.note = note[:255]
    session.save()
    enregistrer_audit(utilisateur, "CLOTURE", "SessionCaisse", session.pk, reference=str(session),
                      nouvelle={"montant_attendu": str(session.montant_attendu), "montant_reel": str(montant_reel),
                                "ecart": str(session.ecart)})
    return session


@transaction.atomic
def ajouter_mouvement_manuel(*, session_id, utilisateur, type_mouvement, montant, motif):
    if type_mouvement not in (TypeMouvementCaisse.ENTREE_MANUELLE, TypeMouvementCaisse.SORTIE_MANUELLE):
        raise ErreurMetier("Type de mouvement manuel invalide.")
    if not motif or not motif.strip():
        raise ErreurMetier("Un motif est obligatoire pour toute opération manuelle.")
    if montant <= 0:
        raise ErreurMetier("Le montant doit être supérieur à zéro.")
    session = SessionCaisse.objects.select_for_update().get(pk=session_id)
    if session.statut != StatutSession.OUVERTE:
        raise ErreurMetier("La session est clôturée.")
    especes = ModePaiement.objects.filter(type=TypeModePaiement.ESPECES, actif=True).first()
    if especes is None:
        raise ErreurMetier("Aucun mode de paiement « Espèces » n'est configuré.")
    if type_mouvement == TypeMouvementCaisse.SORTIE_MANUELLE:
        attendu = calculer_resume(session)["montant_attendu"]
        if montant > attendu:
            raise ErreurMetier(f"Sortie supérieure à l'espèce attendue en caisse ({attendu}).")
    return MouvementCaisse.objects.create(
        session=session, type_mouvement=type_mouvement, mode_paiement=especes, montant=montant,
        motif=motif.strip()[:255], utilisateur=utilisateur,
    )


def montant_a_verser(session):
    """Espèces que le caissier doit remettre : espèces comptées à la clôture moins le fond de caisse (jamais négatif)."""
    return max((session.montant_reel or ZERO) - session.montant_initial, ZERO)


def sessions_a_verser():
    """Sessions clôturées dont les espèces n'ont pas encore fait l'objet d'un versement validé."""
    deja = Versement.objects.filter(statut=StatutVersement.VALIDE).values("session_id")
    qs = (SessionCaisse.objects.filter(statut=StatutSession.FERMEE).exclude(pk__in=deja)
          .select_related("caissier", "caisse").order_by("-date_fermeture", "-id"))
    return [(s, montant_a_verser(s)) for s in qs if montant_a_verser(s) > 0]


@transaction.atomic
def creer_versement(*, utilisateur, session_id, montant_verse, note=""):
    """Enregistre la remise des espèces d'une session clôturée (réservé au propriétaire par la vue)."""
    session = SessionCaisse.objects.select_for_update().filter(pk=session_id).first()
    if session is None:
        raise ErreurMetier("Session introuvable.")
    if session.statut != StatutSession.FERMEE:
        raise ErreurMetier("Seule une session clôturée peut faire l'objet d'un versement.")
    if Versement.objects.filter(session=session, statut=StatutVersement.VALIDE).exists():
        raise ErreurMetier("Cette session a déjà un versement validé.")
    montant_verse = Decimal(montant_verse)
    if montant_verse < 0:
        raise ErreurMetier("Le montant versé ne peut pas être négatif.")
    attendu = montant_a_verser(session)
    ecart = montant_verse - attendu
    note = (note or "").strip()
    if ecart != 0 and not note:
        raise ErreurMetier("Un écart existe entre le montant attendu et le montant versé : précisez-en la raison dans la note.")
    versement = Versement.objects.create(
        reference=prochaine_reference("VER"), session=session, montant_attendu=attendu, montant_verse=montant_verse,
        ecart=ecart, recu_par=utilisateur, note=note[:255],
    )
    enregistrer_audit(utilisateur, "CREATION", "Versement", versement.pk, reference=versement.reference,
                      nouvelle={"session": session.pk, "montant_attendu": str(attendu), "montant_verse": str(montant_verse),
                                "ecart": str(ecart)})
    return versement


@transaction.atomic
def annuler_versement(versement_id, utilisateur, motif):
    if not motif or not motif.strip():
        raise ErreurMetier("Un motif d'annulation est obligatoire.")
    versement = Versement.objects.select_for_update().get(pk=versement_id)
    if versement.statut != StatutVersement.VALIDE:
        raise ErreurMetier("Ce versement est déjà annulé.")
    versement.statut = StatutVersement.ANNULE
    versement.date_annulation = timezone.now()
    versement.annule_par = utilisateur
    versement.motif_annulation = motif.strip()[:255]
    versement.save(update_fields=["statut", "date_annulation", "annule_par", "motif_annulation"])
    enregistrer_audit(utilisateur, "ANNULATION", "Versement", versement.pk, reference=versement.reference,
                      ancienne={"statut": "VALIDE"}, nouvelle={"statut": "ANNULE", "motif": versement.motif_annulation})
    return versement
