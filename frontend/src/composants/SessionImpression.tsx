import { Printer } from 'lucide-react'
import { useEffect, useState } from 'react'
import { langueCourante, t } from '../i18n'
import { api } from '../services/api'
import type { ImpressionSession, SessionCaisse } from '../types'
import { LangueBon, libelleBon } from '../utilitaires/bonCommande'
import { extraireErreur } from '../utilitaires/erreurs'
import { formaterDateHeure, formaterMontant, libelleDeviseBilingue, libelleDeviseVers } from '../utilitaires/formatage'
import { totalSession } from '../utilitaires/session'
import { Bilingue } from './Bilingue'
import { EnTeteDocument } from './EnTeteDocument'
import { Chargement, MessageErreur } from './EnTetePage'
import { Modale } from './Modale'
import { PiedLogiciel } from './PiedLogiciel'

const LANGUES: { cle: LangueBon; libelle: string }[] = [
  { cle: 'fr', libelle: 'Français' }, { cle: 'ar', libelle: 'العربية' }, { cle: 'bilingue', libelle: 'Français / العربية' },
]

/** Aperçu imprimable d'une session de caisse (en cours ou clôturée) : chiffres, détail par mode de paiement et journal
 * des mouvements, avec l'en-tête de la pharmacie. Imprimer / enregistrer en PDF avec l'impression du navigateur. */
export function SessionImpression({ session, onFermer }: { session: SessionCaisse | null; onFermer: () => void }) {
  const [langue, setLangue] = useState<LangueBon>(langueCourante())
  const [donnees, setDonnees] = useState<ImpressionSession | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    if (!session) { setDonnees(null); return }
    setLangue(langueCourante()); setErreur(null); setDonnees(null)
    let annule = false
    api.get<ImpressionSession>(`/sessions-caisse/${session.id}/impression/`)
      .then((r) => { if (!annule) setDonnees(r.data) })
      .catch((e) => { if (!annule) setErreur(extraireErreur(e)) })
    return () => { annule = true }
  }, [session])

  const L = ({ texte }: { texte: string }) => <Bilingue texte={texte} langue={langue} />

  const r = session?.resume
  const ferme = session?.statut === 'FERMEE'
  const devise = donnees?.pharmacie.devise ?? 'MRU'
  const libelleDevise = langue === 'bilingue' ? libelleDeviseBilingue(devise) : libelleDeviseVers(devise, langue)
  const montant = (n: number | string | null | undefined) => formaterMontant(n)

  const lignes: { texte: string; valeur: string; fort?: boolean }[] = !r || !session ? [] : [
    { texte: 'Fond de caisse', valeur: montant(session.montant_initial) },
    { texte: 'Ventes', valeur: `${montant(r.total_ventes)} (${r.nombre_ventes})` },
    { texte: 'Encaissé en espèces', valeur: montant(r.total_especes) },
    { texte: 'Autres paiements', valeur: montant(r.total_autres_paiements) },
    { texte: 'Remboursements (espèces)', valeur: montant(r.remboursements_especes) },
    { texte: 'Retours clients', valeur: `${montant((r.total_retours ?? 0) + (r.total_annulations ?? 0))} (${(r.nombre_retours ?? 0) + (r.nombre_annulations ?? 0)})` },
    { texte: 'Entrées manuelles', valeur: montant(r.entrees_manuelles) },
    { texte: 'Sorties manuelles', valeur: montant(r.sorties_manuelles) },
    { texte: 'Espèces attendues', valeur: montant(r.montant_attendu), fort: true },
    ...(ferme ? [
      { texte: 'Espèces comptées', valeur: montant(session.montant_reel), fort: true },
      { texte: 'Écart', valeur: `${(session.ecart ?? 0) > 0 ? '+' : ''}${montant(session.ecart)}`, fort: true },
    ] : []),
  ]

  return (
    <Modale ouverte={!!session} titre={session ? `${libelleBon(langueCourante(), 'Session de caisse')} n° ${session.id}` : ''} onFermer={onFermer} largeur="grande"
      pied={<>
        <button className="btn-secondaire" onClick={onFermer}>{t('Fermer')}</button>
        <button className="btn-primaire" disabled={!donnees} onClick={() => window.print()}><Printer size={16} /> {' '}{t('Imprimer / PDF')}</button>
      </>}>
      {session && r && (
        <>
          <div className="sans-impression mb-3 space-y-2 text-sm">
            <MessageErreur message={erreur} />
            <div className="flex items-center gap-2">
              <span className="text-slate-600">{t('Langue du document :')}</span>
              <div className="inline-flex overflow-hidden rounded-md border border-slate-300">
                {LANGUES.map((choix) => (
                  <button key={choix.cle} type="button" onClick={() => setLangue(choix.cle)}
                    className={`px-3 py-1.5 ${langue === choix.cle ? 'bg-marque-600 font-medium text-white' : 'bg-white text-slate-700 hover:bg-slate-50'}`}>{choix.libelle}</button>
                ))}
              </div>
            </div>
            <p className="text-xs text-slate-500">{t('Pour un PDF : choisissez « Enregistrer au format PDF » comme imprimante dans la fenêtre d\'impression.')}</p>
          </div>

          {!donnees && !erreur && <Chargement />}
          {donnees && (
            <div className="zone-impression impression-multipage w-full bg-white text-black" dir={langue === 'ar' ? 'rtl' : 'ltr'}>
              <style>{`
                @media print {
                  @page { size: A4 portrait; margin: 8mm; }
                }
              `}</style>
              <div className="recu-conteneur">
                <div className="recu-cadre recu-cadre--pleine-page">
                  <EnTeteDocument identite={donnees.pharmacie} depot={session.depot_nom} />

                  <h2 className="my-3 text-center text-lg font-bold">
                    <L texte="Session de caisse" /> <bdi>n° {session.id}</bdi>
                  </h2>

                  <div className="recu-info-grille">
                    <div className="recu-info-col">
                      <div className="recu-info-ligne"><span className="recu-info-label"><L texte="Caisse" /> :</span><span className="recu-info-valeur">{session.caisse_nom}</span></div>
                      <div className="recu-info-ligne"><span className="recu-info-label"><L texte="Caissier" /> :</span><span className="recu-info-valeur">{session.caissier_nom}</span></div>
                    </div>
                    <div className="recu-info-col">
                      <div className="recu-info-ligne"><span className="recu-info-label"><L texte="Ouverture" /> :</span><span className="recu-info-valeur"><bdi>{formaterDateHeure(session.date_ouverture)}</bdi></span></div>
                      <div className="recu-info-ligne">
                        <span className="recu-info-label"><L texte="Clôture" /> :</span>
                        <span className="recu-info-valeur">{ferme ? <bdi>{formaterDateHeure(session.date_fermeture)}</bdi> : <L texte="Session en cours" />}</span>
                      </div>
                    </div>
                  </div>

                  <table className="recu-table">
                    <thead>
                      <tr>
                        <th className="recu-th recu-th-gauche"><L texte="Résumé de la session" /></th>
                        <th className="recu-th recu-th-droite">{libelleDevise}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {lignes.map((l, i) => (
                        <tr key={l.texte} className={i % 2 === 1 ? 'recu-tr-alt' : ''}>
                          <td className={`recu-td ${l.fort ? 'recu-td-gras' : ''}`}><L texte={l.texte} /></td>
                          <td className={`recu-td recu-td-droite ${l.fort ? 'recu-td-gras' : ''}`}><bdi>{l.valeur}</bdi></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  {r.par_mode.length > 0 && (
                    <table className="recu-table mt-3">
                      <thead>
                        <tr>
                          <th className="recu-th recu-th-gauche"><L texte="Mode de paiement" /></th>
                          <th className="recu-th recu-th-droite"><L texte="Ventes" /></th>
                          <th className="recu-th recu-th-droite"><L texte="Remboursements" /></th>
                          <th className="recu-th recu-th-droite"><L texte="Net" /></th>
                        </tr>
                      </thead>
                      <tbody>
                        {r.par_mode.map((m, i) => (
                          <tr key={m.mode_paiement} className={i % 2 === 1 ? 'recu-tr-alt' : ''}>
                            <td className="recu-td">{m.mode_paiement_nom}</td>
                            <td className="recu-td recu-td-droite"><bdi>{montant(m.ventes)}</bdi></td>
                            <td className="recu-td recu-td-droite"><bdi>{m.remboursements > 0 ? `−${montant(m.remboursements)}` : montant(0)}</bdi></td>
                            <td className="recu-td recu-td-droite recu-td-gras"><bdi>{montant(m.net)}</bdi></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}

                  <div className="recu-total-ligne">
                    <span className="recu-total-label"><L texte="Total de la session" /></span>
                    <span className="recu-total-montant"><bdi>{montant(totalSession(r))}</bdi> {libelleDevise}</span>
                  </div>

                  <h3 className="mb-1 mt-4 text-sm font-bold"><L texte="Mouvements de la session" /></h3>
                  <table className="recu-table">
                    <thead>
                      <tr>
                        <th className="recu-th recu-th-gauche"><L texte="Heure" /></th>
                        <th className="recu-th recu-th-gauche"><L texte="Type" /></th>
                        <th className="recu-th recu-th-gauche"><L texte="Paiement" /></th>
                        <th className="recu-th recu-th-gauche"><L texte="Motif" /></th>
                        <th className="recu-th recu-th-droite"><L texte="Montant" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {donnees.mouvements.length === 0 && <tr><td colSpan={5} className="recu-td recu-td-centre"><L texte="Aucun mouvement pour l'instant." /></td></tr>}
                      {donnees.mouvements.map((m, i) => {
                        const negatif = m.type_mouvement === 'REMBOURSEMENT' || m.type_mouvement === 'SORTIE_MANUELLE'
                        return (
                          <tr key={m.id} className={i % 2 === 1 ? 'recu-tr-alt' : ''}>
                            <td className="recu-td"><bdi>{formaterDateHeure(m.date_mouvement)}</bdi></td>
                            <td className="recu-td"><L texte={m.type_libelle} /></td>
                            <td className="recu-td">{m.mode_paiement_nom}</td>
                            <td className="recu-td"><bdi>{m.motif}</bdi></td>
                            <td className="recu-td recu-td-droite"><bdi>{negatif ? '−' : '+'}{montant(m.montant)}</bdi></td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>

                  {session.note && <p className="mt-3 text-sm"><strong><L texte="Note :" /></strong> {session.note}</p>}

                  <div className="mt-8 grid grid-cols-2 gap-8 text-sm">
                    <div className="border-t border-slate-400 pt-1 text-center text-slate-600"><L texte="Signature du caissier" /></div>
                    <div className="border-t border-slate-400 pt-1 text-center text-slate-600"><L texte="Signature du responsable" /></div>
                  </div>
                  <PiedLogiciel />
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </Modale>
  )
}
