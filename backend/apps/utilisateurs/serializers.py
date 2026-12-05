from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as ErreurValidationDjango
from rest_framework import serializers

from apps.commun.constantes import ADMIN
from apps.commun import droits
from apps.licence import offres

from .models import Role, Utilisateur


def verifier_robustesse(mot_de_passe, utilisateur=None):
    """Règles AUTH_PASSWORD_VALIDATORS ; renvoie la liste des problèmes (vide si le mot de passe convient)."""
    try:
        validate_password(mot_de_passe, utilisateur)
    except ErreurValidationDjango as erreur:
        return list(erreur.messages)
    return []


class UtilisateurSerializer(serializers.ModelSerializer):
    mot_de_passe = serializers.CharField(write_only=True, required=False, min_length=8, style={"input_type": "password"})
    nom_complet = serializers.CharField(read_only=True)
    modules = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()
    role_nom = serializers.SerializerMethodField()
    pin_defini = serializers.SerializerMethodField()

    class Meta:
        model = Utilisateur
        fields = [
            "id", "identifiant", "nom", "prenom", "nom_complet", "email", "telephone",
            "role", "role_nom", "actif", "date_creation", "mot_de_passe", "modules", "permissions", "pin_defini",
        ]
        read_only_fields = ["date_creation"]

    def _droits(self, obj):
        return droits.droits_du_role(obj.role)

    def get_modules(self, obj):
        return offres.modules_autorises(droits.modules_visibles(self._droits(obj)))

    def get_permissions(self, obj):
        return self._droits(obj)

    def get_role_nom(self, obj):
        role = Role.objects.filter(code=obj.role).first()
        return role.nom if role else obj.role

    def get_pin_defini(self, obj):
        return bool(self._droits(obj).get("approbation")) and bool(obj.code_pin)

    def validate_role(self, code):
        if not Role.objects.filter(code=code).exists():
            raise serializers.ValidationError("Rôle inconnu.")
        return code

    def validate(self, donnees):
        if self.instance is None and not donnees.get("mot_de_passe"):
            raise serializers.ValidationError({"mot_de_passe": "Le mot de passe est obligatoire."})
        if self.instance is None:
            candidat = Utilisateur(**{c: donnees.get(c, "") for c in ("identifiant", "nom", "prenom", "email")})
            problemes = verifier_robustesse(donnees["mot_de_passe"], candidat)
            if problemes:
                raise serializers.ValidationError({"mot_de_passe": problemes})
        requete = self.context.get("request")
        if self.instance and requete and self.instance.pk == requete.user.pk:
            if donnees.get("actif") is False or donnees.get("role", ADMIN) != ADMIN and self.instance.role == ADMIN:
                raise serializers.ValidationError("Vous ne pouvez pas désactiver votre compte ni retirer votre rôle de propriétaire.")

        # Limites de l'offre (licence) : rôles disponibles et nombre de comptes actifs.
        offre = offres.definition()
        role = donnees.get("role", self.instance.role if self.instance else None)
        role_change = self.instance is None or role != self.instance.role
        if role_change:
            role_modele = Role.objects.filter(code=role).first()
            personnalise = role_modele is not None and not role_modele.systeme
            autorise = offres.a_la_fonction("roles_personnalises") if personnalise else role in offre["roles"]
            if not autorise:
                libelle = role_modele.nom if role_modele else role
                raise serializers.ValidationError({"role": offres.message_hors_offre(f"le rôle « {libelle} »")})
        devient_actif = donnees.get("actif", True) and (self.instance is None or not self.instance.actif)
        if devient_actif and offre["max_utilisateurs"] is not None:
            actifs = Utilisateur.objects.filter(actif=True).count()
            if actifs >= offre["max_utilisateurs"]:
                raise serializers.ValidationError(offres.message_hors_offre(
                    f"plus de {offre['max_utilisateurs']} comptes actifs"))
        return donnees

    def create(self, donnees):
        mot_de_passe = donnees.pop("mot_de_passe")
        return Utilisateur.objects.creer_utilisateur(mot_de_passe=mot_de_passe, **donnees)

    def update(self, instance, donnees):
        donnees.pop("mot_de_passe", None)
        if not droits.droits_du_role(donnees.get("role", instance.role)).get("approbation"):
            instance.code_pin = ""          # un rôle qui n'approuve rien n'a pas de PIN
        return super().update(instance, donnees)


class ConnexionSerializer(serializers.Serializer):
    identifiant = serializers.CharField()
    mot_de_passe = serializers.CharField(style={"input_type": "password"})


class ChangerMotDePasseSerializer(serializers.Serializer):
    ancien_mot_de_passe = serializers.CharField()
    nouveau_mot_de_passe = serializers.CharField(min_length=8)


class CodePinSerializer(serializers.Serializer):
    code_pin = serializers.RegexField(r"^\d{4,6}$", error_messages={"invalid": "Le code PIN doit contenir 4 à 6 chiffres."})


class RoleSerializer(serializers.ModelSerializer):
    nombre_utilisateurs = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ["id", "code", "nom", "description", "permissions", "systeme", "nombre_utilisateurs"]
        read_only_fields = ["code", "systeme"]

    def get_nombre_utilisateurs(self, obj):
        return Utilisateur.objects.filter(role=obj.code).count()

    def validate_nom(self, nom):
        nom = (nom or "").strip()
        if not nom:
            raise serializers.ValidationError("Le nom du rôle est obligatoire.")
        doublon = Role.objects.filter(nom__iexact=nom)
        if self.instance:
            doublon = doublon.exclude(pk=self.instance.pk)
        if doublon.exists():
            raise serializers.ValidationError("Un rôle porte déjà ce nom.")
        return nom

    def validate_permissions(self, permissions):
        if not isinstance(permissions, dict):
            raise serializers.ValidationError("Permissions invalides.")
        inconnus = [c for c in permissions if c not in droits.CODES_MODULES and c not in droits.CODES_PARTICULIERS]
        if inconnus:
            raise serializers.ValidationError(f"Permission inconnue : {', '.join(inconnus)}.")
        return droits.normaliser(permissions)

    def validate(self, donnees):
        if self.instance and self.instance.code == ADMIN:
            raise serializers.ValidationError("Le rôle Propriétaire a tous les droits et ne peut pas être modifié.")
        return donnees
