-- Tables Infinity Booste : préfixe infinity_ pour rester isolées des tables BRA.

CREATE TABLE IF NOT EXISTS infinity_users (
    telegram_id   BIGINT PRIMARY KEY,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS infinity_wallets (
    telegram_id   BIGINT PRIMARY KEY REFERENCES infinity_users(telegram_id),
    balance_pro   BIGINT NOT NULL DEFAULT 0 CHECK (balance_pro >= 0),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Registre des opérations. external_id est unique : une même opération
-- ne peut être comptabilisée qu'une fois.
CREATE TABLE IF NOT EXISTS infinity_transactions (
    id            BIGSERIAL PRIMARY KEY,
    telegram_id   BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    kind          TEXT NOT NULL,
    amount_pro    BIGINT NOT NULL,
    external_id   TEXT UNIQUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Bloc 2 : parrainage. Un filleul n'a qu'un seul parrain.
CREATE TABLE IF NOT EXISTS infinity_referrals (
    referee_id    BIGINT PRIMARY KEY REFERENCES infinity_users(telegram_id),
    referrer_id   BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (referee_id <> referrer_id)
);

-- Bloc 2 : missions proposées aux utilisateurs.
CREATE TABLE IF NOT EXISTS infinity_tasks (
    id            BIGSERIAL PRIMARY KEY,
    kind          TEXT NOT NULL CHECK (kind IN ('subscribe', 'promote')),
    title         TEXT NOT NULL,
    target_url    TEXT NOT NULL,
    chat_ref      TEXT,               -- @chaine ou identifiant, requis pour 'subscribe'
    reward_pro    BIGINT NOT NULL CHECK (reward_pro > 0),
    active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Bloc 2 : participations. Une seule par utilisateur et par mission.
CREATE TABLE IF NOT EXISTS infinity_task_completions (
    id            BIGSERIAL PRIMARY KEY,
    task_id       BIGINT NOT NULL REFERENCES infinity_tasks(id),
    telegram_id   BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    status        TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'rejected')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (task_id, telegram_id)
);

-- Bloc 3 : campagnes. Le coût est débité à la création (fonds bloqués) ;
-- les parties non exécutées sont remboursées à l'annulation.
CREATE TABLE IF NOT EXISTS infinity_promotions (
    id              BIGSERIAL PRIMARY KEY,
    owner_id        BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    kind            TEXT NOT NULL CHECK (kind IN ('followers', 'bot')),
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    target_url      TEXT NOT NULL,
    chat_ref        TEXT,
    quantity        BIGINT NOT NULL CHECK (quantity > 0),
    done            BIGINT NOT NULL DEFAULT 0 CHECK (done >= 0),
    unit_cost_pro   BIGINT NOT NULL CHECK (unit_cost_pro > 0),
    unit_reward_pro BIGINT NOT NULL CHECK (unit_reward_pro > 0),
    total_paid_pro  BIGINT NOT NULL CHECK (total_paid_pro > 0),
    status          TEXT NOT NULL CHECK (status IN ('active', 'completed', 'cancelled')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Lien entre une mission et la campagne qui l'a générée.
ALTER TABLE infinity_tasks ADD COLUMN IF NOT EXISTS promotion_id BIGINT REFERENCES infinity_promotions(id);

-- Bloc 4 : bonus. Premier achat (une seule fois par compte).
CREATE TABLE IF NOT EXISTS infinity_first_purchases (
    telegram_id   BIGINT PRIMARY KEY REFERENCES infinity_users(telegram_id),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Codes bonus créés par les utilisateurs, financés à l'avance.
CREATE TABLE IF NOT EXISTS infinity_codes (
    id                BIGSERIAL PRIMARY KEY,
    code              TEXT NOT NULL,
    creator_id        BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    validity_days     INT NOT NULL CHECK (validity_days BETWEEN 1 AND 30),
    max_beneficiaries INT NOT NULL CHECK (max_beneficiaries >= 1),
    claimed           INT NOT NULL DEFAULT 0,
    reward_pro        BIGINT NOT NULL CHECK (reward_pro >= 10),
    status            TEXT NOT NULL CHECK (status IN ('active', 'expired')),
    expires_at        TIMESTAMPTZ NOT NULL,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);
-- Un nom n'est unique que parmi les codes actifs : après expiration, il redevient libre.
CREATE UNIQUE INDEX IF NOT EXISTS infinity_codes_active_name ON infinity_codes (code) WHERE status = 'active';

CREATE TABLE IF NOT EXISTS infinity_code_claims (
    code_id       BIGINT REFERENCES infinity_codes(id),
    telegram_id   BIGINT REFERENCES infinity_users(telegram_id),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (code_id, telegram_id)
);

-- Transferts de PRO entre utilisateurs.
CREATE TABLE IF NOT EXISTS infinity_gifts (
    id            BIGSERIAL PRIMARY KEY,
    sender_id     BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    recipient_id  BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    amount_pro    BIGINT NOT NULL CHECK (amount_pro >= 10),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (sender_id <> recipient_id)
);

-- Coffre mystère : compteurs par jour (fuseau du Cameroun), remis à zéro chaque jour.
CREATE TABLE IF NOT EXISTS infinity_mystery_days (
    telegram_id   BIGINT REFERENCES infinity_users(telegram_id),
    day           DATE NOT NULL,
    invites       INT NOT NULL DEFAULT 0,
    tasks         INT NOT NULL DEFAULT 0,
    opened        BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (telegram_id, day)
);

-- Bloc 5 : liens de paiement entre utilisateurs. Un même payeur ne paie qu'une fois un lien donné.
CREATE TABLE IF NOT EXISTS infinity_payment_links (
    id            BIGSERIAL PRIMARY KEY,
    creator_id    BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    amount_pro    BIGINT NOT NULL CHECK (amount_pro >= 100),
    title         TEXT NOT NULL,
    description   TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS infinity_payment_records (
    link_id       BIGINT REFERENCES infinity_payment_links(id),
    payer_id      BIGINT REFERENCES infinity_users(telegram_id),
    amount_pro    BIGINT NOT NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (link_id, payer_id)
);

-- Bloc 5 : chaînes monétisées et publicités.
CREATE TABLE IF NOT EXISTS infinity_channels (
    id            BIGSERIAL PRIMARY KEY,
    owner_id      BIGINT NOT NULL REFERENCES infinity_users(telegram_id),
    chat_ref      TEXT NOT NULL UNIQUE,
    title         TEXT NOT NULL DEFAULT '',
    active        BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Bloc 6 : administration. Suspension de compte, journal des actions, réglages généraux.
ALTER TABLE infinity_users ADD COLUMN IF NOT EXISTS suspended BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE IF NOT EXISTS infinity_admin_logs (
    id            BIGSERIAL PRIMARY KEY,
    admin_id      BIGINT NOT NULL,
    action        TEXT NOT NULL,
    target        TEXT NOT NULL DEFAULT '',
    details       TEXT NOT NULL DEFAULT '',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS infinity_settings (
    key           TEXT PRIMARY KEY,
    value         TEXT NOT NULL,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Bloc 7 : publicités créées par l'administrateur, diffusées dans toutes les chaînes monétisées.
CREATE TABLE IF NOT EXISTS infinity_ads (
    id               BIGSERIAL PRIMARY KEY,
    title            TEXT NOT NULL,
    body             TEXT NOT NULL DEFAULT '',
    image_file_id    TEXT,
    button_text      TEXT,
    button_url       TEXT,
    schedule_day     INT CHECK (schedule_day IS NULL OR schedule_day BETWEEN 1 AND 28),
    last_run_month   TEXT,
    status           TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'deleted')),
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Une diffusion d'une publicité dans une chaîne. Les vues sont rémunérées au propriétaire de la chaîne.
CREATE TABLE IF NOT EXISTS infinity_ad_posts (
    id               BIGSERIAL PRIMARY KEY,
    ad_id            BIGINT NOT NULL REFERENCES infinity_ads(id),
    channel_id       BIGINT NOT NULL REFERENCES infinity_channels(id),
    message_id       BIGINT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'deleted')),
    credited_views   BIGINT NOT NULL DEFAULT 0,
    posted_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    deleted_at       TIMESTAMPTZ
);

-- Lot 2 : preuve de mission. Une preuve (message transféré d'un bot) ne peut servir qu'une fois.
ALTER TABLE infinity_task_completions ADD COLUMN IF NOT EXISTS proof_ref TEXT;
CREATE UNIQUE INDEX IF NOT EXISTS infinity_proof_unique ON infinity_task_completions (proof_ref) WHERE proof_ref IS NOT NULL;

-- Lot 3 : chaînes connectées automatiquement (my_chat_member).
ALTER TABLE infinity_channels ADD COLUMN IF NOT EXISTS chat_telegram_id BIGINT;
ALTER TABLE infinity_channels ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'connected';
ALTER TABLE infinity_channels ADD COLUMN IF NOT EXISTS permissions TEXT NOT NULL DEFAULT '';
ALTER TABLE infinity_channels ADD COLUMN IF NOT EXISTS connected_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE infinity_channels ADD COLUMN IF NOT EXISTS last_checked_at TIMESTAMPTZ;
CREATE UNIQUE INDEX IF NOT EXISTS infinity_channels_tgid ON infinity_channels (chat_telegram_id) WHERE chat_telegram_id IS NOT NULL;

-- Lot 3 : journal avec anciennes et nouvelles valeurs.
ALTER TABLE infinity_admin_logs ADD COLUMN IF NOT EXISTS old_value TEXT;
ALTER TABLE infinity_admin_logs ADD COLUMN IF NOT EXISTS new_value TEXT;
