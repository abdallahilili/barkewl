import { HandCoins } from 'lucide-react'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Badge } from '../../composants/Badge'
import { BarreRecherche } from '../../composants/BarreRecherche'
import { Champ } from '../../composants/Champ'
import { EnTetePage, MessageErreur } from '../../composants/EnTetePage'
import { Modale } from '../../composants/Modale'
import { useNotifier } from '../../composants/Notifications'
import { TableauDonnees } from '../../composants/TableauDonnees'
import { useListe } from '../../hooks/useListe'
import { api } from '../../services/api'
import type { SessionAVerser, Versement } from '../../types'
import { extraireErreur } from '../../utilitaires/erreurs'
import { aujourdhui, formaterDateHeure, formaterDateHeureExport, formaterMontant, libelleStatut, premierJourMois } from '../../utilitaires/formatage'

import { t, traduireServeur } from '../../i18n'

const classeEcart = (ecart: number) => (ecart === 0 ? 'text-emerald-700' : 'font-semibold text-red-700')
const signe = (n: number) => (n > 0 ? '+' : '')

/** Versements : le caissier remet les espèces d'une session clôturée ; le propriétaire (ou le comptable) confirme
 * la réception. Le fond de caisse reste dans le tiroir : on ne verse que les espèces encaissées. */
export default function Versements() {
  const notifier = useNotifier()
  const [debut, setDebut] = useState(premierJourMois())
  const [fin, setFin] = useState(aujourdhui())
  const [statut, setStatut] = useState('')
  const liste = useListe<Versement>('/versements/', { filtres: { date_debut: debut, date_fin: fin, statut }, triInitial: '-date_versement' })
  const [aVerser, setAVerser] = useState<SessionAVerser[]>([])
  const [erreurAVerser, setErreurAVerser] = useState<string | null>(null)

  const chargerAVerser = useCallback(async () => {
    try { setAVerser((await api.get<SessionAVerser[]>('/versements/a-verser/')).data); setErreurAVerser(null) }
    catch (e) { setErreurAVerser(extraireErreur(e)) }
  }, [])
  useEffect(() => { chargerAVerser() }, [chargerAVerser])
  const tout = () => { liste.recharger(); chargerAVerser() }

  const [cible, setCible] = useState<SessionAVerser | null>(null)
  const [montant, setMontant] = useState('')
  const [note, setNote] = useState('')
  const [detail, setDetail] = useState<Versement | null>(null)
  const [annulation, setAnnulation] = useState(false)
  const [motif, setMotif] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState(false)

  const ouvrirVersement = (s: SessionAVerser) => { setCible(s); setMontant(String(s.montant_a_verser)); setNote(''); setErreur(null) }
  const ecartPrevu = cible && montant !== '' ? Number(montant) - cible.montant_a_verser : null

  const enregistrer = async (e: FormEvent) => {
    e.preventDefault()
    if (!cible) return
    setEnvoi(true); setErreur(null)
    try {
      await api.post('/versements/', { session: cible.session, montant_verse: Number(montant), note })
      notifier.succes(t('Versement enregistré.'))
      setCible(null); tout()
    } catch (err) { setErreur(extraireErreur(err)) }
    finally { setEnvoi(false) }
  }

  const annuler = async (e: FormEvent) => {
    e.preventDefault()
    if (!detail) return
    setErreur(null)
    try {
      await api.post(`/versements/${detail.id}/annuler/`, { motif })
      notifier.succes(t('Versement annulé : la session est de nouveau à verser.'))
      setDetail(null); tout()
    } catch (err) { setErreur(extraireErreur(err)) }
  }

  return (
    <div>
      <EnTetePage titre={t('Versements')} description={t('Remise des espèces des sessions clôturées par le caissier. Le fond de caisse n\'est pas versé : il reste dans le tiroir.')} />

      <h2 className="mb-2 text-sm font-semibold">{t('Sessions à verser ({nombre})', { nombre: aVerser.length })}</h2>
      <MessageErreur message={erreurAVerser} />
      <div className="carte mb-6 overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-start text-slate-600">
            <tr>
              <th className="px-3 py-2">{t('Session')}</th><th className="px-3 py-2">{t('Caissier')}</th><th className="px-3 py-2">{t('Caisse')}</th>
              <th className="px-3 py-2">{t('Clôture')}</th><th className="px-3 py-2 text-end">{t('Espèces à verser')}</th><th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {aVerser.length === 0 && <tr><td colSpan={6} className="px-3 py-6 text-center text-slate-500">{t('Aucune session en attente de versement.')}</td></tr>}
            {aVerser.map((s) => (
              <tr key={s.session}>
                <td className="px-3 py-2 font-medium">{`n° ${s.session}`}</td>
                <td className="px-3 py-2">{s.caissier_nom}</td>
                <td className="px-3 py-2">{s.caisse_nom}</td>
                <td className="px-3 py-2">{formaterDateHeure(s.date_fermeture)}</td>
                <td className="px-3 py-2 text-end font-semibold">{formaterMontant(s.montant_a_verser)}</td>
                <td className="px-3 py-2 text-end"><button className="btn-primaire btn-petit" onClick={() => ouvrirVersement(s)}><HandCoins size={14} /> {' '}{t('Enregistrer le versement')}</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 className="mb-2 text-sm font-semibold">{t('Historique des versements')}</h2>
      <BarreRecherche valeur={liste.recherche} onChange={liste.setRecherche} placeholder={t('N°, caissier…')}>
        <input type="date" className="champ w-auto" value={debut} onChange={(e) => setDebut(e.target.value)} aria-label={t('Du')} />
        <input type="date" className="champ w-auto" value={fin} onChange={(e) => setFin(e.target.value)} aria-label={t('Au')} />
        <select className="champ w-auto" value={statut} onChange={(e) => setStatut(e.target.value)} aria-label={t('État')}>
          <option value="">{t('Toutes')}</option><option value="VALIDE">{t('Validés')}</option><option value="ANNULE">{t('Annulés')}</option>
        </select>
      </BarreRecherche>
      <TableauDonnees<Versement>
        colonnes={[
          { cle: 'reference', titre: 'N°', tri: 'reference', rendu: (v) => <span className="font-medium">{v.reference}</span> },
          { cle: 'date_versement', titre: 'Date', tri: 'date_versement', rendu: (v) => formaterDateHeure(v.date_versement), exportRendu: (v) => formaterDateHeureExport(v.date_versement) },
          { cle: 'session', titre: 'Session', rendu: (v) => `n° ${v.session}`, exportRendu: (v) => v.session },
          { cle: 'caissier_nom', titre: 'Caissier' },
          { cle: 'caisse_nom', titre: 'Caisse', cacheParDefaut: true },
          { cle: 'recu_par_nom', titre: 'Reçu par', cacheParDefaut: true },
          { cle: 'montant_attendu', titre: 'Attendu', alignement: 'droite', tri: 'montant_attendu', rendu: (v) => formaterMontant(v.montant_attendu), exportRendu: (v) => v.montant_attendu },
          { cle: 'montant_verse', titre: 'Versé', alignement: 'droite', tri: 'montant_verse', rendu: (v) => formaterMontant(v.montant_verse), exportRendu: (v) => v.montant_verse, somme: (v) => (v.statut === 'VALIDE' ? Number(v.montant_verse) : 0) },
          { cle: 'ecart', titre: 'Écart', alignement: 'droite', tri: 'ecart', rendu: (v) => <span className={classeEcart(v.ecart)}>{signe(v.ecart)}{formaterMontant(v.ecart)}</span>, exportRendu: (v) => v.ecart },
          { cle: 'statut', titre: 'État', tri: 'statut', rendu: (v) => <Badge ton={v.statut === 'VALIDE' ? 'vert' : 'rouge'}>{libelleStatut(v.statut)}</Badge>, exportRendu: (v) => libelleStatut(v.statut) },
        ]}
        lignes={liste.lignes} chargement={liste.chargement} erreur={liste.erreur} total={liste.total} page={liste.page}
        nombrePages={liste.nombrePages} onPage={liste.setPage} tri={liste.tri} onTri={liste.setTri} cleLigne={(v) => v.id}
        onClicLigne={(v) => { setDetail(v); setAnnulation(false); setMotif(''); setErreur(null) }} messageVide={t('Aucun versement trouvé.')}
        titre={t('Versements')} idTableau="versements" endpoint="/versements/" libelleTotal="Total (versements validés)"
        resume={liste.montantTotal != null ? <span className="font-semibold text-slate-700">{t('Total (versements validés)')}{' : '}{formaterMontant(liste.montantTotal)}</span> : undefined}
        parametresRequete={{ date_debut: debut, date_fin: fin, statut, ...(liste.recherche ? { recherche: liste.recherche } : {}), ...(liste.tri ? { tri: liste.tri } : {}) }} />

      <Modale ouverte={!!cible} titre={cible ? t('Versement — session n° {numero}', { numero: cible.session }) : ''} onFermer={() => setCible(null)} largeur="petite"
        pied={<><button className="btn-secondaire" onClick={() => setCible(null)}>{t('Annuler')}</button><button className="btn-primaire" type="submit" form="formulaire-versement" disabled={envoi}>{t('Enregistrer')}</button></>}>
        {cible && (
          <form id="formulaire-versement" onSubmit={enregistrer} className="space-y-3">
            <MessageErreur message={erreur} />
            <p className="text-sm text-slate-600">{cible.caissier_nom} {' · '}{cible.caisse_nom} {' · '}{t('Clôturée le {date}', { date: formaterDateHeure(cible.date_fermeture) })}</p>
            <div className="rounded-md bg-slate-50 px-3 py-2 text-sm">
              <div className="flex justify-between"><span>{t('Espèces comptées à la clôture')}</span><strong>{formaterMontant(cible.montant_reel)}</strong></div>
              <div className="flex justify-between"><span>{t('Fond de caisse (reste dans le tiroir)')}</span><strong>−{formaterMontant(cible.montant_initial)}</strong></div>
              <div className="mt-1 flex justify-between border-t border-slate-200 pt-1"><span>{t('Espèces à verser')}</span><strong className="text-marque-700">{formaterMontant(cible.montant_a_verser)}</strong></div>
            </div>
            <Champ libelle={t('Montant réellement reçu')} requis><input className="champ" type="number" min={0} step="0.01" value={montant} onChange={(e) => setMontant(e.target.value)} required autoFocus /></Champ>
            {ecartPrevu != null && (
              <p className={`rounded-md px-3 py-2 text-sm ${ecartPrevu === 0 ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-50 text-amber-800'}`}>
                {t('Écart :')}{' '}<strong>{signe(ecartPrevu)}{formaterMontant(ecartPrevu)}</strong> {ecartPrevu === 0 ? t('— le versement est juste.') : ecartPrevu > 0 ? t('(excédent)') : t('(manquant)')}
              </p>
            )}
            <Champ libelle={ecartPrevu ? t('Note (obligatoire en cas d\'écart)') : t('Note (facultatif)')} requis={!!ecartPrevu}>
              <input className="champ" value={note} maxLength={255} onChange={(e) => setNote(e.target.value)} required={!!ecartPrevu} />
            </Champ>
          </form>
        )}
      </Modale>

      <Modale ouverte={!!detail} titre={detail ? t('Versement {reference}', { reference: detail.reference }) : ''} onFermer={() => setDetail(null)} largeur="moyenne"
        pied={<>
          <button className="btn-secondaire" onClick={() => setDetail(null)}>{t('Fermer')}</button>
          {detail?.statut === 'VALIDE' && !annulation && <button className="btn-danger" onClick={() => setAnnulation(true)}>{t('Annuler ce versement')}</button>}
        </>}>
        {detail && (
          <div className="space-y-3 text-sm">
            <p className="text-lg font-semibold">{formaterMontant(detail.montant_verse)} <span className="text-sm font-normal text-slate-600">— {t('session n° {numero}', { numero: detail.session })}</span></p>
            <p className="text-slate-600">{detail.caissier_nom} {' · '}{detail.caisse_nom} {' · '}{formaterDateHeure(detail.date_versement)} {' · '}{t('Reçu par {nom}', { nom: detail.recu_par_nom })}</p>
            <p>{t('Attendu :')}{' '}<strong>{formaterMontant(detail.montant_attendu)}</strong> {' · '}{t('Écart :')}{' '}<strong className={classeEcart(detail.ecart)}>{signe(detail.ecart)}{formaterMontant(detail.ecart)}</strong></p>
            {detail.note && <p className="text-slate-600">{detail.note}</p>}
            {detail.statut === 'ANNULE' && <p className="rounded-md bg-red-50 px-3 py-2 text-red-800">{t('Versement annulé par {nom}. Motif :', { nom: detail.annule_par_nom ?? '—' })}{' '}{traduireServeur(detail.motif_annulation)}</p>}
            {annulation && (
              <form onSubmit={annuler} className="space-y-3 rounded-md border border-red-200 bg-red-50 p-4">
                <p className="text-red-900">{t('Le versement reste visible dans la liste, marqué comme annulé, et la session redevient « à verser ». Cette action est tracée.')}</p>
                <MessageErreur message={erreur} />
                <Champ libelle={t('Motif de l\'annulation')} requis><input className="champ" value={motif} onChange={(e) => setMotif(e.target.value)} maxLength={255} required /></Champ>
                <div className="flex gap-2"><button type="button" className="btn-secondaire" onClick={() => setAnnulation(false)}>{t('Ne pas annuler')}</button><button className="btn-danger">{t('Confirmer l\'annulation')}</button></div>
              </form>
            )}
          </div>
        )}
      </Modale>
    </div>
  )
}
