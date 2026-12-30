import calendar, os
from functools import wraps
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.forms import modelform_factory
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.views.decorators.http import require_POST
from .models import Shop, User, Abonnement, ActionAdmin, fin_essai

DUREES = (1, 2, 3, 6, 12)

def prix(mois):
    return mois * (20 if mois < 3 else 15)

def ajouter_mois(d, n):
    a, m = divmod(d.month - 1 + n, 12)
    a, m = d.year + a, m + 1
    return d.replace(year=a, month=m, day=min(d.day, calendar.monthrange(a, m)[1]))

@transaction.atomic
def activer(pk):
    """Confirme un paiement une seule fois. La future notification de paiement appellera cette fonction."""
    p = Abonnement.objects.select_for_update().get(pk=pk)
    if p.statut != "attente":
        return
    shop = Shop.objects.select_for_update().get(pk=p.shop_id)
    shop.abonnement_fin = ajouter_mois(max(shop.abonnement_fin, timezone.localdate()), p.mois)
    shop.save(update_fields=["abonnement_fin"])
    p.statut = "confirme"
    p.save(update_fields=["statut"])

def admin_seul(vue):
    @wraps(vue)
    def f(request, *a, **kw):
        if not (request.user.is_authenticated and request.user.is_superuser):
            return redirect("connexion")
        return vue(request, *a, **kw)
    return f

def noter(request, shop, action):
    ActionAdmin.objects.create(user=request.user, shop=shop, action=action)

@admin_seul
def liste(request):
    q = request.GET.get("q", "").strip()
    shops = Shop.objects.filter(Q(nom__icontains=q) | Q(telephone__icontains=q)).order_by("-en_attente", "nom")
    return render(request, "plateforme.html", {"shops": shops, "q": q,
        "attente": Abonnement.objects.filter(statut="attente").select_related("shop")})

@admin_seul
def fiche(request, pk):
    shop = get_object_or_404(Shop, pk=pk)
    Form = modelform_factory(Shop, fields=["nom", "adresse", "telephone", "email"])
    action = request.POST.get("action")
    form = Form(request.POST if action == "infos" else None, instance=shop)
    if action == "infos" and form.is_valid():
        form.save()
        noter(request, shop, "Coordonnées modifiées")
        return redirect("fiche", pk)
    if action == "valider" and shop.en_attente:
        shop.en_attente, shop.actif = False, True
        shop.abonnement_fin = fin_essai()
        shop.save(update_fields=["en_attente", "actif", "abonnement_fin"])
        noter(request, shop, "Inscription validée")
        messages.success(request, "Quincaillerie activée.")
        return redirect("fiche", pk)
    if action == "statut":
        shop.actif = not shop.actif
        shop.save(update_fields=["actif"])
        noter(request, shop, "Activation" if shop.actif else "Suspension")
        return redirect("fiche", pk)
    if action == "offrir":
        shop.abonnement_fin = ajouter_mois(max(shop.abonnement_fin, timezone.localdate()), 1)
        shop.save(update_fields=["abonnement_fin"])
        noter(request, shop, "Prolongation manuelle d’un mois")
        return redirect("fiche", pk)
    if action == "mdp":
        u = get_object_or_404(User, pk=request.POST.get("user"), shop=shop)
        temporaire = get_random_string(10, "abcdefghjkmnpqrstuvwxyz23456789")
        u.set_password(temporaire)
        u.save(update_fields=["password"])
        noter(request, shop, f"Mot de passe réinitialisé : {u.nom_affiche}")
        messages.success(request, f"Mot de passe temporaire de {u.nom_affiche} : {temporaire} (affiché une seule fois)")
        return redirect("fiche", pk)
    return render(request, "fiche.html", {"shop": shop, "form": form, "membres": User.objects.filter(shop=shop),
        "actions": ActionAdmin.objects.filter(shop=shop).order_by("-date")[:50]})

@admin_seul
@require_POST
def decider(request, pk):
    p = get_object_or_404(Abonnement, pk=pk)
    if request.POST.get("decision") == "confirmer":
        activer(pk)
        noter(request, p.shop, f"Paiement confirmé : {p.montant} USD ({p.reference})")
    elif Abonnement.objects.filter(pk=pk, statut="attente").update(statut="rejete"):
        noter(request, p.shop, f"Paiement rejeté ({p.reference})")
    return redirect("plateforme")

@login_required
def abonnement(request):
    u = request.user
    if not u.shop_id or u.role != "proprietaire" or not u.shop.actif or u.shop.en_attente:
        return redirect("accueil")
    if request.method == "POST":
        try:
            mois = int(request.POST.get("mois", ""))
        except ValueError:
            mois = 0
        ref = request.POST.get("reference", "").strip()[:80]
        if mois not in DUREES or not ref or Abonnement.objects.filter(reference=ref).exclude(statut="rejete").exists():
            messages.error(request, "Choisissez une durée et saisissez une référence de transaction non utilisée.")
        else:
            Abonnement.objects.create(shop=u.shop, mois=mois, montant=prix(mois), reference=ref)
            messages.success(request, "Paiement déclaré. Il sera vérifié avant activation.")
            return redirect("abonnement")
    return render(request, "abonnement.html", {"offres": [(n, prix(n)) for n in DUREES],
        "instructions": os.environ.get("PAIEMENT_INSTRUCTIONS", "Contactez l’administrateur pour les coordonnées de paiement."),
        "liste": Abonnement.objects.filter(shop=u.shop).order_by("-date")})

@login_required
def mot_de_passe(request):
    form = PasswordChangeForm(request.user, request.POST or None)
    if form.is_valid():
        update_session_auth_hash(request, form.save())
        messages.success(request, "Mot de passe modifié.")
        return redirect("accueil")
    return render(request, "mdp.html", {"form": form})
