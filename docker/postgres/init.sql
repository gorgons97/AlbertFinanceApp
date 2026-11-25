-- Connettiti al database per creare le tabelle
\c albert_app;

-- Tabella Utente
CREATE TABLE utenti (
    id_utente SERIAL PRIMARY KEY,
    supabase_uid VARCHAR(64) UNIQUE,
    nome VARCHAR(100) NOT NULL,
    cognome VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255),
    is_vip BOOLEAN NOT NULL DEFAULT FALSE,
    data_creazione TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_utenti_supabase_uid ON utenti(supabase_uid);

-- Tabella Portafoglio (tipo: 1=generale 2=contanti 3=conti 4=carta di credito 5=risparmi)
CREATE TABLE portafogli (
    id_portafoglio SERIAL PRIMARY KEY,
    nome VARCHAR(100) NOT NULL,
    valore NUMERIC(10, 2) NOT NULL,
    tipo SMALLINT NOT NULL DEFAULT 3
);

-- Tabella di collegamento Utente <-> Portafoglio
CREATE TABLE utenti_portafogli (
    id_utente INT NOT NULL,
    id_portafoglio INT NOT NULL,
    ruolo SMALLINT NOT NULL DEFAULT 1,
    data_aggiunta TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id_utente, id_portafoglio),
    FOREIGN KEY (id_utente) REFERENCES utenti(id_utente) ON DELETE CASCADE,
    FOREIGN KEY (id_portafoglio) REFERENCES portafogli(id_portafoglio) ON DELETE CASCADE
);

-- Tabella Categoria (tipo: 1=spesa 2=guadagno 3=trasferimento)
-- Ogni categoria appartiene direttamente a un utente (id_utente) e può avere una categoria madre (id_categoria_padre)
CREATE TABLE categorie (
    id_categoria SERIAL PRIMARY KEY,
    id_utente INT REFERENCES utenti(id_utente) ON DELETE CASCADE,
    nome VARCHAR(100) NOT NULL,
    tipo SMALLINT NOT NULL DEFAULT 1,
    id_categoria_padre INT REFERENCES categorie(id_categoria) ON DELETE CASCADE,
    CONSTRAINT categorie_utente_nome_tipo_key UNIQUE (id_utente, nome, tipo)
);
CREATE INDEX ix_categorie_id_utente ON categorie(id_utente);
CREATE INDEX ix_categorie_id_categoria_padre ON categorie(id_categoria_padre);

-- Tabella Transazione (tipo: 1=spesa 2=guadagno 3=trasferimento)
CREATE TABLE transazioni (
    id_transazione SERIAL PRIMARY KEY,
    id_utente INT NOT NULL,
    id_portafoglio INT NOT NULL,
    id_categoria INT NOT NULL,
    tipo SMALLINT NOT NULL DEFAULT 1,
    direzione SMALLINT NOT NULL DEFAULT 1,
    importo NUMERIC(10, 2) NOT NULL,
    descrizione TEXT,
    data_transazione DATE NOT NULL DEFAULT CURRENT_DATE,
    ora_transazione TIME NOT NULL DEFAULT CURRENT_TIME,
    nascosto BOOLEAN DEFAULT FALSE,
    link_allegato TEXT,
    id_transazione_collegata INT,
    FOREIGN KEY (id_utente) REFERENCES utenti(id_utente) ON DELETE CASCADE,
    FOREIGN KEY (id_portafoglio) REFERENCES portafogli(id_portafoglio) ON DELETE CASCADE,
    FOREIGN KEY (id_categoria) REFERENCES categorie(id_categoria) ON DELETE RESTRICT,
    FOREIGN KEY (id_transazione_collegata) REFERENCES transazioni(id_transazione) ON DELETE SET NULL
);

-- Tabella Notifica (tipo: 1=invito_portafoglio 2=info 3=messaggio)
CREATE TABLE notifiche (
    id_notifica SERIAL PRIMARY KEY,
    id_utente INT NOT NULL,
    id_mittente INT,
    tipo SMALLINT NOT NULL DEFAULT 2,
    titolo VARCHAR(150) NOT NULL,
    messaggio TEXT,
    riferimento_id INT,
    letto BOOLEAN NOT NULL DEFAULT FALSE,
    data_creazione TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_utente) REFERENCES utenti(id_utente) ON DELETE CASCADE,
    FOREIGN KEY (id_mittente) REFERENCES utenti(id_utente) ON DELETE SET NULL
);
CREATE INDEX ix_notifiche_id_utente ON notifiche(id_utente);

-- Tabella Inviti Portafoglio (stato: 1=in_attesa 2=accettato 3=rifiutato 4=annullato)
CREATE TABLE inviti_portafogli (
    id_invito SERIAL PRIMARY KEY,
    id_portafoglio INT NOT NULL,
    id_invitante INT NOT NULL,
    email_invitato VARCHAR(100) NOT NULL,
    id_invitato INT,
    stato SMALLINT NOT NULL DEFAULT 1,
    data_creazione TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    data_risposta TIMESTAMP WITH TIME ZONE,
    FOREIGN KEY (id_portafoglio) REFERENCES portafogli(id_portafoglio) ON DELETE CASCADE,
    FOREIGN KEY (id_invitante) REFERENCES utenti(id_utente) ON DELETE CASCADE,
    FOREIGN KEY (id_invitato) REFERENCES utenti(id_utente) ON DELETE SET NULL
);

-- Tabella Transazioni Periodiche (tipo_periodica: 1=ogni giorno 2=ogni tot giorni 3=settimanalmente 4=mensile 5=annuale)
CREATE TABLE transazioni_periodiche (
    id_transazione_periodica SERIAL PRIMARY KEY,
    id_utente INT NOT NULL,
    id_portafoglio INT NOT NULL,
    id_categoria INT NOT NULL,
    id_portafoglio_destinazione INT,
    tipo SMALLINT NOT NULL DEFAULT 1,
    direzione SMALLINT NOT NULL DEFAULT 1,
    importo NUMERIC(10, 2) NOT NULL,
    descrizione TEXT,
    tipo_periodica SMALLINT NOT NULL DEFAULT 1,
    val_1 SMALLINT,
    val_2 SMALLINT,
    attivo BOOLEAN NOT NULL DEFAULT TRUE,
    data_ultima_esecuzione DATE,
    data_creazione TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_utente) REFERENCES utenti(id_utente) ON DELETE CASCADE,
    FOREIGN KEY (id_portafoglio) REFERENCES portafogli(id_portafoglio) ON DELETE CASCADE,
    FOREIGN KEY (id_categoria) REFERENCES categorie(id_categoria) ON DELETE RESTRICT,
    FOREIGN KEY (id_portafoglio_destinazione) REFERENCES portafogli(id_portafoglio) ON DELETE CASCADE
);
CREATE INDEX ix_transazioni_periodiche_id_utente ON transazioni_periodiche(id_utente);
CREATE INDEX ix_transazioni_periodiche_id_portafoglio ON transazioni_periodiche(id_portafoglio);

-- Tabella Impostazioni Sistema (Issue #20)
CREATE TABLE impostazioni_sistema (
    chiave VARCHAR(100) PRIMARY KEY,
    valore TEXT NOT NULL,
    descrizione TEXT,
    data_aggiornamento TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Tabella Buoni Sconto (Issue #20)
CREATE TABLE buoni_sconto (
    id_buono SERIAL PRIMARY KEY,
    codice VARCHAR(50) UNIQUE NOT NULL,
    tipo VARCHAR(20) NOT NULL DEFAULT 'percentuale',
    valore NUMERIC(10, 2) NOT NULL,
    attivo BOOLEAN NOT NULL DEFAULT TRUE,
    data_creazione TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX ix_buoni_sconto_codice ON buoni_sconto(codice);
