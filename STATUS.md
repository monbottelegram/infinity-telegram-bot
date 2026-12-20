# Infinity Booste : état du projet

## Fonctionnalités livrées (bot Telegram uniquement, pas de Mini App)
- Bloc 1 : bonus de bienvenue (30 PRO, une fois), portefeuille, historique.
- Bloc 2 : parrainage (20 PRO au parrain, 10 % des missions du filleul pendant 1 an), missions (abonnement vérifié, promotions validées par l'admin).
- Bloc 3 : campagnes « Acheter des abonnés » (2 PRO payés / 3 PRO au participant) et « Propulser un bot » (3 PRO / 5 PRO), annulation avec remboursement.
- Bloc 4 : bonus premier achat +25 %, codes bonus, transferts de PRO, coffre mystère (3 invitations + 10 missions par jour, 50 à 100 PRO).
- Bloc 5 : liens de paiement entre utilisateurs, monétisation des chaînes.
- Bloc 6 : administration dans Telegram, suspension, corrections traçables, journal des actions, réglages.
- Bloc 7 : publicités créées par l'administrateur (illimitées, manuelles ou mensuelles, bouton et image), vérification des vues toutes les heures, aucune suppression automatique, statistiques admin.
- Paiements : Telegram Stars (XTR) et Crypto Pay (USDT), webhook signé, anti-doublon.

## Points bloquants avant production
1. **Vues publicitaires** : `fetch_views` (bot/ads_worker.py) renvoie toujours None. Aucune publicité n'est rémunérée tant que ce n'est pas branché. Source possible : statistiques du canal via un compte administrateur (API complète de Telegram), à vérifier.
2. **Tests non exécutés** : `pytest` doit être lancé en local ou sur Railway. Le code compile, mais n'a jamais été exécuté contre Telegram, Supabase ou Crypto Pay.
3. **Base existante** : si la table `infinity_channel_ads` (bloc 5) existe déjà, la supprimer à la main.
4. **Écarts économiques** : 1 PRO sur les abonnés et 2 PRO sur les bots, financés par la plateforme.

## Mise en route
1. Copier `.env.example` en `.env` (ou variables Railway) et remplir les valeurs.
2. `pip install -r requirements.txt` puis `pytest`.
3. `python -m bot.main` en local, avec `CRYPTOPAY_TESTNET=true`.
4. Déployer sur Railway, puis configurer le webhook Crypto Pay.
