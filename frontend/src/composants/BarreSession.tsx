import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { useAuth } from '../hooks/useAuth'
import { api } from '../services/api'
import type { SessionCaisse } from '../types'
import { formaterDateHeure, formaterMontant } from '../utilitaires/formatage'
import { totalSession } from '../utilitaires/session'

import { t } from '../i18n'

/** À émettre (window.dispatchEvent) après une vente, une annulation, une ouverture ou une clôture : la barre se met à jour aussitôt. */
export const EVENEMENT_SESSION = 'session-modifiee'

function Element({ libelle, valeur }: { libelle: string; valeur: string }) {
  return <span className="whitespace-nowrap"><span className="text-slate-500">{libelle} :</span> <strong className="font-semibold text-nuit-800">{valeur}</strong></span>
}

/** Barre fixe sous l'en-tête, visible sur toutes les pages tant que l'utilisateur a une session de caisse ouverte :
 * date d'ouverture, espèces, un chiffre par mode de paiement (Bankily, Sedad…) et les retours clients. */
export function BarreSession() {
  const { peut } = useAuth()
  const lieu = useLocation()
  const avecCaisse = peut('caisse')
  const [session, setSession] = useState<SessionCaisse | null>(null)
  const barreRef = useRef<HTMLAnchorElement>(null)

  const charger = useCallback(async () => {
    try {
      const { data } = await api.get<{ session: SessionCaisse | null }>('/sessions-caisse/actuelle/')
      setSession(data.session)
    } catch { /* on garde le dernier état connu */ }
  }, [])

  // Rechargée à chaque changement de page, toutes les 20 secondes et sur demande (EVENEMENT_SESSION).
  useEffect(() => {
    if (!avecCaisse) return
    charger()
    const minuteur = setInterval(charger, 20000)
    window.addEventListener(EVENEMENT_SESSION, charger)
    return () => { clearInterval(minuteur); window.removeEventListener(EVENEMENT_SESSION, charger) }
  }, [avecCaisse, charger, lieu.pathname])

  // La hauteur de la barre est publiée dans --barre-session : les éléments collants des pages (recherche, panier…) se placent en dessous.
  const visible = avecCaisse && session !== null
  useEffect(() => {
    const racine = document.documentElement
    const el = barreRef.current
    if (!visible || !el) { racine.style.setProperty('--barre-session', '0px'); return }
    const maj = () => racine.style.setProperty('--barre-session', `${el.offsetHeight}px`)
    maj()
    const observateur = new ResizeObserver(maj)
    observateur.observe(el)
    return () => { observateur.disconnect(); racine.style.setProperty('--barre-session', '0px') }
  }, [visible])

  if (!avecCaisse || !session) return null
  const r = session.resume
  const especes = r.par_mode.find((m) => m.mode_paiement_type === 'ESPECES')
  const autres = r.par_mode.filter((m) => m.mode_paiement_type !== 'ESPECES')
  // Retours clients : retours partiels d'articles + reçus annulés de la session.
  const nombreRetours = (r.nombre_retours ?? 0) + (r.nombre_annulations ?? 0)
  const totalRetours = Number(r.total_retours ?? 0) + Number(r.total_annulations ?? 0)

  const total = totalSession(r)

  return (
    <Link ref={barreRef} to="/caisse" className="sticky top-16 z-[15] block border-b border-marque-100 bg-marque-50/95 px-4 py-1.5 text-xs backdrop-blur sans-impression" aria-label={t('Session de caisse')}>
      <div className="mx-auto flex max-w-[1400px] flex-wrap items-center gap-x-5 gap-y-1">
        <span className="whitespace-nowrap font-medium text-marque-800">{t('Ouverte le {date}', { date: formaterDateHeure(session.date_ouverture) })}</span>
        <Element libelle={t('Espèces')} valeur={formaterMontant(especes?.net ?? 0)} />
        {autres.map((m) => <Element key={m.mode_paiement} libelle={m.mode_paiement_nom} valeur={formaterMontant(m.net)} />)}
        <Element libelle={t('Retours clients ({nombre})', { nombre: nombreRetours })} valeur={formaterMontant(totalRetours)} />
        <span className="whitespace-nowrap rounded-md border border-marque-200 bg-white px-2.5 py-0.5 font-semibold text-marque-800">{t('Total de la session')} : {formaterMontant(total)}</span>
      </div>
    </Link>
  )
}
