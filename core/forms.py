from django import forms
from django.contrib.auth.password_validation import validate_password
from .models import Shop, Product, User

class ShopForm(forms.ModelForm):
    mot_de_passe = forms.CharField(widget=forms.PasswordInput, validators=[validate_password], help_text="8 caractères minimum")
    confirmation = forms.CharField(label="Confirmer le mot de passe", widget=forms.PasswordInput)
    class Meta:
        model = Shop
        fields = ["nom", "adresse", "telephone", "email", "logo", "pied_facture"]
    def clean(self):
        d = super().clean()
        tel, mail = d.get("telephone"), (d.get("email") or "").lower()
        d["email"] = mail
        if User.objects.filter(phone=tel).exists() or User.objects.filter(username=mail or tel).exists():
            raise forms.ValidationError("Ce téléphone ou cet e-mail a déjà un compte.")
        if d.get("mot_de_passe") != d.get("confirmation"):
            self.add_error("confirmation", "Les mots de passe sont différents.")
        return d

class ProductForm(forms.ModelForm):
    prix_vente = forms.DecimalField(label="Prix de vente", min_value=0, decimal_places=2, max_digits=16)
    seuil = forms.DecimalField(label="Seuil minimum", min_value=0, decimal_places=2, max_digits=16, initial=0)
    class Meta:
        model = Product
        fields = ["nom", "categorie", "unite", "devise", "prix_vente", "seuil"]

class StockForm(forms.Form):
    produit = forms.ModelChoiceField(queryset=Product.objects.none(), widget=forms.HiddenInput, error_messages={"required": "Choisissez un produit dans les suggestions."})
    quantite = forms.DecimalField(label="Quantité reçue", min_value=0.01, decimal_places=2, max_digits=12)
    motif = forms.CharField(label="Fournisseur / motif", max_length=200)
    def __init__(self, shop, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["produit"].queryset = Product.objects.filter(shop=shop)
