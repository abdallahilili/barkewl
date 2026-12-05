import type { ResumeSession } from '../types'

/** Total de la session = nets de tous les modes (espèces, Bankily, Sedad…) + entrées manuelles − sorties manuelles.
 * Les retours clients et les reçus annulés sont déjà déduits des nets (ce sont des remboursements) : on ne les retire pas deux fois.
 * Le fond de caisse n'en fait pas partie. */
export const totalSession = (r: ResumeSession) =>
  r.par_mode.reduce((s, m) => s + Number(m.net), 0) + Number(r.entrees_manuelles) - Number(r.sorties_manuelles)
