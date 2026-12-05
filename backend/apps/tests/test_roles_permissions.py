"""Rôles personnalisés : permissions par module (Voir / Gérer), droits particuliers, rôles d'origine modifiables."""
from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from apps.caisse.services import fermer_session, ouvrir_session
from apps.utilisateurs.models import Role, Utilisateur

from .test_flux import BaseTest


def etat_offre(offre):
    return {"statut": "ACTIVE", "lecture_seule": False, "message": "", "offre": offre}


class BasePermissions(BaseTest):
    def setUp(self):
        super().setUp()
        cache.clear()

    def client_pour(self, utilisateur):
        c = APIClient()
        c.force_authenticate(utilisateur)
        return c

    def creer_role(self, nom, permissions, description=""):
        r = self.client_pour(self.admin).post("/api/roles/", {"nom": nom, "description": description, "permissions": permissions}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def utilisateur_avec_role(self, identifiant, code):
        return Utilisateur.objects.creer_utilisateur(identifiant, "motdepasse1", nom=identifiant.title(), role=code)


class TestRolesPersonnalises(BasePermissions):
    def test_les_roles_d_origine_existent(self):
        codes = set(Role.objects.filter(systeme=True).values_list("code", flat=True))
        self.assertEqual(codes, {"ADMIN", "PHARMACIEN", "CAISSIER", "MAGASINIER"})

    def test_comptable_voit_ses_modules_et_pas_les_autres(self):
        role = self.creer_role("Comptable", {"versements": "gerer", "depenses": "gerer", "rapports": "voir", "tableau_de_bord": "voir", "caisse": "voir"})
        compta = self.utilisateur_avec_role("compta", role["code"])
        c = self.client_pour(compta)
        moi = c.get("/api/auth/moi/").data
        self.assertEqual(set(moi["modules"]), {"versements", "depenses", "rapports", "tableau_de_bord", "caisse"})
        self.assertEqual(moi["role_nom"], "Comptable")
        self.assertEqual(c.get("/api/versements/").status_code, 200)
        self.assertEqual(c.get("/api/depenses/").status_code, 200)
        self.assertEqual(c.get("/api/ventes/").status_code, 403)
        self.assertEqual(c.get("/api/achats/").status_code, 403)
        self.assertEqual(c.get("/api/utilisateurs/").status_code, 403)
        self.assertEqual(c.get("/api/roles/").status_code, 403)

    def test_voir_est_en_lecture_seule(self):
        role = self.creer_role("Lecteur caisse", {"caisse": "voir"})
        lecteur = self.utilisateur_avec_role("lecteur", role["code"])
        c = self.client_pour(lecteur)
        self.assertEqual(c.get("/api/sessions-caisse/").status_code, 200)
        r = c.post("/api/sessions-caisse/", {"caisse": self.caisse.pk, "montant_initial": 0}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_gerer_permet_d_ecrire(self):
        role = self.creer_role("Caisse seule", {"caisse": "gerer"})
        u = self.utilisateur_avec_role("caisseseule", role["code"])
        r = self.client_pour(u).post("/api/sessions-caisse/", {"caisse": self.caisse.pk, "montant_initial": 0}, format="json")
        self.assertEqual(r.status_code, 201, r.data)

    def test_les_donnees_des_autres_exigent_voir_tout(self):
        session = ouvrir_session(utilisateur=self.caissier, caisse_id=self.caisse.pk, montant_initial=Decimal("0"))
        fermer_session(session.pk, self.caissier, Decimal("0"))
        sans = self.utilisateur_avec_role("sanstout", self.creer_role("Voit ses sessions", {"caisse": "voir"})["code"])
        avec = self.utilisateur_avec_role("avectout", self.creer_role("Voit toutes les sessions", {"caisse": "voir", "voir_tout": True})["code"])
        self.assertEqual(self.client_pour(sans).get("/api/sessions-caisse/").data["total"], 0)
        self.assertEqual(self.client_pour(avec).get("/api/sessions-caisse/").data["total"], 1)

    def test_droit_prix_achat(self):
        sans = self.utilisateur_avec_role("sansprix", self.creer_role("Lots sans prix", {"lots": "voir", "medicaments": "voir"})["code"])
        avec = self.utilisateur_avec_role("avecprix", self.creer_role("Lots avec prix", {"lots": "voir", "medicaments": "voir", "prix_achat": True})["code"])
        r1 = self.client_pour(sans).get(f"/api/lots/{self.lot_long.pk}/")
        r2 = self.client_pour(avec).get(f"/api/lots/{self.lot_long.pk}/")
        self.assertEqual((r1.status_code, r2.status_code), (200, 200))
        self.assertNotIn("prix_achat", r1.data)
        self.assertIn("prix_achat", r2.data)

    def test_droit_approbation_et_pin(self):
        role = self.creer_role("Superviseur", {"ventes": "gerer", "approbation": True})
        sup = self.utilisateur_avec_role("superviseur", role["code"])
        c = self.client_pour(self.admin)
        r = c.post(f"/api/utilisateurs/{sup.pk}/definir-pin/", {"code_pin": "1357"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertTrue(r.data["pin_defini"])
        # Un rôle sans le droit n'a pas de PIN.
        r = c.post(f"/api/utilisateurs/{self.caissier.pk}/definir-pin/", {"code_pin": "1357"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_modifier_un_role_d_origine(self):
        role = Role.objects.get(code="CAISSIER")
        c = self.client_pour(self.admin)
        self.assertEqual(self.client_pour(self.caissier).get("/api/documents-vente/").status_code, 200)
        permissions = {k: v for k, v in role.permissions.items() if k != "facturation"}
        r = c.patch(f"/api/roles/{role.pk}/", {"permissions": permissions}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(self.client_pour(self.caissier).get("/api/documents-vente/").status_code, 403)
        self.assertNotIn("facturation", self.client_pour(self.caissier).get("/api/auth/moi/").data["modules"])

    def test_le_proprietaire_est_verrouille(self):
        role = Role.objects.get(code="ADMIN")
        r = self.client_pour(self.admin).patch(f"/api/roles/{role.pk}/", {"permissions": {"ventes": "voir"}}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client_pour(self.admin).get("/api/versements/").status_code, 200)

    def test_suppression(self):
        role = self.creer_role("Temporaire", {"depenses": "voir"})
        u = self.utilisateur_avec_role("temp", role["code"])
        c = self.client_pour(self.admin)
        self.assertEqual(c.delete(f"/api/roles/{role['id']}/").status_code, 400, "encore attribué")
        u.role = "CAISSIER"
        u.save()
        self.assertEqual(c.delete(f"/api/roles/{role['id']}/").status_code, 204)
        systeme = Role.objects.get(code="MAGASINIER")
        self.assertEqual(c.delete(f"/api/roles/{systeme.pk}/").status_code, 400)

    def test_nom_unique_et_permissions_valides(self):
        self.creer_role("Doublon", {"depenses": "voir"})
        c = self.client_pour(self.admin)
        self.assertEqual(c.post("/api/roles/", {"nom": "doublon", "permissions": {}}, format="json").status_code, 400)
        self.assertEqual(c.post("/api/roles/", {"nom": "Piratage", "permissions": {"inexistant": "gerer"}}, format="json").status_code, 400)

    def test_un_utilisateur_ne_peut_pas_avoir_un_role_inconnu(self):
        r = self.client_pour(self.admin).post("/api/utilisateurs/", {"identifiant": "x1", "nom": "X", "role": "FANTOME", "mot_de_passe": "motdepasse1"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_le_catalogue_liste_les_modules(self):
        r = self.client_pour(self.admin).get("/api/roles/catalogue/")
        self.assertEqual(r.status_code, 200)
        codes = [m["code"] for m in r.data["modules"]]
        self.assertIn("versements", codes)
        self.assertEqual({d["code"] for d in r.data["droits"]}, {"prix_achat", "approbation", "voir_tout"})


@override_settings(LICENCE_OBLIGATOIRE=True)
class TestRolesEtOffres(BasePermissions):
    def offre(self, code):
        return mock.patch("apps.licence.services.etat_licence", return_value=etat_offre(code)), \
            mock.patch("apps.licence.middleware.etat_licence", return_value=etat_offre(code))

    def test_roles_personnalises_hors_offre_essentiel(self):
        p1, p2 = self.offre("ESSENTIEL")
        with p1, p2:
            r = self.client_pour(self.admin).post("/api/roles/", {"nom": "Comptable", "permissions": {"depenses": "gerer"}}, format="json")
            self.assertEqual((r.status_code, r.data["code"]), (403, "offre"))

    def test_roles_personnalises_en_offre_pro(self):
        p1, p2 = self.offre("PRO")
        with p1, p2:
            r = self.client_pour(self.admin).post("/api/roles/", {"nom": "Comptable", "permissions": {"depenses": "gerer"}}, format="json")
            self.assertEqual(r.status_code, 201, r.data)
