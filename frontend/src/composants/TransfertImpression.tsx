import { Printer } from 'lucide-react'
import { useEffect, useState } from 'react'
import { langueCourante, t } from '../i18n'
import { api } from '../services/api'
import type { IdentiteDocument, Transfert } from '../types'
import { LangueBon, libelleBon } from '../utilitaires/bonCommande'
import { extraireErreur } from '../utilitaires/erreurs'
import { formaterDate, formaterDateHeure } from '../utilitaires/formatage'
import { Bilingue } from './Bilingue'
import { EnTeteDocument } from './EnTeteDocument'
import { Chargement, MessageErreur } from './EnTetePage'
import { Modale } from './Modale'
import { PiedLogiciel } from './PiedLogiciel'

const LANGUES: { cle: LangueBon; libelle: string }[] = [
  { cle: 'fr', libelle: 'Français' }, { cle: 'ar', libelle: 'العربية' }, { cle: 'bilingue', libelle: 'Français / العربية' },
]
const STATUTS: Record<string, string> = { BROUILLON: 'Brouillon', VALIDE: 'Validé', ANNULE: 'Annulé' }

/** Bordereau de transfert entre dépôts : liste des lots déplacés, à imprimer (ou enregistrer en PDF) et à faire signer
 * par celui qui expédie et celui qui reçoit. Ouvert automatiquement après la validation d'un transfert. */
export function TransfertImpression({ transfert, onFermer }: { transfert: Transfert | null; onFermer: () => void }) {
  const [langue, setLangue] = useState<LangueBon>(langueCourante())
  const [pharmacie, setPharmacie] = useState<IdentiteDocument | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => {
    if (!transfert) { setPharmacie(null); return }
    setLangue(langueCourante()); setErreur(null); setPharmacie(null)
    let annule = false
    api.get<{ pharmacie: IdentiteDocument }>(`/transferts/${transfert.id}/impression/`)
      .then((r) => { if (!annule) setPharmacie(r.data.pharmacie) })
      .catch((e) => { if (!annule) setErreur(extraireErreur(e)) })
    return () => { annule = true }
  }, [transfert])

  const L = ({ texte }: { texte: string }) => <Bilingue texte={texte} langue={langue} />
  const totalQuantite = transfert ? transfert.lignes.reduce((s, l) => s + Number(l.quantite), 0) : 0

  return (
    <Modale ouverte={!!transfert} titre={transfert ? `${libelleBon(langueCourante(), 'Transfert')} ${transfert.reference}` : ''} onFermer={onFermer} largeur="grande"
      pied={<>
        <button className="btn-secondaire" onClick={onFermer}>{t('Fermer')}</button>
        <button className="btn-primaire" disabled={!pharmacie} onClick={() => window.print()}><Printer size={16} /> {' '}{t('Imprimer / PDF')}</button>
      </>}>
      {transfert && (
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

          {!pharmacie && !erreur && <Chargement />}
          {pharmacie && (
            <div className="zone-impression impression-multipage w-full bg-white text-black" dir={langue === 'ar' ? 'rtl' : 'ltr'}>
              <style>{`
                @media print {
                  @page { size: A4 portrait; margin: 8mm; }
                }
              `}</style>
              <div className="recu-conteneur">
                <div className="recu-cadre recu-cadre--pleine-page">
                  <EnTeteDocument identite={pharmacie} />

                  <h2 className="my-3 text-center text-lg font-bold"><L texte="Bordereau de transfert" /> <bdi>{transfert.reference}</bdi></h2>

                  <div className="recu-info-grille">
                    <div className="recu-info-col">
                      <div className="recu-info-ligne"><span className="recu-info-label"><L texte="Dépôt source" /> :</span><span className="recu-info-valeur">{transfert.depot_source_nom}</span></div>
                      <div className="recu-info-ligne"><span className="recu-info-label"><L texte="Dépôt destination" /> :</span><span className="recu-info-valeur">{transfert.depot_destination_nom}</span></div>
                    </div>
                    <div className="recu-info-col">
                      <div className="recu-info-ligne"><span className="recu-info-label"><L texte="Date :" /></span><span className="recu-info-valeur"><bdi>{formaterDateHeure(transfert.date_transfert)}</bdi></span></div>
                      <div className="recu-info-ligne"><span className="recu-info-label"><L texte="Établi par" /> :</span><span className="recu-info-valeur">{transfert.utilisateur_nom}</span></div>
                    </div>
                  </div>

                  {transfert.statut === 'ANNULE' && <div className="recu-annulee">★★★ <L texte="TRANSFERT ANNULÉ" /> ★★★</div>}
                  {transfert.statut === 'BROUILLON' && <div className="recu-annulee"><L texte="BROUILLON : stock non encore déplacé" /></div>}

                  <table className="recu-table">
                    <thead>
                      <tr>
                        <th className="recu-th recu-th-centre"><L texte="N°" /></th>
                        <th className="recu-th recu-th-gauche"><L texte="Médicament" /></th>
                        <th className="recu-th recu-th-centre"><L texte="Lot" /></th>
                        <th className="recu-th recu-th-centre"><L texte="Péremption" /></th>
                        <th className="recu-th recu-th-centre"><L texte="Quantité (unités)" /></th>
                      </tr>
                    </thead>
                    <tbody>
                      {transfert.lignes.map((l, i) => (
                        <tr key={l.id ?? i} className={i % 2 === 1 ? 'recu-tr-alt' : ''}>
                          <td className="recu-td recu-td-centre">{i + 1}</td>
                          <td className="recu-td recu-td-nom"><span className="recu-med-nom">{l.medicament_nom}</span></td>
                          <td className="recu-td recu-td-centre"><bdi>{l.numero_lot}</bdi></td>
                          <td className="recu-td recu-td-centre"><bdi>{formaterDate(l.date_peremption)}</bdi></td>
                          <td className="recu-td recu-td-centre recu-td-gras"><bdi>{l.quantite}</bdi></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>

                  <div className="recu-total-ligne">
                    <span className="recu-total-label"><L texte="Total" /> ({transfert.lignes.length} <L texte="Lots" />)</span>
                    <span className="recu-total-montant"><bdi>{totalQuantite}</bdi> <L texte="unités" /></span>
                  </div>

                  <p className="mt-3 text-sm"><strong><L texte="Statut" /> :</strong> <L texte={STATUTS[transfert.statut] ?? transfert.statut} /></p>
                  {transfert.note && <p className="mt-1 text-sm"><strong><L texte="Note :" /></strong> {transfert.note}</p>}

                  <div className="mt-8 grid grid-cols-2 gap-8 text-sm">
                    <div className="border-t border-slate-400 pt-1 text-center text-slate-600"><L texte="Expéditeur" /> — {transfert.depot_source_nom}</div>
                    <div className="border-t border-slate-400 pt-1 text-center text-slate-600"><L texte="Réceptionnaire" /> — {transfert.depot_destination_nom}</div>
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
