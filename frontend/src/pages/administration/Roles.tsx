import { Lock, Plus } from 'lucide-react'
import { FormEvent, useCallback, useEffect, useState } from 'react'
import { Badge } from '../../composants/Badge'
import { Champ } from '../../composants/Champ'
import { useConfirmer } from '../../composants/Confirmation'
import { Chargement, EnTetePage, MessageErreur } from '../../composants/EnTetePage'
import { Modale } from '../../composants/Modale'
import { useNotifier } from '../../composants/Notifications'
import { t } from '../../i18n'
import { api } from '../../services/api'
import type { CatalogueRoles, PermissionsRole, ReponsePaginee, RoleDefinition } from '../../types'
import { extraireErreur } from '../../utilitaires/erreurs'
import { libelleRole } from '../../utilitaires/formatage'

type Niveau = '' | 'voir' | 'gerer'

const FORMULAIRE_VIDE = { nom: '', description: '', permissions: {} as PermissionsRole }

/** Résumé lisible des droits d'un rôle : « 5 modules en gestion · 3 en lecture seule ». */
function resume(r: RoleDefinition) {
  const valeurs = Object.values(r.permissions)
  const gerer = valeurs.filter((v) => v === 'gerer').length
  const voir = valeurs.filter((v) => v === 'voir').length
  return [gerer ? t('{n} en gestion', { n: gerer }) : '', voir ? t('{n} en lecture seule', { n: voir }) : ''].filter(Boolean).join(' · ') || t('Aucun accès')
}

/** Rôles et permissions : pour chaque module, « Aucun accès », « Voir » (lecture seule) ou « Gérer » (créer, modifier, annuler). */
export default function Roles() {
  const notifier = useNotifier()
  const confirmer = useConfirmer()
  const [roles, setRoles] = useState<RoleDefinition[] | null>(null)
  const [catalogue, setCatalogue] = useState<CatalogueRoles | null>(null)
  const [erreurListe, setErreurListe] = useState<string | null>(null)
  const [edition, setEdition] = useState<RoleDefinition | 'nouveau' | null>(null)
  const [formulaire, setFormulaire] = useState(FORMULAIRE_VIDE)
  const [erreur, setErreur] = useState<string | null>(null)
  const [envoi, setEnvoi] = useState(false)

  const charger = useCallback(async () => {
    try {
      const [liste, cat] = await Promise.all([
        api.get<ReponsePaginee<RoleDefinition>>('/roles/', { params: { taille_page: 200 } }),
        api.get<CatalogueRoles>('/roles/catalogue/'),
      ])
      setRoles(liste.data.resultats); setCatalogue(cat.data); setErreurListe(null)
    } catch (e) { setErreurListe(extraireErreur(e)) }
  }, [])
  useEffect(() => { charger() }, [charger])

  const verrouille = edition !== null && edition !== 'nouveau' && edition.code === 'ADMIN'

  const ouvrir = (role: RoleDefinition | 'nouveau') => {
    setEdition(role); setErreur(null)
    setFormulaire(role === 'nouveau' ? { ...FORMULAIRE_VIDE, permissions: {} } : { nom: role.nom, description: role.description, permissions: { ...role.permissions } })
  }

  const niveau = (module: string): Niveau => {
    const v = formulaire.permissions[module]
    return v === 'voir' || v === 'gerer' ? v : ''
  }
  const definirNiveau = (module: string, n: Niveau) =>
    setFormulaire((f) => {
      const permissions = { ...f.permissions }
      if (n) permissions[module] = n; else delete permissions[module]
      return { ...f, permissions }
    })
  const basculerDroit = (droit: string, actif: boolean) =>
    setFormulaire((f) => {
      const permissions = { ...f.permissions }
      if (actif) permissions[droit] = true; else delete permissions[droit]
      return { ...f, permissions }
    })

  const enregistrer = async (e: FormEvent) => {
    e.preventDefault()
    if (edition === null || verrouille) return
    setEnvoi(true); setErreur(null)
    try {
      const corps = { nom: formulaire.nom, description: formulaire.description, permissions: formulaire.permissions }
      if (edition === 'nouveau') await api.post('/roles/', corps)
      else await api.patch(`/roles/${edition.id}/`, corps)
      notifier.succes(edition === 'nouveau' ? t('Rôle créé.') : t('Rôle modifié. Les utilisateurs concernés verront les changements à leur prochaine actualisation.'))
      setEdition(null); charger()
    } catch (err) { setErreur(extraireErreur(err)) }
    finally { setEnvoi(false) }
  }

  const supprimer = async (role: RoleDefinition) => {
    const ok = await confirmer({ titre: t('Supprimer le rôle'), message: t('Supprimer le rôle « {nom} » ?', { nom: role.nom }), libelle: t('Supprimer'), danger: true })
    if (!ok) return
    try { await api.delete(`/roles/${role.id}/`); notifier.succes(t('Rôle supprimé.')); setEdition(null); charger() }
    catch (err) { setErreur(extraireErreur(err)); notifier.erreur(extraireErreur(err)) }
  }

  if (!roles || !catalogue) return erreurListe ? <MessageErreur message={erreurListe} /> : <Chargement />

  return (
    <div>
      <EnTetePage titre={t('Rôles et permissions')}
        description={t('Choisissez ce que chaque rôle peut voir (lecture seule) ou gérer (créer, modifier, annuler). Le propriétaire a toujours tous les droits.')}
        actions={<button className="btn-primaire" onClick={() => ouvrir('nouveau')}><Plus size={16} /> {' '}{t('Nouveau rôle')}</button>} />

      <div className="carte overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-start text-slate-600">
            <tr><th className="px-3 py-2">{t('Rôle')}</th><th className="px-3 py-2">{t('Description')}</th><th className="px-3 py-2">{t('Permissions')}</th><th className="px-3 py-2 text-end">{t('Utilisateurs')}</th><th /></tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {roles.map((r) => (
              <tr key={r.id} className="cursor-pointer hover:bg-slate-50" onClick={() => ouvrir(r)}>
                <td className="px-3 py-2"><span className="font-medium">{libelleRole(r.code, r.nom)}</span>{' '}{r.systeme && <Badge ton="gris">{t('D\'origine')}</Badge>}</td>
                <td className="px-3 py-2 text-slate-600">{r.systeme ? t(r.description) : r.description}</td>
                <td className="px-3 py-2 text-slate-600">{r.code === 'ADMIN' ? t('Tous les droits') : resume(r)}</td>
                <td className="px-3 py-2 text-end">{r.nombre_utilisateurs}</td>
                <td className="px-3 py-2 text-end text-slate-400">{r.code === 'ADMIN' ? <Lock size={14} className="inline" /> : null}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modale ouverte={edition !== null} onFermer={() => setEdition(null)} largeur="grande"
        titre={edition === 'nouveau' ? t('Nouveau rôle') : edition ? t('Rôle — {nom}', { nom: libelleRole(edition.code, edition.nom) }) : ''}
        pied={<>
          {edition && edition !== 'nouveau' && !edition.systeme && <button className="btn-discret text-red-600" onClick={() => supprimer(edition)}>{t('Supprimer')}</button>}
          <button className="btn-secondaire" onClick={() => setEdition(null)}>{t('Fermer')}</button>
          {!verrouille && <button className="btn-primaire" type="submit" form="formulaire-role" disabled={envoi}>{t('Enregistrer')}</button>}
        </>}>
        <form id="formulaire-role" onSubmit={enregistrer} className="space-y-4">
          <MessageErreur message={erreur} />
          {verrouille && <p className="flex items-center gap-2 rounded-md bg-slate-50 px-3 py-2 text-sm text-slate-600"><Lock size={14} />{t('Le propriétaire a tous les droits : ce rôle ne peut pas être modifié.')}</p>}
          <div className="grid gap-3 sm:grid-cols-2">
            <Champ libelle={t('Nom du rôle')} requis>
              <input className="champ" value={formulaire.nom} maxLength={60} onChange={(e) => setFormulaire({ ...formulaire, nom: e.target.value })} placeholder={t('Ex. Comptable')} required disabled={verrouille} />
            </Champ>
            <Champ libelle={t('Description')}>
              <input className="champ" value={formulaire.description} maxLength={255} onChange={(e) => setFormulaire({ ...formulaire, description: e.target.value })} disabled={verrouille} />
            </Champ>
          </div>

          <div className="overflow-x-auto rounded-md border border-slate-200">
            <table className="w-full text-sm">
              <thead className="bg-slate-50 text-start text-slate-600">
                <tr><th className="px-3 py-2">{t('Module')}</th><th className="px-3 py-2 text-center">{t('Aucun accès')}</th><th className="px-3 py-2 text-center">{t('Voir')}</th><th className="px-3 py-2 text-center">{t('Gérer')}</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {catalogue.modules.map((m) => {
                  const n = verrouille ? 'gerer' : niveau(m.code)
                  return (
                    <tr key={m.code}>
                      <td className="px-3 py-2">{t(m.libelle)}</td>
                      {(['', 'voir', 'gerer'] as Niveau[]).map((choix) => (
                        <td key={choix || 'aucun'} className="px-3 py-2 text-center">
                          <input type="radio" name={`niveau-${m.code}`} checked={n === choix} disabled={verrouille} onChange={() => definirNiveau(m.code, choix)} aria-label={`${t(m.libelle)} — ${choix === '' ? t('Aucun accès') : choix === 'voir' ? t('Voir') : t('Gérer')}`} />
                        </td>
                      ))}
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-slate-500">{t('« Voir » : consulter seulement. « Gérer » : créer, modifier et annuler (inclut « Voir »). L\'accès au module Administration permet de gérer les utilisateurs et les rôles : à réserver aux personnes de confiance.')}</p>

          <div className="space-y-2">
            <p className="text-sm font-medium">{t('Droits particuliers')}</p>
            {catalogue.droits.map((d) => (
              <label key={d.code} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={verrouille || formulaire.permissions[d.code] === true} disabled={verrouille} onChange={(e) => basculerDroit(d.code, e.target.checked)} />
                {t(d.libelle)}
              </label>
            ))}
          </div>
        </form>
      </Modale>
    </div>
  )
}
