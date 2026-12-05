"""Versements : remise des espèces d'une session clôturée au comptable / propriétaire (réservé au propriétaire)."""
from decimal import Decimal

from rest_framework.test import APIClient

from apps.caisse.models import Versement
from apps.caisse.services import fermer_session, ouvrir_session

from .test_flux import BaseTest


class TestVersements(BaseTest):
    def client_pour(self, utilisateur):
        c = APIClient()
        c.force_authenticate(utilisateur)
        return c

    def session_cloturee(self, fond="200", compte="1000"):
        s = ouvrir_session(utilisateur=self.caissier, caisse_id=self.caisse.pk, montant_initial=Decimal(fond))
        return fermer_session(s.pk, self.caissier, Decimal(compte))

    def test_reserve_au_proprietaire(self):
        session = self.session_cloturee()
        for utilisateur in (self.caissier, self.magasinier):
            c = self.client_pour(utilisateur)
            self.assertEqual(c.get("/api/versements/").status_code, 403)
            self.assertEqual(c.post("/api/versements/", {"session": session.pk, "montant_verse": "800"}, format="json").status_code, 403)
        self.assertIn("versements", self.client_pour(self.admin).get("/api/auth/moi/").data["modules"])
        self.assertNotIn("versements", self.client_pour(self.caissier).get("/api/auth/moi/").data["modules"])

    def test_a_verser_exclut_le_fond_de_caisse_et_les_sessions_ouvertes(self):
        session = self.session_cloturee(fond="200", compte="1000")
        r = self.client_pour(self.admin).get("/api/versements/a-verser/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data), 1)
        self.assertEqual(r.data[0]["session"], session.pk)
        self.assertEqual(Decimal(str(r.data[0]["montant_a_verser"])), Decimal("800"))

    def test_versement_exact_puis_la_session_n_est_plus_a_verser(self):
        session = self.session_cloturee()
        c = self.client_pour(self.admin)
        r = c.post("/api/versements/", {"session": session.pk, "montant_verse": "800"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Decimal(str(r.data["montant_attendu"])), Decimal("800"))
        self.assertEqual(Decimal(str(r.data["ecart"])), Decimal("0"))
        self.assertTrue(r.data["reference"].startswith("VER-"))
        self.assertEqual(c.get("/api/versements/a-verser/").data, [])
        # Un second versement validé sur la même session est refusé.
        r2 = c.post("/api/versements/", {"session": session.pk, "montant_verse": "800"}, format="json")
        self.assertEqual(r2.status_code, 400)

    def test_ecart_exige_une_note(self):
        session = self.session_cloturee()
        c = self.client_pour(self.admin)
        r = c.post("/api/versements/", {"session": session.pk, "montant_verse": "750"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = c.post("/api/versements/", {"session": session.pk, "montant_verse": "750", "note": "50 MRU manquants"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Decimal(str(r.data["ecart"])), Decimal("-50"))

    def test_session_ouverte_refusee(self):
        s = ouvrir_session(utilisateur=self.caissier, caisse_id=self.caisse.pk, montant_initial=Decimal("100"))
        r = self.client_pour(self.admin).post("/api/versements/", {"session": s.pk, "montant_verse": "100"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_annulation_remet_la_session_a_verser_et_jamais_de_suppression(self):
        session = self.session_cloturee()
        c = self.client_pour(self.admin)
        v = c.post("/api/versements/", {"session": session.pk, "montant_verse": "800"}, format="json").data
        self.assertEqual(c.post(f"/api/versements/{v['id']}/annuler/", {"motif": ""}, format="json").status_code, 400)
        r = c.post(f"/api/versements/{v['id']}/annuler/", {"motif": "Erreur de saisie"}, format="json")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data["statut"], "ANNULE")
        self.assertEqual(len(c.get("/api/versements/a-verser/").data), 1)
        self.assertEqual(c.post(f"/api/versements/{v['id']}/annuler/", {"motif": "Encore"}, format="json").status_code, 400)
        self.assertEqual(c.delete(f"/api/versements/{v['id']}/").status_code, 405)
        self.assertTrue(Versement.objects.filter(pk=v["id"]).exists())
        # Un nouveau versement est de nouveau possible.
        self.assertEqual(c.post("/api/versements/", {"session": session.pk, "montant_verse": "800"}, format="json").status_code, 201)

    def test_total_ne_compte_que_les_versements_valides(self):
        s1 = self.session_cloturee(fond="0", compte="500")
        s2 = self.session_cloturee(fond="0", compte="300")
        c = self.client_pour(self.admin)
        v1 = c.post("/api/versements/", {"session": s1.pk, "montant_verse": "500"}, format="json").data
        c.post("/api/versements/", {"session": s2.pk, "montant_verse": "300"}, format="json")
        c.post(f"/api/versements/{v1['id']}/annuler/", {"motif": "Doublon"}, format="json")
        r = c.get("/api/versements/")
        self.assertEqual(Decimal(str(r.data["montant_total"])), Decimal("300"))


class TestImpressionSession(BaseTest):
    def client_pour(self, utilisateur):
        c = APIClient()
        c.force_authenticate(utilisateur)
        return c

    def test_donnees_d_impression_de_la_session(self):
        s = ouvrir_session(utilisateur=self.caissier, caisse_id=self.caisse.pk, montant_initial=Decimal("100"))
        self.vendre(2, paiement=[{"mode_paiement": self.especes, "montant": Decimal("200")}])
        r = self.client_pour(self.caissier).get(f"/api/sessions-caisse/{s.pk}/impression/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIn("nom", r.data["pharmacie"])
        self.assertEqual(len(r.data["mouvements"]), 1)
        self.assertEqual(r.data["mouvements"][0]["type_mouvement"], "VENTE")

    def test_un_vendeur_n_imprime_pas_la_session_d_un_autre(self):
        s = ouvrir_session(utilisateur=self.caissier, caisse_id=self.caisse.pk, montant_initial=Decimal("0"))
        from apps.utilisateurs.models import Utilisateur
        from apps.commun.constantes import CAISSIER

        autre = Utilisateur.objects.creer_utilisateur("autre", "motdepasse1", nom="Autre", role=CAISSIER)
        self.assertEqual(self.client_pour(autre).get(f"/api/sessions-caisse/{s.pk}/impression/").status_code, 404)
        self.assertEqual(self.client_pour(self.admin).get(f"/api/sessions-caisse/{s.pk}/impression/").status_code, 200)


class TestImpressionTransfert(BaseTest):
    def test_donnees_d_impression_du_transfert(self):
        from apps.commun.references import prochaine_reference
        from apps.stock.models import LigneTransfert, Transfert

        t = Transfert.objects.create(reference=prochaine_reference("TRF"), utilisateur=self.magasinier,
                                     depot_source=self.depot, depot_destination=self.magasin)
        LigneTransfert.objects.create(transfert=t, lot=self.lot_long, quantite=8)
        c = APIClient()
        c.force_authenticate(self.magasinier)
        r = c.get(f"/api/transferts/{t.pk}/impression/")
        self.assertEqual(r.status_code, 200, r.data)
        self.assertIn("nom", r.data["pharmacie"])
        c.force_authenticate(self.caissier)
        self.assertEqual(c.get(f"/api/transferts/{t.pk}/impression/").status_code, 403)
