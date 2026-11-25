"""
Migrazione automatica e idempotente per la rimozione di `utenti_categorie`,
l'assegnazione diretta di `id_utente` e `id_categoria_padre` su `categorie`,
l'update di massa di tutte le categorie/transazioni per gli utenti esistenti
e il popolamento delle categorie di base.
"""
from sqlalchemy import text
from .database import engine, SessionLocal
from .models import Utente
from .routes.categorie import crea_categorie_base_per_utente


MIGRATION_SQL = """
DO $$
DECLARE
    r RECORD;
    new_cat_id INT;
BEGIN
    -- 1. Aggiungi colonne id_utente e id_categoria_padre a categorie se non esistono
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'categorie' AND column_name = 'id_utente'
    ) THEN
        ALTER TABLE categorie ADD COLUMN id_utente INT REFERENCES utenti(id_utente) ON DELETE CASCADE;
        CREATE INDEX IF NOT EXISTS ix_categorie_id_utente ON categorie(id_utente);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'categorie' AND column_name = 'id_categoria_padre'
    ) THEN
        ALTER TABLE categorie ADD COLUMN id_categoria_padre INT REFERENCES categorie(id_categoria) ON DELETE CASCADE;
        CREATE INDEX IF NOT EXISTS ix_categorie_id_categoria_padre ON categorie(id_categoria_padre);
    END IF;

    -- 2. Rimuovi il vecchio vincolo globale UNIQUE(nome, tipo) se presente
    IF EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'categorie_nome_tipo_key'
    ) THEN
        ALTER TABLE categorie DROP CONSTRAINT categorie_nome_tipo_key;
    END IF;

    -- 3. Se esiste ancora la tabella utenti_categorie, esegui l'update di massa per tutti gli utenti
    IF EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'utenti_categorie'
    ) THEN
        -- Unione di tutte le coppie (id_utente, id_categoria) da utenti_categorie e da transazioni
        FOR r IN (
            SELECT DISTINCT u_cat.id_utente, u_cat.id_categoria, c.nome, c.tipo
            FROM (
                SELECT id_utente, id_categoria FROM utenti_categorie
                UNION
                SELECT id_utente, id_categoria FROM transazioni
            ) u_cat
            JOIN categorie c ON c.id_categoria = u_cat.id_categoria
            WHERE c.id_utente IS NULL
              AND NOT (c.tipo = 3 AND c.nome IN ('Trasferimento in uscita', 'Trasferimento in entrata'))
            ORDER BY u_cat.id_utente, u_cat.id_categoria
        ) LOOP
            -- Verifica se l'utente ha già una propria riga per (nome, tipo)
            SELECT id_categoria INTO new_cat_id
            FROM categorie
            WHERE id_utente = r.id_utente
              AND LOWER(nome) = LOWER(r.nome)
              AND tipo = r.tipo
            LIMIT 1;

            IF new_cat_id IS NULL THEN
                INSERT INTO categorie (id_utente, nome, tipo, id_categoria_padre)
                VALUES (r.id_utente, r.nome, r.tipo, NULL)
                RETURNING id_categoria INTO new_cat_id;
            END IF;

            -- Aggiorna tutte le transazioni di questo utente che puntavano alla vecchia categoria condivisa
            UPDATE transazioni
            SET id_categoria = new_cat_id
            WHERE id_utente = r.id_utente
              AND id_categoria = r.id_categoria;
        END LOOP;

        -- Elimina la tabella utenti_categorie ormai superflua
        DROP TABLE utenti_categorie CASCADE;

        -- Elimina le vecchie categorie condivise rimaste con id_utente IS NULL (eccetto quelle di trasferimento)
        DELETE FROM categorie c
        WHERE c.id_utente IS NULL
          AND NOT (c.tipo = 3 AND c.nome IN ('Trasferimento in uscita', 'Trasferimento in entrata'))
          AND NOT EXISTS (SELECT 1 FROM transazioni t WHERE t.id_categoria = c.id_categoria);
    END IF;

    -- 4. Aggiungi il nuovo vincolo UNIQUE(id_utente, nome, tipo) se non esiste
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'categorie_utente_nome_tipo_key'
    ) THEN
        ALTER TABLE categorie
        ADD CONSTRAINT categorie_utente_nome_tipo_key UNIQUE (id_utente, nome, tipo);
    END IF;

    -- 5. Tabella transazioni_periodiche (Issue #68) se non esiste
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'transazioni_periodiche'
    ) THEN
        CREATE TABLE transazioni_periodiche (
            id_transazione_periodica SERIAL PRIMARY KEY,
            id_utente INT NOT NULL REFERENCES utenti(id_utente) ON DELETE CASCADE,
            id_portafoglio INT NOT NULL REFERENCES portafogli(id_portafoglio) ON DELETE CASCADE,
            id_categoria INT NOT NULL REFERENCES categorie(id_categoria) ON DELETE RESTRICT,
            id_portafoglio_destinazione INT REFERENCES portafogli(id_portafoglio) ON DELETE CASCADE,
            tipo SMALLINT NOT NULL DEFAULT 1,
            direzione SMALLINT NOT NULL DEFAULT 1,
            importo NUMERIC(10, 2) NOT NULL,
            descrizione TEXT,
            tipo_periodica SMALLINT NOT NULL DEFAULT 1,
            val_1 SMALLINT,
            val_2 SMALLINT,
            attivo BOOLEAN NOT NULL DEFAULT TRUE,
            data_ultima_esecuzione DATE,
            data_creazione TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_transazioni_periodiche_id_utente ON transazioni_periodiche(id_utente);
        CREATE INDEX IF NOT EXISTS ix_transazioni_periodiche_id_portafoglio ON transazioni_periodiche(id_portafoglio);
    END IF;

    -- 6. Colonna is_vip su utenti (Issue #20 e #79)
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'utenti' AND column_name = 'is_vip'
    ) THEN
        ALTER TABLE utenti ADD COLUMN is_vip BOOLEAN NOT NULL DEFAULT FALSE;
    END IF;

    -- 7. Tabella impostazioni_sistema (Issue #20)
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'impostazioni_sistema'
    ) THEN
        CREATE TABLE impostazioni_sistema (
            chiave VARCHAR(100) PRIMARY KEY,
            valore TEXT NOT NULL,
            descrizione TEXT,
            data_aggiornamento TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
    END IF;

    -- 8. Tabella buoni_sconto (Issue #20)
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'buoni_sconto'
    ) THEN
        CREATE TABLE buoni_sconto (
            id_buono SERIAL PRIMARY KEY,
            codice VARCHAR(50) UNIQUE NOT NULL,
            tipo VARCHAR(20) NOT NULL DEFAULT 'percentuale',
            valore NUMERIC(10, 2) NOT NULL,
            attivo BOOLEAN NOT NULL DEFAULT TRUE,
            data_creazione TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ix_buoni_sconto_codice ON buoni_sconto(codice);
    END IF;
END $$;
"""


def esegui_migrazione():
    print("[MIGRATION] Verifica e aggiornamento schema categorie e utenti (Issue #30, #55, #79)...")
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE utenti ADD COLUMN IF NOT EXISTS is_vip BOOLEAN DEFAULT FALSE;"))
        conn.execute(text(MIGRATION_SQL))

    # Popola le categorie di base per eventuali utenti che non hanno ancora alcuna categoria
    db = SessionLocal()
    try:
        utenti = db.query(Utente).all()
        for u in utenti:
            crea_categorie_base_per_utente(db, u.id_utente)
        db.commit()
    finally:
        db.close()
    print("[MIGRATION] Migrazione categorie completata con successo.")


if __name__ == "__main__":
    esegui_migrazione()
