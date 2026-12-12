import csv
import hmac
import io
import json
import logging
import math
import os
import re
import secrets
import urllib.error
import urllib.request
from pathlib import Path
from functools import wraps
import base64
from datetime import date, datetime
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
)
from dotenv import load_dotenv
from flask import (
    Flask, Response, abort, flash, redirect,
    render_template, request, session, url_for
)

load_dotenv(
    dotenv_path=Path(__file__).resolve().parent / ".env",
    override=True
)

api_key = os.getenv("RESEND_API_KEY", "").strip()

print("CLE CHARGEE :", bool(api_key))
print("FORMAT RE_ :", api_key.startswith("re_"))
print("LONGUEUR :", len(api_key))
# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

app = Flask(__name__, static_folder="public", static_url_path="")

app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
)

if app.secret_key == "dev-only-change-me":
    app.logger.warning(
        "Clé secrète de développement utilisée. "
        "Configurez SECRET_KEY dans .env avant le déploiement."
    )

EMAIL = "nom@meindjobank.com"
PASSWORD = "Demo2026!"

START_BALANCE = 50000000.00
START_SAVINGS = 58000000.00

# INFORMATIONS DU TITULAIRE — COMPTE FICTIF DE DÉMONSTRATION
DEMO_ACCOUNT = {
    "name": "Jeanson Rolland SYLVIE",
    "address": "12 Rue de Paris, 75001 Paris, France",
    "bank": "Global Bank",
    "iban": "FR76 XXXX XXXX XXXX XXXX XXXX XXX",
    "bic": "MEINFRPP"
}
# --------------------------------------------------
# DONNEES FICTIVES
# --------------------------------------------------

DIRECT_DEBITS = [
    {"id": "power", "name": "Sample Energy", "amount": 72.00, "day": 5},
    {"id": "phone", "name": "Imaginary Mobile", "amount": 19.99, "day": 12},
    {"id": "insure", "name": "Specimen Insurance", "amount": 34.50, "day": 20},
]

DEFAULT_BENEFICIARIES = [
    {
        "id": 1,
        "name": "Alex Example",
        "iban": "FR764321654000876430",
        "bic": "SMOFRXX",
        "bank": "Sample Bank",
        "email": "alex@example.com",
        "address": "1 Example Street",
    },
    {
        "id": 2,
        "name": "Sam Sample",
        "iban": "FR764014826502876430",
        "bic": "SOCGEN",
        "bank": "Specimen Bank",
        "email": "sam@example.com",
        "address": "2 Sample Road",
    },
]

DEFAULT_TRANSACTIONS = [
    {"date": "2026-12-01", "label": "Fictional salary", "amount": 4200.00},
    {"date": "2026-11-28", "label": "Fictional rent", "amount": -1350.00},
    {"date": "2026-11-25", "label": "Imaginary restaurant", "amount": -64.50},
]

CARDS = [
    {"id": "black", "name": "Global Black", "last": "0000", "kind": "Debit"},
    {"id": "gold", "name": "Global Gold", "last": "1111", "kind": "Virtual"},
]


# --------------------------------------------------
# OUTIL DE VALIDATION DES MONTANTS
# --------------------------------------------------

def parse_amount(value):
    """Convertit un montant en nombre valide, arrondi à deux décimales."""
    try:
        amount = float(value.replace(",", "."))
        if not math.isfinite(amount):
            return 0
        return round(amount, 2)
    except (ValueError, TypeError, AttributeError):
        return 0


# --------------------------------------------------
# EMAIL RESEND
# --------------------------------------------------



def notify_owner(amount, beneficiary_name, beneficiary_email):
    """Envoie un PDF de confirmation de simulation au bénéficiaire."""

    api_key = os.environ.get("RESEND_API_KEY", "").strip()
    sender = os.environ.get("FROM_EMAIL", "").strip()

    if not api_key or not sender or not beneficiary_email:
        app.logger.warning("Configuration Resend incomplète.")
        flash("E-mail non envoyé : configuration incomplète.", "error")
        return False

    # Création du PDF en mémoire
    pdf_buffer = io.BytesIO()

    document = SimpleDocTemplate(
        pdf_buffer,
        pagesize=A4,
        rightMargin=25 * mm,
        leftMargin=25 * mm,
        topMargin=25 * mm,
        bottomMargin=25 * mm,
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="Brand",
        parent=styles["Title"],
        textColor=colors.HexColor("#183B35"),
        fontSize=24,
        alignment=1,
    ))

    styles.add(ParagraphStyle(
        name="Warning",
        parent=styles["Normal"],
        textColor=colors.HexColor("#A33A32"),
        fontSize=11,
        alignment=1,
        leading=16,
    ))

    story = [
        Paragraph("Global B a n k", styles["Brand"]),
        Spacer(1, 12 * mm),
        Paragraph("TRANSFER CONFIRMATION", styles["Heading1"]),
        Spacer(1, 5 * mm),
        Paragraph("CONFIRMATION — PAYMENT", styles["Warning"]),
        Spacer(1, 12 * mm),
    ]

    details = [
    ["EXPEDITEUR — Titulaire", escape(DEMO_ACCOUNT["name"])],
    ["Adresse de l'expéditeur", escape(DEMO_ACCOUNT["address"])],
    ["Banque de l'expéditeur", escape(DEMO_ACCOUNT["bank"])],
    ["RIB / IBAN de l'expéditeur", escape(DEMO_ACCOUNT["iban"])],
    ["BIC de l'expéditeur", escape(DEMO_ACCOUNT["bic"])],
    ["Bénéficiaire", escape(beneficiary_name)],
    ["Email du bénéficiaire", escape(beneficiary_email)],
    ["Montant simulé", f"{amount:,.2f} EUR"],
    ["Date", datetime.now().strftime("%d/%m/%Y %H:%M")],
    ["Statut", "Simulation terminée"],
]

    table = Table(details, colWidths=[50 * mm, 95 * mm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EDF2F0")),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#183B35")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D5DEDA")),
        ("PADDING", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))

    story.append(table)
    story.append(Spacer(1, 15 * mm))
    story.append(Paragraph(
        "<b>We would like to inform:</b> you that your transfer has been successfully completed"
         
        "However, we invite you to settle the applicable VAT charges. "
         "so that the funds can be effectively credited to your bank account.",
        styles["Warning"],
    ))

    document.build(story)

    pdf_content = base64.b64encode(
        pdf_buffer.getvalue()
    ).decode("ascii")

    payload = {
        "from": sender,
        "to": [beneficiary_email],
        "subject": "Global transfer confirmation",
        "text": (
            f"Hello {beneficiary_name},\n\n"
            "Please find attached the confirmation of your transfer. "
            f"transfer of {amount:.2f} EUR.\n\n"
            
        ),
        "attachments": [{
            "filename": "Global-transfer-confirmation.pdf",
            "content": pdf_content,
        }],
    }

    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "meindjo-demo/1.0",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            response.read()

        flash("TRANSFER CONFIRMATION SENT.", "ok")
        return True

    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        app.logger.error(
            "Erreur Resend HTTP %s : %s", error.code, details
        )
        flash("Resend a refusé l'envoi du PDF.", "error")
        return False

    except (urllib.error.URLError, TimeoutError, OSError) as error:
        app.logger.error("Erreur Resend : %s", error)
        flash("Impossible de contacter Resend.", "error")
        return False




# --------------------------------------------------
# FILTRES ET SECURITE
# --------------------------------------------------

@app.template_filter("eur")
def eur(value):
    return f"{'-' if value < 0 else ''}€{abs(value):,.2f}"


@app.context_processor
def inject_csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)

    return {"csrf_token": session["csrf"]}


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        expected = session.get("csrf", "")

        if not sent or not expected or not hmac.compare_digest(sent, expected):
            abort(400)


@app.after_request
def no_index(response):
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))

        return view(*args, **kwargs)

    return wrapped


# --------------------------------------------------
# PAGES PUBLIQUES
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("home.html")


INFO_PAGES = {
    "accounts": (
        "Accounts",
        "See a sample balance and recent activity dashboard."
    ),
    "cards": (
        "Cards",
        "Preview two specimen cards and try freezing them."
    ),
    "savings": (
        "Savings",
        "An example of where savings goals could be presented."
    ),
    "loans": (
        "Loans",
        "An example of where loan information could be presented."
    ),
    "business": (
        "Business",
        "An example of a space for company services."
    ),
    "help": (
        "Help",
        "Information about this fictional demonstration."
    ),
}


@app.route("/info/<slug>")
def info(slug):
    if slug not in INFO_PAGES:
        abort(404)

    title, text = INFO_PAGES[slug]

    return render_template(
        "info.html",
        title=title,
        text=text,
    )


# --------------------------------------------------
# CONNEXION
# --------------------------------------------------

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "")
        password = request.form.get("password", "")

        if email == EMAIL and password == PASSWORD:
            session.clear()

            session.update(
                logged_in=True,
                balance=START_BALANCE,
                beneficiaries=DEFAULT_BENEFICIARIES,
                transactions=DEFAULT_TRANSACTIONS,
                frozen=[],
                savings=START_SAVINGS,
                paused=[],
            )

            return redirect(url_for("dashboard"))

        flash(
            "Adresse e-mail ou mot de passe incorrect.",
            "error",
        )

    # Ne jamais renvoyer le mot de passe au navigateur.
    return render_template("login.html", email=EMAIL)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


# --------------------------------------------------
# TABLEAU DE BORD
# --------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    return render_template(
        "dashboard.html",
        balance=session["balance"],
        savings=session.get("savings", START_SAVINGS),
        transactions=session["transactions"][:6],
    )


# --------------------------------------------------
# APERCU DE SIMULATION
# --------------------------------------------------

@app.route("/transfer/preview")
@login_required
def transfer_preview():
    last = session.get("last_transfer")

    if not last:
        return redirect(url_for("transfer"))

    return render_template("preview.html", t=last)


# --------------------------------------------------
# EPARGNE
# --------------------------------------------------

@app.route("/savings", methods=["GET", "POST"])
@login_required
def savings():
    saved = session.get("savings", START_SAVINGS)

    if request.method == "POST":
        amount = parse_amount(request.form.get("amount", ""))

        if not 0 < amount <= session["balance"]:
            flash(
                "Montant invalide ou supérieur au solde fictif.",
                "error",
            )
        else:
            session["balance"] = round(
                session["balance"] - amount,
                2,
            )

            session["savings"] = round(saved + amount, 2)

            entry = {
                "date": date.today().isoformat(),
                "label": "Moved to savings",
                "amount": -amount,
            }

            session["transactions"] = (
                [entry] + session["transactions"][:9]
            )

            flash(
                "Simulation terminée : votre épargne fictive a été mise à jour.",
                "ok",
            )

        return redirect(url_for("savings"))

    return render_template(
        "savings.html",
        savings=saved,
        balance=session["balance"],
    )


# --------------------------------------------------
# PRELEVEMENTS
# --------------------------------------------------

@app.route("/direct-debits", methods=["GET", "POST"])
@login_required
def direct_debits():
    paused = set(session.get("paused", []))

    if request.method == "POST":
        debit_id = request.form.get("debit")

        if debit_id in {d["id"] for d in DIRECT_DEBITS}:
            session["paused"] = list(paused ^ {debit_id})

        return redirect(url_for("direct_debits"))

    return render_template(
        "direct_debits.html",
        debits=DIRECT_DEBITS,
        paused=paused,
    )


# --------------------------------------------------
# CREDIT
# --------------------------------------------------

@app.route("/credit-centre")
@login_required
def credit_centre():
    return render_template("credit.html")


# --------------------------------------------------
# RELEVES
# --------------------------------------------------

@app.route("/statements")
@login_required
def statements():
    return render_template(
        "statements.html",
        transactions=session["transactions"],
    )


@app.route("/statements/download")
@login_required
def download_statement():
    out = io.StringIO()
    writer = csv.writer(out)

    writer.writerow([
        "Date",
        "Description",
        "Montant (EUR)",
    ])

    for transaction in session["transactions"]:
        writer.writerow([
            transaction["date"],
            transaction["label"],
            f"{transaction['amount']:.2f}",
        ])

    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
                "attachment; filename=meindjo-activity.csv"
        },
    )


# --------------------------------------------------
# DONNEES PERSONNELLES
# --------------------------------------------------

@app.route("/my-data")
@login_required
def my_data():
    return render_template(
        "my_data.html",
        email=EMAIL,
    )


# --------------------------------------------------
# CARTES
# --------------------------------------------------

@app.route("/cards", methods=["GET", "POST"])
@login_required
def cards():
    if request.method == "POST":
        card_id = request.form.get("card")

        if card_id in {card["id"] for card in CARDS}:
            frozen = set(session["frozen"])
            frozen ^= {card_id}
            session["frozen"] = list(frozen)

        return redirect(url_for("cards"))

    return render_template(
        "cards.html",
        cards=CARDS,
        frozen=session["frozen"],
    )


# --------------------------------------------------
# BENEFICIAIRES
# --------------------------------------------------

@app.route("/beneficiaries", methods=["GET", "POST"])
@login_required
def beneficiaries():
    items = session["beneficiaries"]

    if request.method == "POST":
        limits = {
            "name": 30,
            "iban": 34,
            "bic": 11,
            "bank": 30,
            "email": 100,
            "address": 50,
        }

        data = {
            key: request.form.get(key, "").strip()[:size]
            for key, size in limits.items()
        }

        data["iban"] = data["iban"].replace(" ", "").upper()
        data["bic"] = data["bic"].upper()

        if not all(data.values()):
            flash("Tous les champs sont obligatoires.", "error")

        elif not re.fullmatch(r"[A-Z0-9]{4,34}", data["iban"]):
            flash("IBAN de démonstration invalide.", "error")

        elif not re.fullmatch(r"[A-Z0-9]{4,11}", data["bic"]):
            flash("Code BIC invalide.", "error")

        elif not re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+",
            data["email"],
        ):
            flash("Adresse e-mail invalide.", "error")

        elif len(items) >= 40:
            flash("40 bénéficiaires maximum.", "error")

        else:
            new_id = max(
                (
                    beneficiary["id"]
                    for beneficiary in items
                ),
                default=0,
            ) + 1

            session["beneficiaries"] = items + [
                {"id": new_id, **data}
            ]

            flash("Bénéficiaire fictif ajouté.", "ok")

            return redirect(
                url_for("transfer", beneficiary=new_id)
            )

        return redirect(url_for("beneficiaries"))

    return render_template(
        "beneficiaries.html",
        beneficiaries=items,
    )


# --------------------------------------------------
# SIMULATION DE VIREMENT
# --------------------------------------------------
@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfer():
    items = session["beneficiaries"]

    if request.method == "POST":
        target = next(
            (
                beneficiary
                for beneficiary in items
                if str(beneficiary["id"])
                == request.form.get("beneficiary")
            ),
            None,
        )

        amount = parse_amount(
            request.form.get("amount", "")
        )

        if not target:
            flash("Choisissez un bénéficiaire.", "error")

        elif not target.get("email"):
            flash(
                "Ce bénéficiaire ne possède pas d'adresse email.",
                "error",
            )

        elif not 0 < amount <= session["balance"]:
            flash(
                "Montant invalide ou supérieur au solde fictif.",
                "error",
            )

        else:
            # Modification du solde fictif uniquement.
            session["balance"] = round(
                session["balance"] - amount,
                2,
            )

            entry = {
                "date": date.today().isoformat(),
                "label": f"Simulation vers {target['name']}",
                "amount": -amount,
            }

            session["transactions"] = (
                [entry] + session["transactions"][:9]
            )

            session["last_transfer"] = {
    "sender_name": DEMO_ACCOUNT["name"],
    "sender_address": DEMO_ACCOUNT["address"],
    "sender_bank": DEMO_ACCOUNT["bank"],
    "sender_iban": DEMO_ACCOUNT["iban"],
    "sender_bic": DEMO_ACCOUNT["bic"],
    "name": target["name"],
    "email": target["email"],
    "amount": amount,
}

            # Notification de simulation au bénéficiaire.
            notify_owner(
                amount,
                target["name"],
                target["email"],
            )

            flash(
                "Your money has been sent successfully..",
                "ok",
            )

            return redirect(url_for("transfer_preview"))

        return redirect(url_for("transfer"))

    return render_template(
        "transfer.html",
        beneficiaries=items,
        balance=session["balance"],
        selected=request.args.get("beneficiary", type=int),
    )


# --------------------------------------------------
# DEMARRAGE LOCAL
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        debug=os.environ.get("FLASK_DEBUG", "1") == "1"
    )
