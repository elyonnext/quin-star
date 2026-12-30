from datetime import timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.db import transaction
from django.db.models import F, Sum
from django.http import FileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.utils.dateparse import parse_date
from .forms import ShopForm, ProductForm, StockForm
from .models import *
from .pdf import facture_pdf

def prive(vue):
    @wraps(vue)
    def f(request, *a, **kw):
        u = request.user
        if not u.is_authenticated:
            return redirect("connexion")
        if not u.shop_id:
            return redirect("plateforme" if u.is_superuser else "connexion")
        if u.shop.en_attente:
            return render(request, "attente.html")
        if not u.shop.actif:
            return render(request, "suspendu.html")
        if request.method == "POST" and u.shop.expire:
            messages.error(request, "Abonnement expiré : consultation seulement.")
            return redirect("abonnement" if u.role == "proprietaire" else "accueil")
        return vue(request, *a, **kw)
    return f

def reserve(*roles):
    def decorer(vue):
        @wraps(vue)
        def f(request, *a, **kw):
            if request.user.role not in roles:
                messages.error(request, "Vous n’avez pas l’autorisation d’ouvrir cette page.")
                return redirect("accueil")
            return vue(request, *a, **kw)
        return prive(f)
    return decorer

def nombre(texte):
    try:
        n = Decimal(texte.replace(",", ".").strip() or "0")
        if not n.is_finite() or n < 0 or n > 10**11:
            raise ValueError("Montant ou quantité invalide.")
        return n.quantize(Decimal("0.01"))
    except InvalidOperation:
        raise ValueError("Montant ou quantité invalide.")

def inscription(request):
    form = ShopForm(request.POST or None, request.FILES or None)
    if form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            form.instance.en_attente = True
            shop = form.save()
            user = User.objects.create_user(d["email"] or d["telephone"], d["email"], d["mot_de_passe"], shop=shop, phone=d["telephone"])
        login(request, user)
        return redirect("accueil")
    return render(request, "form.html", {"form": form, "titre": "Enregistrer ma quincaillerie", "bouton": "Envoyer ma demande d’inscription"})

def connexion(request):
    if request.method == "POST":
        ident = request.POST.get("identifiant", "").strip()
        u = User.objects.filter(phone=ident).first()
        user = authenticate(request, username=u.username if u else ident.lower(), password=request.POST.get("mot_de_passe"))
        if user:
            login(request, user)
            return redirect("accueil")
        messages.error(request, "Identifiant ou mot de passe incorrect.")
    return render(request, "connexion.html")

@require_POST
def deconnexion(request):
    logout(request)
    return redirect("connexion")

@prive
def accueil(request):
    shop = request.user.shop
    jour = timezone.localdate()
    def lire(nom, defaut):
        try:
            return parse_date(request.GET.get(nom, "")) or defaut
        except ValueError:
            return defaut
    du = lire("du", jour)
    au = lire("au", du)
    du, au = min(du, au), max(du, au)
    ventes = Sale.objects.filter(shop=shop)
    periode = ventes.filter(date__date__range=(du, au))
    paiements = Payment.objects.filter(sale__shop=shop, date__date__range=(du, au))
    def par_devise(qs, champ, devise="devise"):
        return " | ".join(f"{x['s']} {x[devise]}" for x in qs.values(devise).annotate(s=Sum(champ)).order_by(devise)) or "0"
    cartes = [
        ("Ventes de la période", par_devise(periode, "total")),
        ("Nombre de factures", periode.count()),
        ("Encaissé sur la période", par_devise(paiements, "montant", "sale__devise")),
        ("Créances clients (toutes dates)", par_devise(ventes.filter(paye__lt=F("total")), F("total") - F("paye"))),
    ]
    cartes += [(f"Solde en caisse {d}", s) for d, s in soldes(shop).items()]
    return render(request, "accueil.html", {"cartes": cartes, "du": du, "au": au, "jour": jour, "hier": jour - timedelta(days=1),
        "mois": jour.replace(day=1), "ventes": periode,
        "articles": SaleLine.objects.filter(sale__in=periode).values("designation", "product__unite", "sale__devise").annotate(q=Sum("quantite"), t=Sum("total")).order_by("designation"),
        "alertes": Product.objects.filter(shop=shop, stock__lte=F("seuil"))})

@reserve("proprietaire", "gestionnaire")
def produits(request, pk=None):
    shop = request.user.shop
    p = get_object_or_404(Product, pk=pk, shop=shop) if pk else Product(shop=shop)
    form = ProductForm(request.POST or None, instance=p)
    if form.is_valid():
        form.save()
        messages.success(request, "Produit enregistré.")
        return redirect("produits")
    q = request.GET.get("q", "")
    liste = Product.objects.filter(shop=shop, nom__icontains=q)
    return render(request, "produits.html", {"form": form, "liste": liste, "q": q, "pk": pk})

@reserve("proprietaire", "gestionnaire")
def stock(request):
    shop = request.user.shop
    form = StockForm(shop, request.POST or None)
    if form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            Product.objects.filter(pk=d["produit"].pk).update(stock=F("stock") + d["quantite"])
            Movement.objects.create(product=d["produit"], user=request.user, quantite=d["quantite"], motif="Réception : " + d["motif"][:180])
        messages.success(request, "Stock mis à jour.")
        return redirect("stock")
    mouvements = Movement.objects.filter(product__shop=shop).select_related("product").order_by("-date")[:100]
    return render(request, "stock.html", {"form": form, "mouvements": mouvements, "catalogue": catalogue_de(Product.objects.filter(shop=shop))})

def catalogue_de(qs):
    return list(qs.values("pk", "reference", "nom", "prix_vente", "stock", "unite", "devise"))

def creer_vente(request):
    voulu = {}
    for pid, qte in zip(request.POST.getlist("produit"), request.POST.getlist("quantite")):
        if pid:
            voulu[int(pid)] = voulu.get(int(pid), 0) + nombre(qte)
    if not voulu or min(voulu.values()) <= 0:
        raise ValueError("Ajoutez au moins un article avec une quantité positive.")
    with transaction.atomic():
        shop = Shop.objects.select_for_update().get(pk=request.user.shop_id)
        prods = list(Product.objects.select_for_update().filter(shop=shop, pk__in=voulu).order_by("pk"))
        if len(prods) != len(voulu) or len({p.devise for p in prods}) != 1:
            raise ValueError("Une vente ne peut contenir qu’une seule devise (CDF ou USD).")
        for p in prods:
            if voulu[p.pk] > p.stock:
                raise ValueError(f"Stock insuffisant pour {p.nom} : {p.stock} disponible.")
        lignes = [(p, voulu[p.pk], (p.prix_vente * voulu[p.pk]).quantize(Decimal("0.01"))) for p in prods]
        total = sum(l[2] for l in lignes)
        paye = nombre(request.POST.get("paye", ""))
        client = request.POST.get("client", "").strip()[:120]
        if paye > total:
            raise ValueError(f"Le montant payé dépasse le total ({total}).")
        if paye < total and not client:
            raise ValueError(f"Total {total}. Pour une vente à crédit, indiquez le nom du client.")
        mode = request.POST.get("mode")
        if mode not in dict(MODES):
            raise ValueError("Mode de paiement invalide.")
        shop.dernier_numero += 1
        shop.save(update_fields=["dernier_numero"])
        sale = Sale.objects.create(shop=shop, user=request.user, client=client, devise=prods[0].devise, total=total, paye=paye,
            numero=f"FV-{timezone.localdate().year}-{shop.dernier_numero:05d}")
        for p, qte, t in lignes:
            SaleLine.objects.create(sale=sale, product=p, designation=p.nom, quantite=qte, prix=p.prix_vente, total=t)
            p.stock -= qte
            p.save(update_fields=["stock"])
            Movement.objects.create(product=p, user=request.user, quantite=-qte, motif="Vente " + sale.numero)
        if paye:
            encaisser(sale, paye, mode, request.user)
    return sale

@prive
def ventes(request):
    if request.method == "POST":
        try:
            return redirect("vente", creer_vente(request).pk)
        except ValueError as e:
            messages.error(request, str(e))
    shop = request.user.shop
    return render(request, "ventes.html", {"catalogue": catalogue_de(Product.objects.filter(shop=shop, stock__gt=0)), "modes": MODES,
        "panier": list(zip(request.POST.getlist("produit"), request.POST.getlist("quantite"))),
        "liste": Sale.objects.filter(shop=shop)[:100]})

@prive
def vente(request, pk):
    sale = get_object_or_404(Sale, pk=pk, shop=request.user.shop)
    if request.method == "POST":
        try:
            with transaction.atomic():
                sale = Sale.objects.select_for_update().get(pk=sale.pk)
                n, mode = nombre(request.POST.get("paye", "")), request.POST.get("mode")
                if not 0 < n <= sale.solde or mode not in dict(MODES):
                    raise ValueError("Le paiement doit être positif et ne pas dépasser le solde.")
                encaisser(sale, n, mode, request.user)
                sale.paye += n
                sale.save(update_fields=["paye"])
            return redirect("vente", pk)
        except ValueError as e:
            messages.error(request, str(e))
    return render(request, "vente.html", {"v": sale, "modes": MODES})

@prive
def ticket(request, pk):
    return render(request, "ticket.html", {"v": get_object_or_404(Sale, pk=pk, shop=request.user.shop)})

@prive
def facture(request, pk):
    v = get_object_or_404(Sale, pk=pk, shop=request.user.shop)
    return FileResponse(facture_pdf(v), filename=f"{v.numero}.pdf", content_type="application/pdf")
