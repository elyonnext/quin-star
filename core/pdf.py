from io import BytesIO
from xml.sax.saxutils import escape
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, Spacer, Image

BLEU = colors.HexColor("#1f3a4d")
N = ParagraphStyle("n", fontName="Helvetica", fontSize=9.5, leading=13)
D = ParagraphStyle("d", parent=N, alignment=2)

def P(texte, style=N):
    return Paragraph(texte, style)

def argent(x):
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")

def tableau(donnees, largeurs, style, **kw):
    t = Table(donnees, colWidths=[x * mm for x in largeurs], **kw)
    t.setStyle([("VALIGN", (0, 0), (-1, -1), "TOP")] + style)
    return t

def facture_pdf(v):
    s, buf = v.shop, BytesIO()
    gauche = []
    if s.logo and s.logo.storage.exists(s.logo.name):
        l, h = ImageReader(s.logo.path).getSize()
        r = min(45 * mm / l, 25 * mm / h)
        gauche.append(Image(s.logo.path, l * r, h * r, hAlign="LEFT"))
    gauche.append(P(f"<font size=15><b>{escape(s.nom)}</b></font><br/><br/>{escape(s.adresse)}<br/>Tél. : {escape(s.telephone)}"
                    + (f"<br/>{escape(s.email)}" if s.email else "")))
    droite = P(f"<font size=20 color='#1f3a4d'><b>FACTURE</b></font><br/><br/><br/><b>N° {v.numero}</b><br/>"
               f"Date : {timezone.localtime(v.date):%d/%m/%Y à %H:%M}<br/>Devise : {v.devise}<br/>Vendeur : {escape(v.user.nom_affiche)}", D)
    elements = [tableau([[gauche, droite]], [110, 70], [("LINEBELOW", (0, 0), (-1, 0), 2, BLEU), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]),
        Spacer(1, 6 * mm), P(f"<b>Client :</b> {escape(v.client or 'Client comptant')}"), Spacer(1, 4 * mm)]
    gras = ParagraphStyle("g", parent=N, fontName="Helvetica-Bold")
    lignes = [[P(t, gras) for t in ("N°", "Désignation", "Qté", "Unité", "Prix unitaire", "Montant")]]
    for i, x in enumerate(v.lignes.select_related("product").order_by("pk"), 1):
        lignes.append([str(i), P(escape(x.designation)), P(argent(x.quantite), D), P(escape(x.product.unite)), P(argent(x.prix), D), P(argent(x.total), D)])
    grille = ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#9aa8b1"))
    elements.append(tableau(lignes, [10, 66, 22, 20, 30, 32], [grille], repeatRows=1))
    totaux = [[P(a), P(f"<b>{argent(b)} {v.devise}</b>", D)] for a, b in (("Total à payer", v.total), ("Montant payé", v.paye), ("Solde restant", v.solde))]
    elements += [Spacer(1, 4 * mm), tableau(totaux, [40, 45], [grille], hAlign="RIGHT")]
    paiements = [[P("<b>Date</b>"), P("<b>Mode de paiement</b>"), P("<b>Montant</b>", D)]]
    for p in v.paiements.order_by("date"):
        paiements.append([P(f"{timezone.localtime(p.date):%d/%m/%Y}"), P(p.mode), P(f"{argent(p.montant)} {v.devise}", D)])
    if len(paiements) > 1:
        elements += [Spacer(1, 5 * mm), tableau(paiements, [30, 50, 40], [grille], hAlign="LEFT", repeatRows=1)]
    elements += [Spacer(1, 16 * mm), tableau([[P("Signature du client"), P(f"Pour {escape(s.nom)}", D)]], [90, 90], []),
        Spacer(1, 20 * mm), P(f"<i>{escape(s.pied_facture)}</i>")]
    def page(c, doc):
        c.setFont("Helvetica", 8)
        c.drawRightString(A4[0] - 15 * mm, 8 * mm, f"{v.numero} - page {doc.page}")
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=15 * mm,
        title=v.numero).build(elements, onFirstPage=page, onLaterPages=page)
    buf.seek(0)
    return buf
