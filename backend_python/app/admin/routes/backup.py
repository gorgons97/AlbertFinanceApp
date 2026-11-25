import os
import shutil
import logging
import subprocess
from datetime import datetime, timedelta
from urllib.parse import urlparse
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ...database import get_db
from ...models import ImpostazioneSistema
from ..auth import require_admin

logger = logging.getLogger("albert_admin_backup")

router = APIRouter(prefix="/api/backup", tags=["Admin - Backup"])

BACKUPS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../backups"))


class BackupConfigModel(BaseModel):
    attivo: bool
    intervallo_ore: int = Field(default=24, ge=1, le=720)
    max_conservati: int = Field(default=5, ge=1, le=100)


def _garantisci_cartella_backups():
    os.makedirs(BACKUPS_DIR, exist_ok=True)


def _formatta_bytes(b: int) -> str:
    for unit in ['B', 'KB', 'MB', 'GB', 'TB']:
        if b < 1024.0:
            return f"{b:.1f} {unit}"
        b /= 1024.0
    return f"{b:.1f} PB"


def _parse_db_url():
    db_url = os.environ.get("DATABASE_URL", "")
    if not db_url:
        return None
    parsed = urlparse(db_url)
    return {
        "user": parsed.username or "albert",
        "password": parsed.password or "",
        "host": parsed.hostname or "db",
        "port": str(parsed.port or 5432),
        "dbname": (parsed.path or "").lstrip("/") or "albert_app",
    }


def applica_rotazione_backups(max_conservati: int) -> List[str]:
    """
    Politica di ritenzione / rotazione FIFO:
    Mantiene al massimo `max_conservati` dump. Se il conteggio supera la soglia,
    elimina i backup più vecchi (i primi in ordine cronologico), lasciando spazio ai nuovi.
    """
    if max_conservati <= 0:
        return []

    _garantisci_cartella_backups()
    file_list = []
    for f in os.listdir(BACKUPS_DIR):
        full_path = os.path.join(BACKUPS_DIR, f)
        if os.path.isfile(full_path) and (f.endswith(".dump") or f.endswith(".sql") or f.endswith(".sql.gz")):
            file_list.append((full_path, os.path.getmtime(full_path), f))

    # Ordina per timestamp crescente: dal più vecchio (in cima) al più recente
    file_list.sort(key=lambda x: x[1])

    eliminati = []
    while len(file_list) > max_conservati:
        vecchio_path, _, nome = file_list.pop(0)
        try:
            os.remove(vecchio_path)
            eliminati.append(nome)
            logger.info(f"[BACKUP ROTAZIONE] Rimosso backup più vecchio: {nome}")
        except Exception as e:
            logger.warning(f"[BACKUP ROTAZIONE] Impossibile eliminare {vecchio_path}: {e}")

    return eliminati


def get_backup_config(db: Session) -> dict:
    """Legge la configurazione dei backup automatici e di rotazione dalla tabella impostazioni."""
    attivo_item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == "backup_automatico_attivo").first()
    intervallo_item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == "backup_intervallo_ore").first()
    max_item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == "backup_max_conservati").first()
    ultimo_item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == "backup_ultimo_avvio").first()

    attivo = (attivo_item.valore.lower() == "true") if attivo_item and attivo_item.valore else False
    try:
        intervallo_ore = int(intervallo_item.valore) if intervallo_item and intervallo_item.valore else 24
    except ValueError:
        intervallo_ore = 24

    try:
        max_conservati = int(max_item.valore) if max_item and max_item.valore else 5
    except ValueError:
        max_conservati = 5

    ultimo_backup = ultimo_item.valore if ultimo_item and ultimo_item.valore else None
    prossimo_stimato = None
    if attivo and ultimo_backup:
        try:
            dt_ultimo = datetime.strptime(ultimo_backup, "%Y-%m-%d %H:%M:%S")
            prossimo_stimato = (dt_ultimo + timedelta(hours=intervallo_ore)).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            pass

    return {
        "attivo": attivo,
        "intervallo_ore": intervallo_ore,
        "max_conservati": max_conservati,
        "ultimo_backup": ultimo_backup,
        "prossimo_backup_stimato": prossimo_stimato,
    }


def salva_backup_config(db: Session, data: BackupConfigModel) -> dict:
    """Salva le impostazioni di pianificazione e applica immediatamente la rotazione se necessario."""
    impostazioni = {
        "backup_automatico_attivo": "true" if data.attivo else "false",
        "backup_intervallo_ore": str(data.intervallo_ore),
        "backup_max_conservati": str(data.max_conservati),
    }

    for k, v in impostazioni.items():
        item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == k).first()
        if not item:
            item = ImpostazioneSistema(chiave=k, valore=v)
            db.add(item)
        else:
            item.valore = v
    db.commit()

    # Se il numero attuale supera il nuovo limite massimo, applica subito la rotazione
    eliminati = applica_rotazione_backups(data.max_conservati)

    config = get_backup_config(db)
    return {
        "message": "Configurazione backup pianificati e rotazione salvata con successo",
        "config": config,
        "eliminati_per_rotazione": eliminati,
    }


def esegui_backup_programmatico(db: Optional[Session] = None, max_conservati: Optional[int] = None) -> dict:
    """Esegue il dump fisico del DB PostgreSQL e applica la rotazione per non superare max_conservati."""
    _garantisci_cartella_backups()
    db_params = _parse_db_url()
    if not db_params:
        raise RuntimeError("Configurazione DATABASE_URL non disponibile")

    if max_conservati is None:
        if db is not None:
            cfg = get_backup_config(db)
            max_conservati = cfg["max_conservati"]
        else:
            max_conservati = 5

    timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    filename = f"albert_backup_{timestamp}.dump"
    filepath = os.path.join(BACKUPS_DIR, filename)

    env = os.environ.copy()
    if db_params["password"]:
        env["PGPASSWORD"] = db_params["password"]

    pg_dump_cmd = shutil.which("pg_dump") or "pg_dump"

    cmd = [
        pg_dump_cmd,
        "-h", db_params["host"],
        "-p", db_params["port"],
        "-U", db_params["user"],
        "-d", db_params["dbname"],
        "-Fc",  # Formato Custom di PostgreSQL compresso e selettivo
        "-f", filepath,
    ]

    proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
    if proc.returncode != 0:
        # Fallback a testo SQL
        cmd_sql = [
            pg_dump_cmd,
            "-h", db_params["host"],
            "-p", db_params["port"],
            "-U", db_params["user"],
            "-d", db_params["dbname"],
        ]
        with open(filepath.replace(".dump", ".sql"), "w") as out:
            proc_sql = subprocess.run(cmd_sql, env=env, stdout=out, stderr=subprocess.PIPE, text=True, timeout=120)
            if proc_sql.returncode != 0:
                raise RuntimeError(f"Errore pg_dump: {proc.stderr or proc_sql.stderr}")
            filename = filename.replace(".dump", ".sql")
            filepath = filepath.replace(".dump", ".sql")

    stat = os.stat(filepath)

    # Rotazione automatica FIFO: l'ultimo inserito elimina il più vecchio se count > max_conservati
    eliminati = applica_rotazione_backups(max_conservati)

    return {
        "nome_file": filename,
        "dimensione_bytes": stat.st_size,
        "dimensione": _formatta_bytes(stat.st_size),
        "eliminati": eliminati,
    }


def verifica_ed_esegui_backup_automatico(db: Session) -> Optional[dict]:
    """Controlla se il backup periodico è dovuto ed eventualmente lo esegue aggiornando il timestamp."""
    cfg = get_backup_config(db)
    if not cfg["attivo"]:
        return None

    intervallo_ore = cfg["intervallo_ore"]
    max_conservati = cfg["max_conservati"]
    ultimo_str = cfg["ultimo_backup"]

    ora_attuale = datetime.now()
    esegui = False

    if not ultimo_str:
        esegui = True
    else:
        try:
            dt_ultimo = datetime.strptime(ultimo_str, "%Y-%m-%d %H:%M:%S")
            if ora_attuale >= dt_ultimo + timedelta(hours=intervallo_ore):
                esegui = True
        except Exception:
            esegui = True

    if not esegui:
        return None

    logger.info(f"[BACKUP AUTO] Esecuzione backup automatico (intervallo: {intervallo_ore}h, max: {max_conservati})...")
    res = esegui_backup_programmatico(db=db, max_conservati=max_conservati)

    # Aggiorna il timestamp dell'ultimo backup eseguito
    item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == "backup_ultimo_avvio").first()
    ts_now = ora_attuale.strftime("%Y-%m-%d %H:%M:%S")
    if not item:
        item = ImpostazioneSistema(chiave="backup_ultimo_avvio", valore=ts_now)
        db.add(item)
    else:
        item.valore = ts_now
    db.commit()

    logger.info(f"[BACKUP AUTO] Backup completato: {res['nome_file']} (vecchi eliminati: {len(res['eliminati'])})")
    return res


# ── ROTTE FASTAPI ──

@router.get("/config")
def leggi_config_backup(
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Restituisce la configurazione dei backup automatici e della soglia di ritenzione."""
    return get_backup_config(db)


@router.post("/config")
def imposta_config_backup(
    data: BackupConfigModel,
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Aggiorna le impostazioni di pianificazione backup e il limite massimo di conservazione."""
    return salva_backup_config(db, data)


@router.get("/lista")
def lista_backups(
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Restituisce l'elenco dei file di backup presenti nella cartella backups/ e i metadati di configurazione."""
    _garantisci_cartella_backups()
    file_list = []

    for f in os.listdir(BACKUPS_DIR):
        full_path = os.path.join(BACKUPS_DIR, f)
        if os.path.isfile(full_path) and (f.endswith(".dump") or f.endswith(".sql") or f.endswith(".sql.gz")):
            stat = os.stat(full_path)
            file_list.append({
                "nome_file": f,
                "dimensione_bytes": stat.st_size,
                "dimensione_formattata": _formatta_bytes(stat.st_size),
                "data_creazione": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                "timestamp_mtime": stat.st_mtime,
            })

    # Ordina dal più recente al più vecchio per la visualizzazione
    file_list.sort(key=lambda x: x["timestamp_mtime"], reverse=True)
    return file_list


@router.post("/crea")
def crea_backup_db(
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Esegue un dump completo del database PostgreSQL e applica la rotazione FIFO."""
    try:
        res = esegui_backup_programmatico(db=db)
        eliminati = res.get("eliminati", [])
        if eliminati:
            msg = f"Backup creato con successo: {res['nome_file']}. Rimossi {len(eliminati)} backup più vecchi per rotazione."
        else:
            msg = f"Backup creato con successo: {res['nome_file']}"

        return {
            "message": msg,
            "nome_file": res["nome_file"],
            "dimensione": res["dimensione"],
            "eliminati": eliminati,
        }
    except Exception as e:
        raise HTTPException(500, f"Impossibile generare il backup: {e}")


@router.delete("/{nome_file}")
def elimina_backup(
    nome_file: str,
    admin: str = Depends(require_admin),
):
    """Permette all'amministratore di eliminare manualmente un file di backup."""
    if ".." in nome_file or "/" in nome_file or "\\" in nome_file:
        raise HTTPException(400, "Nome file non valido")

    _garantisci_cartella_backups()
    filepath = os.path.join(BACKUPS_DIR, nome_file)
    if not os.path.isfile(filepath):
        raise HTTPException(404, "File di backup non trovato")

    try:
        os.remove(filepath)
        return {"message": f"Backup {nome_file} eliminato con successo", "nome_file": nome_file}
    except Exception as e:
        raise HTTPException(500, f"Impossibile eliminare il file: {e}")


@router.get("/scarica/{nome_file}")
def scarica_backup(
    nome_file: str,
    admin: str = Depends(require_admin),
):
    """Permette all'amministratore di scaricare un file di backup."""
    if ".." in nome_file or "/" in nome_file or "\\" in nome_file:
        raise HTTPException(400, "Nome file non valido")

    _garantisci_cartella_backups()
    filepath = os.path.join(BACKUPS_DIR, nome_file)
    if not os.path.isfile(filepath):
        raise HTTPException(404, "File di backup non trovato")

    return FileResponse(filepath, filename=nome_file, media_type="application/octet-stream")


@router.post("/ripristina")
async def ripristina_backup(
    file: UploadFile = File(...),
    admin: str = Depends(require_admin),
):
    """Carica un dump o script SQL e lo ripristina sul database."""
    _garantisci_cartella_backups()
    db_params = _parse_db_url()
    if not db_params:
        raise HTTPException(500, "Configurazione DATABASE_URL non disponibile")

    filename = os.path.basename(file.filename)
    if not (filename.endswith(".dump") or filename.endswith(".sql")):
        raise HTTPException(400, "Formato file non supportato. Usa file .dump o .sql")

    dest_path = os.path.join(BACKUPS_DIR, f"uploaded_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}")
    with open(dest_path, "wb") as f_out:
        shutil.copyfileobj(file.file, f_out)

    env = os.environ.copy()
    if db_params["password"]:
        env["PGPASSWORD"] = db_params["password"]

    try:
        if filename.endswith(".dump"):
            pg_restore_cmd = shutil.which("pg_restore") or "pg_restore"
            cmd = [
                pg_restore_cmd,
                "-h", db_params["host"],
                "-p", db_params["port"],
                "-U", db_params["user"],
                "-d", db_params["dbname"],
                "--clean",
                "--if-exists",
                "--no-owner",
                dest_path,
            ]
            proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
            if proc.returncode not in (0, 1):
                raise RuntimeError(proc.stderr)
        else:
            psql_cmd = shutil.which("psql") or "psql"
            cmd = [
                psql_cmd,
                "-h", db_params["host"],
                "-p", db_params["port"],
                "-U", db_params["user"],
                "-d", db_params["dbname"],
                "-f", dest_path,
            ]
            proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
            if proc.returncode != 0:
                raise RuntimeError(proc.stderr)

        return {
            "message": f"Ripristino completato con successo da {filename}",
            "file": filename,
        }
    except Exception as e:
        raise HTTPException(500, f"Errore durante il ripristino del database: {e}")
