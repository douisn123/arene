"""Meindjo Bank - DEMO fictive (aucune banque réelle, aucun argent réel)."""
import csv
import hmac
import io
import json
import os
import re
import secrets
import urllib.request
from datetime import date
from functools import wraps

from dotenv import load_dotenv
from flask import Flask, Response, abort, flash, redirect, render_template, request, session, url_for

load_dotenv()  # lit .env en local

# En local, Flask sert public/ ; sur Vercel, public/ est servi par le CDN.
app = Flask(__name__, static_folder="public", static_url_path="")
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")

# Seul compte accepté : identifiants de démonstration publics.
DEMO_EMAIL = "demo@meindjobank.com"
DEMO_PASSWORD = "Demo2026!"
START_BALANCE = 25000.00
START_SAVINGS = 8000.00
DIRECT_DEBITS = [
    {"id": "power", "name": "Sample Energy", "amount": 72.00, "day": 5},
    {"id": "phone", "name": "Imaginary Mobile", "amount": 19.99, "day": 12},
    {"id": "insure", "name": "Specimen Insurance", "amount": 34.50, "day": 20},
]

DEFAULT_BENEFICIARIES = [
    {"id": 1, "name": "Alex Example", "iban": "DEMO0000000001", "bic": "DEMOFRXX",
     "bank": "Sample Bank", "email": "alex@example.com", "address": "1 Example Street"},
    {"id": 2, "name": "Sam Sample", "iban": "DEMO0000000002", "bic": "DEMOCHXX",
     "bank": "Specimen Bank", "email": "sam@example.com", "address": "2 Sample Road"},
]
DEFAULT_TRANSACTIONS = [
    {"date": "2026-12-01", "label": "Fictional salary", "amount": 4200.00},
    {"date": "2026-11-28", "label": "Fictional rent", "amount": -1350.00},
    {"date": "2026-11-25", "label": "Imaginary restaurant", "amount": -64.50},
]
CARDS = [
    {"id": "black", "name": "Meindjo Black", "last": "0000", "kind": "Debit"},
    {"id": "gold", "name": "Meindjo Gold", "last": "1111", "kind": "Virtual"},
]


def notify_owner(amount):
    """E-mail de démo via Resend, envoyé UNIQUEMENT à l'adresse fixe DEMO_NOTIFY_EMAIL."""
    api_key = os.environ.get("RESEND_API_KEY")
    sender = os.environ.get("FROM_EMAIL")
    recipient = os.environ.get("DEMO_NOTIFY_EMAIL")
    if not (api_key and sender and recipient) or session.get("emails_sent", 0) >= 3:
        return
    payload = {
        "from": sender,
        "to": [recipient],
        "subject": "[DEMO] Simulated transfer - no money moved",
        "text": f"FICTIONAL DEMO. A transfer of EUR {amount:,.2f} was simulated. "
                "Meindjo is not a real bank and no money was sent.",
    }
    req = urllib.request.Request(
        "https://api.resend.com/emails",
        data=json.dumps(payload).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
                 "User-Agent": "meindjo-demo/1.0"},
    )
    try:
        urllib.request.urlopen(req, timeout=8).close()
        session["emails_sent"] = session.get("emails_sent", 0) + 1
        flash("Demo notification email sent to the project owner.", "ok")
    except OSError as error:
        app.logger.warning("Resend failed: %s", error)
        flash("The demo email could not be sent.", "error")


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
        if not sent or not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()):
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


@app.route("/")
def home():
    return render_template("home.html")


INFO_PAGES = {
    "accounts": ("Accounts", "See a sample balance and recent activity in the demo dashboard."),
    "cards": ("Cards", "Preview two specimen cards and try freezing them."),
    "savings": ("Savings", "An example of where savings goals could be presented."),
    "loans": ("Loans", "An example of where loan information could be presented."),
    "business": ("Business", "An example of a space for company services."),
    "help": ("Help", "Sign in with the demo access shown on the home page, then explore."),
}


@app.route("/info/<slug>")
def info(slug):
    if slug not in INFO_PAGES:
        abort(404)
    title, text = INFO_PAGES[slug]
    return render_template("info.html", title=title, text=text)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        # Les valeurs saisies ne sont ni enregistrées ni journalisées.
        if (request.form.get("email") == DEMO_EMAIL
                and request.form.get("password") == DEMO_PASSWORD):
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
        flash("Use only the demo credentials shown.", "error")
    return render_template("login.html", email=DEMO_EMAIL, password=DEMO_PASSWORD)


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", balance=session["balance"],
                           savings=session.get("savings", START_SAVINGS),
                           transactions=session["transactions"][:6])


@app.route("/transfer/preview")
@login_required
def transfer_preview():
    """Aperçu à l'écran uniquement : rien n'est envoyé au bénéficiaire."""
    last = session.get("last_transfer")
    if not last:
        return redirect(url_for("transfer"))
    return render_template("preview.html", t=last)


@app.route("/savings", methods=["GET", "POST"])
@login_required
def savings():
    saved = session.get("savings", START_SAVINGS)
    if request.method == "POST":
        try:
            amount = round(float(request.form.get("amount", "").replace(",", ".")), 2)
        except ValueError:
            amount = 0
        if not 0 < amount <= session["balance"]:
            flash("Invalid amount or higher than the fictional balance.", "error")
        else:
            session["balance"] = round(session["balance"] - amount, 2)
            session["savings"] = round(saved + amount, 2)
            entry = {"date": date.today().isoformat(), "label": "Moved to savings", "amount": -amount}
            session["transactions"] = [entry] + session["transactions"][:9]
            flash("Simulation complete: your fictional savings were updated.", "ok")
        return redirect(url_for("savings"))
    return render_template("savings.html", savings=saved, balance=session["balance"])


@app.route("/direct-debits", methods=["GET", "POST"])
@login_required
def direct_debits():
    paused = set(session.get("paused", []))
    if request.method == "POST":
        debit_id = request.form.get("debit")
        if debit_id in {d["id"] for d in DIRECT_DEBITS}:
            session["paused"] = list(paused ^ {debit_id})
        return redirect(url_for("direct_debits"))
    return render_template("direct_debits.html", debits=DIRECT_DEBITS, paused=paused)


@app.route("/credit-centre")
@login_required
def credit_centre():
    return render_template("credit.html")


@app.route("/statements")
@login_required
def statements():
    return render_template("statements.html", transactions=session["transactions"])


@app.route("/statements/download")
@login_required
def download_statement():
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["FICTIONAL DEMO - NOT A BANK STATEMENT - NO REAL MONEY"])
    writer.writerow(["date", "label", "demo amount (EUR)"])
    for t in session["transactions"]:
        writer.writerow([t["date"], t["label"], f"{t['amount']:.2f}"])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=meindjo-demo-activity.csv"})


@app.route("/my-data")
@login_required
def my_data():
    return render_template("my_data.html", email=DEMO_EMAIL)


@app.route("/cards", methods=["GET", "POST"])
@login_required
def cards():
    if request.method == "POST":
        card_id = request.form.get("card")
        if card_id in {c["id"] for c in CARDS}:
            frozen = set(session["frozen"])
            frozen ^= {card_id}
            session["frozen"] = list(frozen)
        return redirect(url_for("cards"))
    return render_template("cards.html", cards=CARDS, frozen=session["frozen"])


@app.route("/beneficiaries", methods=["GET", "POST"])
@login_required
def beneficiaries():
    items = session["beneficiaries"]
    if request.method == "POST":
        limits = {"name": 30, "iban": 34, "bic": 11, "bank": 30, "email": 40, "address": 50}
        data = {key: request.form.get(key, "").strip()[:size] for key, size in limits.items()}
        data["iban"] = data["iban"].replace(" ", "").upper()
        data["bic"] = data["bic"].upper()
        if not all(data.values()):
            flash("All fields are required.", "error")
        elif not re.fullmatch(r"DEMO[0-9]{4,30}", data["iban"]):
            flash("Use a demo IBAN: DEMO followed by digits. Never enter a real IBAN.", "error")
        elif not re.fullmatch(r"DEMO[A-Z0-9]{4,7}", data["bic"]):
            flash("Use a demo BIC starting with DEMO, e.g. DEMOFRXX.", "error")
        elif not data["email"].lower().endswith("@example.com"):
            flash("Use a fictional email ending in @example.com.", "error")
        elif len(items) >= 6:
            flash("The demo allows 6 beneficiaries at most.", "error")
        else:
            new_id = max((b["id"] for b in items), default=0) + 1
            session["beneficiaries"] = items + [{"id": new_id, **data}]
            flash("Fictional beneficiary added and selected.", "ok")
            return redirect(url_for("transfer", beneficiary=new_id))
        return redirect(url_for("beneficiaries"))
    return render_template("beneficiaries.html", beneficiaries=items)


@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfer():
    items = session["beneficiaries"]
    if request.method == "POST":
        target = next((b for b in items if str(b["id"]) == request.form.get("beneficiary")), None)
        try:
            amount = round(float(request.form.get("amount", "").replace(",", ".")), 2)
        except ValueError:
            amount = 0
        if not target:
            flash("Choose a beneficiary.", "error")
        elif not 0 < amount <= session["balance"]:
            flash("Invalid amount or higher than the fictional balance.", "error")
        else:
            session["balance"] = round(session["balance"] - amount, 2)
            entry = {"date": date.today().isoformat(),
                     "label": f"Simulated transfer: {target['name']}", "amount": -amount}
            session["transactions"] = [entry] + session["transactions"][:9]
            flash("Simulation complete: no money was sent.", "ok")
            notify_owner(amount)
            session["last_transfer"] = {"name": target["name"], "email": target.get("email", ""),
                                        "amount": amount}
            return redirect(url_for("transfer_preview"))
        return redirect(url_for("transfer"))
    return render_template("transfer.html", beneficiaries=items, balance=session["balance"],
                           selected=request.args.get("beneficiary", type=int))


if __name__ == "__main__":
    app.run(debug=True)
