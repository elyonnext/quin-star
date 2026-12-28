from django import forms
from django.contrib import messages
from django.contrib.auth import update_session_auth_hash
from django.db import transaction
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_date
from .models import CashEntry, Shop, User, DEVISES, soldes
from .views import prive, reserve

class CaisseForm(forms.Form):
    sens = forms.ChoiceField(label="Opération", choices=[("E", "Encaissement (argent reçu)"), ("S", "Décaissement (argent sorti)")])
    montant = forms.DecimalField(min_value=0.01, decimal_places=2, max_digits=16)
    devise = forms.ChoiceField(choices=DEVISES)
    libelle = forms.CharField(label="Libellé", max_length=200)

@prive
def caisse(request):
    shop = request.user.shop
    form = CaisseForm(request.POST or None)
    if form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            Shop.objects.select_for_update().get(pk=shop.pk)
            dispo = soldes(shop)[d["devise"]]
            if d["sens"] == "S" and d["montant"] > dispo:
                messages.error(request, f"Solde insuffisant : {dispo} {d['devise']} en caisse.")
            else:
                CashEntry.objects.create(shop=shop, user=request.user, entree=d["sens"] == "E", montant=d["montant"], devise=d["devise"], libelle=d["libelle"])
                messages.success(request, "Opération enregistrée.")
                return redirect("caisse")
    def lire(nom):
        try:
            return parse_date(request.GET.get(nom, ""))
        except ValueError:
            return None
    du = lire("du") or timezone.localdate()
    au = lire("au") or du
    cumul, lignes = {"CDF": 0, "USD": 0}, []
    for x in CashEntry.objects.filter(shop=shop).select_related("user").order_by("date", "pk"):
        cumul[x.devise] += x.montant if x.entree else -x.montant
        x.apres = cumul[x.devise]
        if du <= timezone.localtime(x.date).date() <= au:
            lignes.append(x)
    return render(request, "caisse.html", {"form": form, "lignes": lignes, "soldes": cumul, "du": du, "au": au})

class UserForm(forms.Form):
    nom = forms.CharField(label="Nom complet", max_length=120)
    telephone = forms.CharField(label="Téléphone (identifiant)", max_length=30)
    role = forms.ChoiceField(label="Rôle", choices=User.ROLES, initial="vendeur")
    mot_de_passe = forms.CharField(widget=forms.PasswordInput, min_length=8)
    actif = forms.BooleanField(label="Compte actif", required=False, initial=True)

@reserve("proprietaire")
def utilisateurs(request, pk=None):
    shop = request.user.shop
    u = get_object_or_404(User, pk=pk, shop=shop) if pk else None
    initial = {"nom": u.first_name, "role": u.role, "actif": u.is_active} if u else None
    form = UserForm(request.POST or None, initial=initial)
    if u:
        del form.fields["telephone"]
        form.fields["mot_de_passe"].required = False
        form.fields["mot_de_passe"].label = "Nouveau mot de passe (facultatif)"
    if form.is_valid():
        d = form.cleaned_data
        tel = d.get("telephone")
        if not u and User.objects.filter(Q(phone=tel) | Q(username=tel)).exists():
            form.add_error("telephone", "Ce numéro a déjà un compte.")
        elif u == request.user and (d["role"] != "proprietaire" or not d["actif"]):
            form.add_error(None, "Vous ne pouvez pas retirer vos propres droits de propriétaire.")
        else:
            u = u or User(shop=shop, username=tel, phone=tel)
            u.first_name, u.role, u.is_active = d["nom"], d["role"], d["actif"]
            if d["mot_de_passe"]:
                u.set_password(d["mot_de_passe"])
            u.save()
            if u == request.user and d["mot_de_passe"]:
                update_session_auth_hash(request, u)
            messages.success(request, "Utilisateur enregistré.")
            return redirect("utilisateurs")
    return render(request, "utilisateurs.html", {"form": form, "pk": pk, "liste": User.objects.filter(shop=shop).order_by("first_name")})
