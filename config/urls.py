from django.conf import settings
from django.urls import path, re_path
from django.views.static import serve
from core import views as v, caisse as k
urlpatterns = [
    path("", v.accueil, name="accueil"),
    path("inscription/", v.inscription, name="inscription"),
    path("connexion/", v.connexion, name="connexion"),
    path("deconnexion/", v.deconnexion, name="deconnexion"),
    path("produits/", v.produits, name="produits"),
    path("produits/<int:pk>/", v.produits, name="produit"),
    path("stock/", v.stock, name="stock"),
    path("caisse/", k.caisse, name="caisse"),
    path("utilisateurs/", k.utilisateurs, name="utilisateurs"),
    path("utilisateurs/<int:pk>/", k.utilisateurs, name="utilisateur"),
    path("ventes/", v.ventes, name="ventes"),
    path("ventes/<int:pk>/", v.vente, name="vente"),
    path("ventes/<int:pk>/pdf/", v.facture, name="facture"),
    re_path(r"^media/(?P<path>logos/.+)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
