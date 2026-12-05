import { createContext, ReactNode, useCallback, useContext, useEffect, useState } from 'react'
import { api } from '../services/api'
import * as auth from '../services/auth'
import type { Parametre, Utilisateur } from '../types'
import {
  definirAdressePharmacie, definirCopyrightDocuments, definirDevise, definirEntreeSortieManuelle, definirGestionRayonnages, definirLogoPharmacie,
  definirNomPharmacie, definirTelephonePharmacie,
} from '../utilitaires/formatage'

interface ContexteAuth {
  utilisateur: Utilisateur | null
  chargement: boolean
  connecter: (identifiant: string, motDePasse: string) => Promise<void>
  deconnecter: () => void
  peut: (module: string) => boolean
  /** « Gérer » sur le module (créer, modifier, annuler) : un rôle « Voir » seulement n'a que la lecture. */
  peutGerer: (module: string) => boolean
  /** Droit particulier : « prix_achat », « approbation » ou « voir_tout ». */
  droit: (droit: string) => boolean
  /** Recharge l'utilisateur (ses modules changent quand le propriétaire active ou désactive une fonction). */
  rafraichir: () => Promise<void>
}

const Contexte = createContext<ContexteAuth | null>(null)

async function chargerParametresGlobaux() {
  try {
    const { data } = await api.get<Parametre[]>('/parametres/')
    definirDevise(data.find((p) => p.cle === 'devise')?.valeur ?? 'MRU')
    definirGestionRayonnages(data.find((p) => p.cle === 'gestion_rayonnages_active')?.valeur === '1')
    definirEntreeSortieManuelle(data.find((p) => p.cle === 'entree_sortie_manuelle_active')?.valeur !== '0')
    definirNomPharmacie(data.find((p) => p.cle === 'nom_pharmacie')?.valeur ?? 'PHARMACIE')
    definirLogoPharmacie(data.find((p) => p.cle === 'logo_pharmacie')?.valeur ?? '')
    definirAdressePharmacie(data.find((p) => p.cle === 'adresse_pharmacie')?.valeur ?? '')
    definirTelephonePharmacie(data.find((p) => p.cle === 'telephone_pharmacie')?.valeur ?? '')
    definirCopyrightDocuments(data.find((p) => p.cle === 'afficher_copyright_documents')?.valeur)
  } catch { /* les valeurs par défaut restent utilisées */ }
}

export function FournisseurAuth({ children }: { children: ReactNode }) {
  const [utilisateur, setUtilisateur] = useState<Utilisateur | null>(null)
  const [chargement, setChargement] = useState(true)

  useEffect(() => {
    auth.restaurerSession().then(async (u) => {
      if (u) await chargerParametresGlobaux()
      setUtilisateur(u)
      setChargement(false)
    })
    const surExpiration = () => setUtilisateur(null)
    window.addEventListener('session-expiree', surExpiration)
    return () => window.removeEventListener('session-expiree', surExpiration)
  }, [])

  const connecter = useCallback(async (identifiant: string, motDePasse: string) => {
    const u = await auth.connexion(identifiant, motDePasse)
    await chargerParametresGlobaux()
    setUtilisateur(u)
  }, [])

  const deconnecter = useCallback(() => {
    auth.deconnexion()
    setUtilisateur(null)
  }, [])

  const peut = useCallback((module: string) => !!utilisateur?.modules.includes(module), [utilisateur])
  const peutGerer = useCallback((module: string) => utilisateur?.permissions?.[module] === 'gerer', [utilisateur])
  const droit = useCallback((nom: string) => utilisateur?.permissions?.[nom] === true, [utilisateur])

  const rafraichir = useCallback(async () => {
    try {
      const { data } = await api.get<Utilisateur>('/auth/moi/')
      setUtilisateur(data)
    } catch { /* l'utilisateur actuel reste affiché */ }
  }, [])

  return <Contexte.Provider value={{ utilisateur, chargement, connecter, deconnecter, peut, peutGerer, droit, rafraichir }}>{children}</Contexte.Provider>
}

export function useAuth() {
  const contexte = useContext(Contexte)
  if (!contexte) throw new Error('useAuth doit être utilisé dans FournisseurAuth')
  return contexte
}
