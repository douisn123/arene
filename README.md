# Meindjo Bank — démo fictive (Flask)

Ce n'est pas une banque. Données inventées, aucune opération réelle.

## Lancer dans VS Code
Ouvrez le dossier `meindjo`, puis dans le terminal :

    python -m venv .venv
    .venv\Scripts\activate          # Windows
    source .venv/bin/activate       # Mac / Linux
    pip install -r requirements.txt
    python app.py

Ouvrez http://127.0.0.1:5000

Identifiant : demo@meindjobank.com
Mot de passe : Demo2026!

## E-mails avec Resend (facultatif)
Copiez `.env.example` en `.env` et remplissez :
- `RESEND_API_KEY` : clé créée sur resend.com
- `FROM_EMAIL` : expéditeur. `onboarding@resend.dev` sert aux tests et n'envoie qu'à
  l'adresse de votre compte Resend ; sinon, vérifiez votre propre domaine.
- `DEMO_NOTIFY_EMAIL` : votre adresse, seule destinataire possible

Après chaque virement simulé, un e-mail marqué [DEMO] est envoyé (3 maximum par session).

## Mettre en ligne sur Vercel
1. Envoyez le dossier sur un dépôt GitHub.
2. Sur vercel.com : Add New > Project > importez le dépôt.
3. Settings > Environment Variables : ajoutez `SECRET_KEY` (longue valeur aléatoire), ainsi que `RESEND_API_KEY`,
   `FROM_EMAIL` et `DEMO_NOTIFY_EMAIL`. Pour générer la clé :
   `python -c "import secrets;print(secrets.token_hex(32))"`
4. Redéployez.

Sans GitHub : `npm i -g vercel`, puis `vercel` et `vercel --prod`.

Les données de la démo restent dans le cookie de session et sont remises à zéro
à chaque connexion. Il n'y a pas de base de données.
Doc : https://vercel.com/docs/frameworks/backend/flask
