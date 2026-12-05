"""Fonctions désactivables dans les paramètres (entrées/sorties manuelles, facturation, dépenses) et annulations de la session."""
from decimal import Decimal

from rest_framework.test import APIClient

from apps.caisse.services import ouvrir_session
from apps.ventes.services import annuler_vente, creer_vente

from .test_flux import BaseTest


class TestFonctionsDesactivables(BaseTest):
    def client_pour(self, utilisateur):
        c = APIClient()
        c.force_authenticate(utilisateur)
        return c

    def regler(self, **valeurs):
        r = self.client_pour(self.admin).put("/api/parametres/", valeurs, format="json")
        self.assertEqual(r.status_code, 200, r.data)

    def modules(self, utilisateur):
        return self.client_pour(utilisateur).get("/api/auth/moi/").data["modules"]

    def test_tout_est_actif_par_defaut(self):
        modules = self.modules(self.admin)
        self.assertIn("facturation", modules)
        self.assertIn("depenses", modules)
        valeurs = {p["cle"]: p["valeur"] for p in self.client_pour(self.admin).get("/api/parametres/").data}
        for cle in ("entree_sortie_manuelle_active", "facturation_active", "depenses_active"):
            self.assertEqual(valeurs[cle], "1")

    def test_facturation_desactivee_retire_le_menu_et_refuse_l_api(self):
        self.regler(facturation_active="0")
        self.assertNotIn("facturation", self.modules(self.admin))
        self.assertNotIn("facturation", self.modules(self.caissier))
        r = self.client_pour(self.admin).get("/api/documents-vente/")
        self.assertEqual(r.status_code, 403)
        self.regler(facturation_active="1")
        self.assertEqual(self.client_pour(self.admin).get("/api/documents-vente/").status_code, 200)

    def test_depenses_desactivees_retire_le_menu_et_refuse_l_api(self):
        self.regler(depenses_active="0")
        self.assertNotIn("depenses", self.modules(self.admin))
        self.assertEqual(self.client_pour(self.admin).get("/api/depenses/").status_code, 403)
        self.regler(depenses_active="1")
        self.assertIn("depenses", self.modules(self.admin))
        self.assertEqual(self.client_pour(self.admin).get("/api/depenses/").status_code, 200)

    def test_entree_sortie_manuelle_desactivee_refuse_le_mouvement(self):
        session = ouvrir_session(utilisateur=self.caissier, caisse_id=self.caisse.pk, montant_initial=Decimal("0"))
        mouvement = {"type_mouvement": "ENTREE_MANUELLE", "montant": 50, "motif": "Fond complémentaire"}
        client = self.client_pour(self.caissier)
        self.assertEqual(client.post(f"/api/sessions-caisse/{session.pk}/mouvements/", mouvement, format="json").status_code, 201)
        self.regler(entree_sortie_manuelle_active="0")
        r = client.post(f"/api/sessions-caisse/{session.pk}/mouvements/", mouvement, format="json")
        self.assertEqual(r.status_code, 403)
        # La consultation des mouvements reste possible.
        self.assertEqual(client.get(f"/api/sessions-caisse/{session.pk}/mouvements/").status_code, 200)

    def test_seul_l_admin_modifie_ces_reglages(self):
        r = self.client_pour(self.caissier).put("/api/parametres/", {"depenses_active": "0"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_resume_de_session_compte_les_recus_annules(self):
        ouvrir_session(utilisateur=self.caissier, caisse_id=self.caisse.pk, montant_initial=Decimal("0"))
        creer_vente(utilisateur=self.caissier, articles=[{"medicament": self.med, "quantite": 1}],
                    paiements=[{"mode_paiement": self.especes, "montant": Decimal("100")}])
        annulee = creer_vente(utilisateur=self.caissier, articles=[{"medicament": self.med, "quantite": 1}],
                              paiements=[{"mode_paiement": self.bankily, "montant": Decimal("100")}])
        annuler_vente(annulee.pk, self.caissier, "Erreur de saisie")
        resume = self.client_pour(self.caissier).get("/api/sessions-caisse/actuelle/").data["session"]["resume"]
        self.assertEqual(resume["nombre_annulations"], 1)
        self.assertEqual(Decimal(str(resume["total_annulations"])), Decimal("100"))
