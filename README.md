# Infinity Booste — bot Telegram

Bot Aiogram 3 avec paiements Telegram Stars et Crypto Pay (USDT), base Supabase PostgreSQL, hébergé sur Railway.

## Installation locale
    python -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env   # puis remplir les valeurs
    pytest
    python -m bot.main

## Déploiement Railway
1. Pousser le dépôt sur GitHub (dépôt privé).
2. Railway : New Project > Deploy from GitHub repo.
3. Renseigner les variables du fichier .env.example dans l'onglet Variables.
4. Crypto Pay : dans @CryptoBot > Crypto Pay > Webhooks, définir l'URL
   `https://<ton-domaine-railway>/cryptopay/webhook`.

## Règles
- Bonus de bienvenue : 30 PRO, une seule fois par compte.
- Administration : chaque action est journalisée. Un compte suspendu ne peut plus rien faire. Les corrections de solde sont des lignes du registre, jamais une modification directe.
- Liens de paiement : un payeur ne paie qu'une fois un lien. Publicités : 0,5 PRO par vue éligible après 24 h, sans double crédit.
- Campagnes : coût débité à la création, remboursement de la partie non exécutée à l'annulation (une fois). Abonnés : 2 PRO payés, 3 PRO au participant. Bot : 3 PRO payés, 5 PRO au participant.
- Parrainage : 20 PRO au parrain, 10 % des récompenses de missions du filleul pendant un an. Pas de commission sur les commissions.
- 1 Telegram Star = 5 PRO ; 400 PRO = 1 USDT (références comptables, pas de retrait).
- Chaque paiement est crédité une seule fois (contrainte UNIQUE sur external_id).
- Ne jamais committer le fichier .env.
