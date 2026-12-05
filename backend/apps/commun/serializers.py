from rest_framework import serializers

from .droits import a_droit


class MasquerPrixAchatMixin:
    """Le vendeur et le pharmacien ne voient ni les prix d'achat ni les valeurs de stock."""

    champs_prix_achat = ("prix_achat", "valeur_stock")

    def to_representation(self, instance):
        donnees = super().to_representation(instance)
        requete = self.context.get("request")
        if requete and not a_droit(requete, "prix_achat"):
            for champ in self.champs_prix_achat:
                donnees.pop(champ, None)
        return donnees


class JournalAuditSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    date_action = serializers.DateTimeField()
    utilisateur = serializers.SerializerMethodField()
    action = serializers.CharField()
    entite = serializers.CharField()
    entite_id = serializers.CharField()
    reference = serializers.CharField()
    ancienne_valeur = serializers.JSONField()
    nouvelle_valeur = serializers.JSONField()
    description = serializers.CharField()

    def get_utilisateur(self, obj):
        return obj.utilisateur.nom_complet if obj.utilisateur else ""
