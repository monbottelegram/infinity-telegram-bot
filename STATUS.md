# Infinity Booste : état du projet (après les lots 1, 2 et 3)

## Lot 1 : navigation
- /start affiche l'accueil et les 8 rubriques en boutons (Administration seulement pour ADMIN_IDS).
- Retour, Accueil et Actualiser dans chaque rubrique. Les messages sont modifiés, pas recréés.
- /menu rouvre le menu. Les commandes existantes restent actives.

## Lot 2 : menus métiers
- Historique paginé, détail et annulation de campagne (remboursement une seule fois).
- Preuves de mission pour les bots : message transféré, origine vérifiée, preuve unique (index).
- Validation administrateur avec notifications au participant et au parrain.
- Cadeaux avec récapitulatif. Achat de PRO (Stars et Crypto Pay) depuis le menu.

## Lot 3 : chaînes et administration
- Ajout de chaîne par bouton (lien startchannel), détection automatique (my_chat_member).
- Vérification de l'auteur de l'ajout (admin), des permissions (can_post_messages).
- Vérification manuelle, retrait de l'espace (l'historique est conservé), notifications.
- Tableau de bord : recherche d'utilisateur, codes bonus (désactivation), campagnes par statut, paiements et chaînes.
- Journal avec anciennes et nouvelles valeurs (suspension, désactivation de code).

## Limites connues
1. Vues publicitaires : non lues (fetch_views renvoie None). Aucune vue n'est rémunérée.
2. Preuve de bot : prouve qu'un message du bot cible a été transféré, pas quel utilisateur a démarré le bot.
3. Lien startchannel : paramètres à vérifier sur un vrai compte Telegram.
4. Motif de refus de mission : non implémenté.
5. Filtre de campagnes : par statut seulement (pas par type ou date).
6. Bots promus distingués des chaînes : pas de modèle séparé.
7. Tests : tests unitaires seulement. Aucun test n'a été exécuté contre Telegram, Supabase ou Crypto Pay.
8. Migrations : ajouts seulement, rejouées à chaque démarrage (pas de dossier de migrations numéroté).

## Mise en route
1. Variables Railway : BOT_TOKEN, DATABASE_URL, CRYPTOPAY_TOKEN, ADMIN_IDS, BOT_USERNAME, etc.
2. pip install -r requirements.txt puis pytest.
3. Commande de démarrage : python main.py.
4. Webhook Crypto Pay : https://<domaine>/cryptopay/webhook.
