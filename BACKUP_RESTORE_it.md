# Backup e ripristino del database — Albert

Il database è PostgreSQL 15 nel container `albert_db` (utente `albert`, database `albert_app`, dati nel volume Docker `db_data`). Contiene anche lo schema `auth` di GoTrue (utenti e login), quindi un dump completo salva tutto.

I comandi vanno lanciati dalla cartella del progetto. In **produzione** aggiungi sempre `--env-file .env-vps -f docker-compose.prod.yml` ai comandi `docker compose`. I comandi `docker exec` usano il nome del container e restano uguali.

> I valori `albert` / `albert_app` sono quelli di default. Se hai cambiato `POSTGRES_USER` o `POSTGRES_DB` nel `.env`, usa i tuoi.

---

## 1. Backup

### 1.1 Dump SQL compresso (consigliato)

```bash
mkdir -p backups
docker exec albert_db pg_dump -U albert -d albert_app --no-owner --no-privileges \
  | gzip > backups/albert_$(date +%F_%H%M).sql.gz
```

### 1.2 Dump in formato custom (veloce, ripristino selettivo)

```bash
docker exec albert_db pg_dump -U albert -d albert_app -Fc \
  > backups/albert_$(date +%F_%H%M).dump
```

### 1.3 Solo i dati dell'app (senza utenti GoTrue)

```bash
docker exec albert_db pg_dump -U albert -d albert_app --schema=public \
  | gzip > backups/albert_public_$(date +%F).sql.gz
```

### 1.4 Backup del volume (copia fisica)

Fermare prima il DB garantisce coerenza.

```bash
docker compose stop db
docker run --rm -v albert_db_data:/data -v "$PWD/backups":/backup alpine \
  tar czf /backup/db_data_$(date +%F).tar.gz -C /data .
docker compose start db
```

> Il nome del volume dipende dalla cartella del progetto (di solito `<cartella>_db_data`). Verificalo con `docker volume ls`.

### 1.5 Backup dall'app

In **Impostazioni → Backup e Ripristino** puoi esportare le tue transazioni in CSV e reimportarle. È un backup *logico* dei soli dati dell'utente (non include password e account).

### 1.6 Backup Automatici Pianificati e Rotazione FIFO (Portale Admin)

Dal **Portale di Amministrazione** (porta `8002`, tab **Backup & Ripristino**) o tramite le API `/api/backup/config`:

1. **Esecuzione scadenzata nel tempo**:
   - È possibile abilitare il backup automatico programmato impostando la frequenza desiderata (es. ogni 1h, 6h, 12h, 24h, 48h o 168h / settimanale).
   - Lo scheduler asincrono in background verifica a intervalli regolari la scadenza ed esegue automaticamente il dump completo (`pg_dump`).

2. **Rotazione continua e ritenzione (FIFO)**:
   - L'amministratore imposta il numero massimo di file di backup da conservare (es. 5, 10, ecc.).
   - Quando viene creato un nuovo backup (sia manuale che automatico), se il totale dei file supera la soglia impostata, **l'ultimo backup generato elimina il file più datato nella lista** (politica First-In-First-Out).
   - I file di dump vengono salvati nel volume persistente `./backups/` dell'host.

### 1.7 Sincronizzazione Remota Automatica su Nextcloud (WebDAV)

Albert integra un client WebDAV nativo nel backend Python per sincronizzare automaticamente i backup su un'istanza Nextcloud (o storage WebDAV compatibile), garantendo una seconda copia geografica di sicurezza fuori dall'host:

1. **Come funziona**:
   - All'esecuzione di ogni backup (sia manuale da interfaccia che automatico pianificato dallo scheduler), il dump generato viene inviato via WebDAV (`HTTP PUT`) nella cartella remota specificata (default: `Backups/Albert`).
   - Le sottocartelle remote su Nextcloud vengono create automaticamente (`HTTP MKCOL`) se non già esistenti.
   - **Rotazione FIFO sincronizzata**: quando un backup obsoleto viene eliminato localmente per rispettare il limite massimo configurato, il backend invia un comando `HTTP DELETE` su Nextcloud per rimuovere lo stesso file ed evitare saturazione di spazio sul cloud.
   - Anche l'eliminazione manuale di un dump dalla tabella dell'Admin panel rimuove automaticamente la copia remota da Nextcloud.

2. **Configurazione tramite Portale Admin**:
   - Accedi a `http://localhost:8002` (o porta configurata per l'Admin panel).
   - Nella scheda **Backup & Ripristino**, compila la sezione **☁️ Sincronizzazione Remota Nextcloud (WebDAV)**:
     - **URL Server Nextcloud**: URL base (es. `http://192.168.1.103:8080`). Se inserisci per errore percorsi come `/remote.php/dav/files/...`, il backend li normalizza automaticamente.
     - **Utente**: Il nome utente Nextcloud.
     - **Password**: Password dell'account o (consigliato) una **App Password / Token applicativo** generato dalle impostazioni di sicurezza di Nextcloud.
     - **Cartella Remota**: Percorso della cartella remota (es. `Backups/Albert`).
   - Clicca su **🔍 Testa WebDAV** per verificare immediatamente la connessione, l'autenticazione e la versione di Nextcloud.
   - Clicca su **💾 Salva** per memorizzare le credenziali nel database in modo sicuro (le password non vengono mai mostrate in chiaro nell'interfaccia).

3. **Configurazione tramite file `.env` / `.env-vps`**:
   È possibile preconfigurare i parametri direttamente nelle variabili d'ambiente (il database ha precedenza se modificato successivamente dall'interfaccia):
   ```env
   NEXTCLOUD_BACKUP_ENABLED=true
   NEXTCLOUD_URL=http://192.168.1.103:8080
   NEXTCLOUD_USER=Albert
   NEXTCLOUD_PASSWORD=tua_app_password
   NEXTCLOUD_FOLDER=Backups/Albert
   ```

---

## 2. Ripristino

> ⚠️ Il ripristino **sovrascrive** i dati attuali. Fai prima un backup dello stato corrente (1.1).

### 2.1 Da dump SQL (`.sql.gz`)

```bash
# Ferma i servizi che usano il DB
docker compose stop backend gotrue

# Ricrea il database vuoto
docker exec albert_db psql -U albert -d postgres -c "DROP DATABASE IF EXISTS albert_app WITH (FORCE);"
docker exec albert_db psql -U albert -d postgres -c "CREATE DATABASE albert_app OWNER albert;"

# Carica il dump
gunzip -c backups/albert_2026-01-01_1200.sql.gz | docker exec -i albert_db psql -U albert -d albert_app

# Riavvia
docker compose start backend gotrue
```

### 2.2 Da dump custom (`.dump`)

```bash
docker compose stop backend gotrue
docker exec -i albert_db pg_restore -U albert -d albert_app --clean --if-exists --no-owner \
  < backups/albert_2026-01-01_1200.dump
docker compose start backend gotrue
```

Per ripristinare una sola tabella: aggiungi `-t transazioni` a `pg_restore`.

### 2.3 Da backup del volume

```bash
docker compose down
docker volume rm albert_db_data
docker volume create albert_db_data
docker run --rm -v albert_db_data:/data -v "$PWD/backups":/backup alpine \
  tar xzf /backup/db_data_2026-01-01.tar.gz -C /data
docker compose up -d
```

### 2.4 Verifica dopo il ripristino

```bash
docker exec albert_db psql -U albert -d albert_app -c "\dt"
docker exec albert_db psql -U albert -d albert_app -c "SELECT count(*) FROM transazioni;"
```

---

## 3. Script utili

### `backup.sh` — backup con rotazione (tiene gli ultimi 14)

```bash
#!/usr/bin/env bash
set -euo pipefail
DIR="${BACKUP_DIR:-./backups}"; KEEP="${KEEP:-14}"
mkdir -p "$DIR"
FILE="$DIR/albert_$(date +%F_%H%M).sql.gz"
docker exec albert_db pg_dump -U "${POSTGRES_USER:-albert}" -d "${POSTGRES_DB:-albert_app}" \
  --no-owner --no-privileges | gzip > "$FILE"
ls -1t "$DIR"/albert_*.sql.gz | tail -n +$((KEEP+1)) | xargs -r rm --
echo "Backup creato: $FILE"
```

### `restore.sh` — ripristino da file

```bash
#!/usr/bin/env bash
set -euo pipefail
FILE="${1:?Uso: ./restore.sh backups/file.sql.gz}"
U="${POSTGRES_USER:-albert}"; DB="${POSTGRES_DB:-albert_app}"
read -rp "Sovrascrivere il database '$DB' con $FILE? [scrivi SI] " ok
[ "$ok" = "SI" ] || { echo "Annullato"; exit 1; }
docker compose stop backend gotrue || true
docker exec albert_db psql -U "$U" -d postgres -c "DROP DATABASE IF EXISTS $DB WITH (FORCE);"
docker exec albert_db psql -U "$U" -d postgres -c "CREATE DATABASE $DB OWNER $U;"
gunzip -c "$FILE" | docker exec -i albert_db psql -U "$U" -d "$DB"
docker compose start backend gotrue || true
echo "Ripristino completato"
```

Rendili eseguibili con `chmod +x backup.sh restore.sh`.

### Backup automatico giornaliero (cron)

```bash
crontab -e
# ogni notte alle 03:00
0 3 * * * cd /percorso/Albert && ./backup.sh >> backups/backup.log 2>&1
```

---

## 4. Buone pratiche

- Copia i backup **fuori dal server** (altro disco, `rsync`, `rclone` verso un cloud): un backup solo sulla stessa macchina non protegge da guasti.
- **Testa il ripristino** ogni tanto su una macchina di prova.
- I dump contengono hash delle password e dati personali: proteggili (permessi `chmod 600`, eventualmente cifrali con `gpg -c`).
- Salva a parte anche il file `.env` / `.env-vps`: **`SECRET_KEY` non è nel dump**. Se cambia, i token JWT già emessi non sono più validi.
- `backups/` non va committato su git: aggiungilo al `.gitignore`.
