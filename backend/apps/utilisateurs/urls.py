from rest_framework.routers import SimpleRouter

from .vues import RoleViewSet, UtilisateurViewSet

routeur = SimpleRouter()
routeur.register("utilisateurs", UtilisateurViewSet, basename="utilisateur")
routeur.register("roles", RoleViewSet, basename="role")
urlpatterns = routeur.urls
