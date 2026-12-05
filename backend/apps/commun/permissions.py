from rest_framework.permissions import SAFE_METHODS, BasePermission

from . import droits
from .constantes import ADMIN, roles_effectifs


class PermissionParRole(BasePermission):
    """
    Permission basée sur les droits du rôle de l'utilisateur (voir apps/commun/droits.py). Chaque vue déclare :

      module               module concerné (ex. "ventes") : lecture = « Voir », écriture = « Gérer »
      modules_par_action   exceptions par action : un module, ou un tuple de modules tous requis
                           (ex. {"payer": ("facturation", "ventes")})
      lecture_libre        la lecture est ouverte à tout utilisateur connecté (listes de référence : dépôts, modes de
                           paiement…), seule l'écriture exige « Gérer »

    Une vue sans `module` n'est accessible qu'au propriétaire (réglages, sauvegardes, licence…).
    Le propriétaire a toujours accès. Les attributs historiques roles_lecture / roles_ecriture / roles_par_action
    restent honorés pour les vues qui n'ont pas encore de module (et seulement pour les rôles d'origine).
    """

    message = "Vous n'avez pas le droit d'effectuer cette opération."

    def has_permission(self, request, view):
        utilisateur = request.user
        if not utilisateur or not utilisateur.is_authenticated:
            return False
        if utilisateur.role == ADMIN:
            return True
        lecture = request.method in SAFE_METHODS
        action = getattr(view, "action", None)
        par_action = getattr(view, "modules_par_action", {})
        module = par_action.get(action, getattr(view, "module", None))
        if module is not None:
            if lecture and getattr(view, "lecture_libre", False) and action not in par_action:
                return True
            modules = (module,) if isinstance(module, str) else tuple(module)
            controle = droits.peut_voir if lecture else droits.peut_gerer
            return all(controle(request, m) for m in modules)
        return self._ancien_controle(request, view, utilisateur, action, lecture)

    @staticmethod
    def _ancien_controle(request, view, utilisateur, action, lecture):
        # Un pharmacien a aussi les droits du vendeur et du magasinier.
        mes_roles = roles_effectifs(utilisateur.role)
        par_action = getattr(view, "roles_par_action", {})
        if action in par_action:
            return bool(mes_roles & set(par_action[action]))
        if lecture:
            roles = getattr(view, "roles_lecture", None)
            if roles is None:
                roles = getattr(view, "roles_ecriture", ())
        else:
            roles = getattr(view, "roles_ecriture", ())
        return bool(mes_roles & set(roles))
