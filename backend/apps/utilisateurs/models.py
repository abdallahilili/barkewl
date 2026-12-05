from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from apps.commun.constantes import ADMIN, CAISSIER, MAGASINIER, ROLES  # noqa: F401


class GestionnaireUtilisateurs(BaseUserManager):
    def creer_utilisateur(self, identifiant, mot_de_passe, **extra):
        if not identifiant:
            raise ValueError("L'identifiant est obligatoire.")
        utilisateur = self.model(identifiant=identifiant, **extra)
        utilisateur.set_password(mot_de_passe)
        utilisateur.save(using=self._db)
        return utilisateur

    def get_by_natural_key(self, identifiant):
        return self.get(identifiant=identifiant)


class Utilisateur(AbstractBaseUser):
    identifiant = models.CharField(max_length=50, unique=True)
    nom = models.CharField(max_length=100)
    prenom = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    telephone = models.CharField(max_length=30, blank=True)
    # Code d'un rôle (table roles) : les quatre rôles d'origine ou un rôle créé par le propriétaire.
    role = models.CharField(max_length=20, default=CAISSIER)
    actif = models.BooleanField(default=True)
    # Code PIN (haché) du propriétaire ou du pharmacien : approuve sur place une opération sensible d'un vendeur.
    code_pin = models.CharField(max_length=128, blank=True)
    date_creation = models.DateTimeField(auto_now_add=True)

    # Noms imposés par Django / SimpleJWT, mais colonnes en français en base.
    password = models.CharField(max_length=128, db_column="mot_de_passe")
    last_login = models.DateTimeField(null=True, blank=True, db_column="derniere_connexion")

    USERNAME_FIELD = "identifiant"
    REQUIRED_FIELDS = ["nom"]
    objects = GestionnaireUtilisateurs()

    class Meta:
        db_table = "utilisateurs"
        ordering = ["nom", "prenom"]

    @property
    def is_active(self):
        return self.actif

    @property
    def nom_complet(self):
        return f"{self.prenom} {self.nom}".strip()

    def definir_code_pin(self, code):
        from django.contrib.auth.hashers import make_password

        self.code_pin = make_password(code) if code else ""

    def verifier_code_pin(self, code):
        from django.contrib.auth.hashers import check_password

        return bool(self.code_pin) and check_password(code, self.code_pin)

    def __str__(self):
        return self.nom_complet or self.identifiant


class Role(models.Model):
    """
    Rôle d'un utilisateur : un nom et des permissions (par module : « voir » / « gerer », plus quelques droits
    particuliers — voir apps/commun/droits.py). Les quatre rôles d'origine sont des rôles « système » : modifiables
    (sauf le propriétaire) mais non supprimables. Les autres sont créés par le propriétaire.
    """

    code = models.CharField(max_length=20, unique=True)
    nom = models.CharField(max_length=60, unique=True)
    description = models.CharField(max_length=255, blank=True)
    permissions = models.JSONField(default=dict, blank=True)
    systeme = models.BooleanField(default=False)
    date_creation = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "roles"
        ordering = ["-systeme", "nom"]

    def __str__(self):
        return self.nom
