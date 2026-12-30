from django.contrib.auth.models import AbstractUser
from datetime import timedelta
from django.db import models as m, transaction
from django.utils import timezone

DEVISES = [("CDF", "CDF"), ("USD", "USD")]
MODES = [(x, x) for x in ("Espèces", "Mobile Money", "Virement")]
def montant(**kw):
    return m.DecimalField(max_digits=16, decimal_places=2, **kw)

def fin_essai():
    return timezone.localdate() + timedelta(days=14)

class Shop(m.Model):
    actif = m.BooleanField(default=True)
    en_attente = m.BooleanField(default=False)
    abonnement_fin = m.DateField(default=fin_essai)
    @property
    def expire(self):
        return self.abonnement_fin < timezone.localdate()
    nom = m.CharField("Nom de la quincaillerie", max_length=120)
    adresse = m.CharField(max_length=200)
    telephone = m.CharField("Téléphone", max_length=30)
    email = m.EmailField("E-mail", blank=True)
    logo = m.ImageField(upload_to="logos/", blank=True)
    pied_facture = m.CharField("Pied de facture", max_length=200, default="Merci pour votre achat.", blank=True)
    dernier_numero = m.PositiveIntegerField(default=0)

class User(AbstractUser):
    ROLES = [("proprietaire", "Propriétaire"), ("gestionnaire", "Gestionnaire"), ("vendeur", "Vendeur / Caissier")]
    role = m.CharField(max_length=20, choices=ROLES, default="proprietaire")
    @property
    def nom_affiche(self):
        return self.first_name or self.phone or self.username
    shop = m.ForeignKey(Shop, m.PROTECT, null=True, blank=True)
    phone = m.CharField(max_length=30, unique=True, null=True, blank=True)

class Product(m.Model):
    shop = m.ForeignKey(Shop, m.PROTECT)
    reference = m.CharField("Référence", max_length=40)
    nom = m.CharField("Désignation", max_length=150)
    categorie = m.CharField("Catégorie", max_length=60, blank=True)
    unite = m.CharField("Unité", max_length=20, default="pièce")
    devise = m.CharField(max_length=3, choices=DEVISES, default="CDF")
    prix_vente = montant()
    seuil = montant(verbose_name="Seuil minimum", default=0)
    stock = montant(default=0)
    class Meta:
        ordering = ["nom"]
        constraints = [m.UniqueConstraint(fields=["shop", "reference"], name="ref_unique_par_shop")]
    def save(self, *args, **kwargs):
        if self.reference:
            return super().save(*args, **kwargs)
        with transaction.atomic():
            Shop.objects.select_for_update().get(pk=self.shop_id)
            existants = Product.objects.filter(shop_id=self.shop_id)
            n = existants.count() + 1
            while existants.filter(reference=f"PRD-{n:04d}").exists():
                n += 1
            self.reference = f"PRD-{n:04d}"
            super().save(*args, **kwargs)
    def __str__(self):
        return f"{self.nom} ({self.reference}) : {self.prix_vente} {self.devise}, stock {self.stock} {self.unite}"

class Movement(m.Model):
    product = m.ForeignKey(Product, m.PROTECT)
    user = m.ForeignKey(User, m.PROTECT)
    quantite = montant()
    motif = m.CharField(max_length=200)
    date = m.DateTimeField(auto_now_add=True)

class Sale(m.Model):
    shop = m.ForeignKey(Shop, m.PROTECT)
    user = m.ForeignKey(User, m.PROTECT)
    numero = m.CharField(max_length=20)
    client = m.CharField(max_length=120, blank=True)
    devise = m.CharField(max_length=3, choices=DEVISES)
    total = montant()
    paye = montant(default=0)
    date = m.DateTimeField(auto_now_add=True)
    class Meta:
        ordering = ["-date"]
        constraints = [m.UniqueConstraint(fields=["shop", "numero"], name="numero_unique_par_shop")]
    @property
    def solde(self):
        return self.total - self.paye

class SaleLine(m.Model):
    sale = m.ForeignKey(Sale, m.PROTECT, related_name="lignes")
    product = m.ForeignKey(Product, m.PROTECT)
    designation = m.CharField(max_length=150)
    quantite = montant()
    prix = montant()
    total = montant()

class Payment(m.Model):
    sale = m.ForeignKey(Sale, m.PROTECT, related_name="paiements")
    montant = montant()
    mode = m.CharField(max_length=20, choices=MODES)
    date = m.DateTimeField(auto_now_add=True)

class CashEntry(m.Model):
    shop = m.ForeignKey(Shop, m.PROTECT)
    user = m.ForeignKey(User, m.PROTECT)
    entree = m.BooleanField()
    montant = montant()
    devise = m.CharField(max_length=3, choices=DEVISES)
    libelle = m.CharField(max_length=200)
    date = m.DateTimeField(auto_now_add=True)

def encaisser(sale, somme, mode, user):
    Payment.objects.create(sale=sale, montant=somme, mode=mode)
    if mode == "Espèces":
        CashEntry.objects.create(shop=sale.shop, user=user, entree=True, montant=somme, devise=sale.devise,
            libelle=f"Vente {sale.numero} - {sale.client or 'Comptant'}")

def soldes(shop):
    total = {"CDF": 0, "USD": 0}
    for devise, entree, somme in CashEntry.objects.filter(shop=shop).values_list("devise", "entree", "montant"):
        total[devise] += somme if entree else -somme
    return total

class Abonnement(m.Model):
    shop = m.ForeignKey(Shop, m.PROTECT)
    mois = m.PositiveSmallIntegerField()
    montant = montant()
    reference = m.CharField(max_length=80)
    statut = m.CharField(max_length=10, default="attente", choices=[("attente", "En attente"), ("confirme", "Confirmé"), ("rejete", "Rejeté")])
    date = m.DateTimeField(auto_now_add=True)

class ActionAdmin(m.Model):
    user = m.ForeignKey(User, m.PROTECT)
    shop = m.ForeignKey(Shop, m.PROTECT)
    action = m.CharField(max_length=200)
    date = m.DateTimeField(auto_now_add=True)
