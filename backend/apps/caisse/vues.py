from decimal import Decimal

from django.db.models import Sum
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.commun.droits import a_droit
from apps.commun.exceptions import ErreurMetier
from apps.commun.parametres import exiger_parametre_actif, identite_documents
from apps.commun.utilitaires import lire_date
from apps.commun.vues_base import ViewSetGestion

from . import services
from .models import Caisse, ModePaiement, SessionCaisse, StatutSession, StatutVersement, Versement
from .serializers import (
    AnnulerVersementSerializer, CaisseSerializer, CreerVersementSerializer, FermerSessionSerializer,
    ModePaiementSerializer, MouvementCaisseSerializer, VersementSerializer,
    MouvementManuelSerializer, OuvrirSessionSerializer, SessionCaisseSerializer,
)


class ModePaiementViewSet(ViewSetGestion):
    queryset = ModePaiement.objects.all()
    serializer_class = ModePaiementSerializer
    module = "administration"
    lecture_libre = True
    search_fields = ["nom"]


class CaisseViewSet(ViewSetGestion):
    queryset = Caisse.objects.select_related("depot")
    serializer_class = CaisseSerializer
    module = "administration"
    lecture_libre = True
    search_fields = ["nom", "depot__nom"]


class SessionCaisseViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SessionCaisseSerializer
    module = "caisse"
    search_fields = ["caissier__nom", "caissier__prenom", "caisse__nom"]
    ordering_fields = ["date_ouverture", "date_fermeture", "montant_attendu", "ecart", "statut"]
    ordering = ["-date_ouverture", "-id"]

    def get_queryset(self):
        qs = SessionCaisse.objects.select_related("caissier", "caisse__depot")
        utilisateur = self.request.user
        if not a_droit(self.request, "voir_tout"):
            qs = qs.filter(caissier=utilisateur)
        p = self.request.query_params
        for parametre, champ in (("caissier", "caissier_id"), ("caisse", "caisse_id"), ("statut", "statut")):
            if p.get(parametre):
                qs = qs.filter(**{champ: p[parametre]})
        debut, fin = lire_date(p.get("date_debut")), lire_date(p.get("date_fin"))
        if debut:
            qs = qs.filter(date_ouverture__date__gte=debut)
        if fin:
            qs = qs.filter(date_ouverture__date__lte=fin)
        return qs

    def create(self, request):
        """Ouvre une session de caisse pour l'utilisateur connecté."""
        serializer = OuvrirSessionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = services.ouvrir_session(
            utilisateur=request.user, caisse_id=serializer.validated_data["caisse"].pk,
            montant_initial=serializer.validated_data["montant_initial"],
        )
        return Response(self.get_serializer(session).data, status=201)

    @action(detail=False, methods=["get"], url_path="actuelle")
    def actuelle(self, request):
        session = self.get_queryset().filter(caissier=request.user, statut=StatutSession.OUVERTE).first()
        return Response({"session": self.get_serializer(session).data if session else None})

    @action(detail=True, methods=["post"], url_path="fermer")
    def fermer(self, request, pk=None):
        self.get_object()
        serializer = FermerSessionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session = services.fermer_session(
            pk, request.user, serializer.validated_data["montant_reel"], serializer.validated_data.get("note", "")
        )
        return Response(self.get_serializer(session).data)

    @action(detail=True, methods=["get"], url_path="impression")
    def impression(self, request, pk=None):
        """Données d'un état de session à imprimer : identité de la pharmacie + mouvements.
        À part de la liste (le logo et l'en-tête sont lourds) ; un vendeur ne peut imprimer que ses sessions."""
        session = self.get_object()
        qs = session.mouvements.select_related("mode_paiement", "utilisateur", "vente").order_by("date_mouvement", "id")
        return Response({"pharmacie": identite_documents(), "mouvements": MouvementCaisseSerializer(qs, many=True).data})

    @action(detail=True, methods=["get", "post"], url_path="mouvements")
    def mouvements(self, request, pk=None):
        session = self.get_object()
        if request.method == "POST":
            exiger_parametre_actif("entree_sortie_manuelle_active", "Les entrées et sorties manuelles de caisse sont désactivées dans les paramètres.")
            if session.caissier_id != request.user.pk and not a_droit(request, "approbation"):
                raise ErreurMetier("Vous ne pouvez pas modifier la caisse d'un autre caissier.")
            serializer = MouvementManuelSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            d = serializer.validated_data
            mouvement = services.ajouter_mouvement_manuel(
                session_id=session.pk, utilisateur=request.user, type_mouvement=d["type_mouvement"],
                montant=d["montant"], motif=d["motif"],
            )
            return Response(MouvementCaisseSerializer(mouvement).data, status=201)
        qs = session.mouvements.select_related("mode_paiement", "utilisateur", "vente")
        return Response(MouvementCaisseSerializer(qs, many=True).data)


class VersementViewSet(viewsets.ReadOnlyModelViewSet):
    """Versements des espèces des sessions clôturées (caissier → comptable) : propriétaire uniquement.
    Jamais supprimés, seulement annulés."""

    serializer_class = VersementSerializer
    module = "versements"
    search_fields = ["reference", "note", "session__caissier__nom", "session__caissier__prenom", "session__caisse__nom"]
    ordering_fields = ["date_versement", "reference", "montant_attendu", "montant_verse", "ecart", "statut"]
    ordering = ["-date_versement", "-id"]

    def get_queryset(self):
        qs = Versement.objects.select_related("session__caissier", "session__caisse", "recu_par", "annule_par")
        p = self.request.query_params
        if p.get("statut"):
            qs = qs.filter(statut=p["statut"])
        if p.get("caissier"):
            qs = qs.filter(session__caissier_id=p["caissier"])
        debut, fin = lire_date(p.get("date_debut")), lire_date(p.get("date_fin"))
        if debut:
            qs = qs.filter(date_versement__date__gte=debut)
        if fin:
            qs = qs.filter(date_versement__date__lte=fin)
        return qs

    def list(self, request, *args, **kwargs):
        """Liste paginée + `montant_total` (versements validés) et `ecart_total`."""
        reponse = super().list(request, *args, **kwargs)
        valides = self.filter_queryset(self.get_queryset()).filter(statut=StatutVersement.VALIDE).order_by()
        somme = valides.aggregate(v=Sum("montant_verse"), e=Sum("ecart"))
        reponse.data["montant_total"] = somme["v"] or Decimal("0")
        reponse.data["ecart_total"] = somme["e"] or Decimal("0")
        return reponse

    @action(detail=False, methods=["get"], url_path="a-verser")
    def a_verser(self, request):
        """Sessions clôturées dont les espèces n'ont pas encore été versées."""
        return Response([
            {"session": s.pk, "caissier_nom": s.caissier.nom_complet, "caisse_nom": s.caisse.nom,
             "date_ouverture": s.date_ouverture, "date_fermeture": s.date_fermeture,
             "montant_initial": s.montant_initial, "montant_reel": s.montant_reel, "montant_a_verser": montant}
            for s, montant in services.sessions_a_verser()
        ])

    def create(self, request):
        serializer = CreerVersementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        versement = services.creer_versement(
            utilisateur=request.user, session_id=d["session"], montant_verse=d["montant_verse"], note=d.get("note", ""),
        )
        return Response(VersementSerializer(self.get_queryset().get(pk=versement.pk)).data, status=201)

    @action(detail=True, methods=["post"], url_path="annuler")
    def annuler(self, request, pk=None):
        self.get_object()
        serializer = AnnulerVersementSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.annuler_versement(pk, request.user, serializer.validated_data["motif"])
        return Response(VersementSerializer(self.get_queryset().get(pk=pk)).data)
