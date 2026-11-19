import os
import shutil
import subprocess
from datetime import datetime
from urllib.parse import urlparse
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ...database import get_db, engine
from ..auth import require_admin

router = APIRouter(prefix="/api/backup", tags=["Admin - Backup"])

BACKUPS_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../backups"))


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


@router.get("/lista")
def lista_backups(
    admin: str = Depends(require_admin),
):
    """Restituisce l'elenco dei file di backup presenti nella cartella backups/."""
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
            })

    # Ordina dal più recente
    file_list.sort(key=lambda x: x["data_creazione"], reverse=True)
    return file_list


@router.post("/crea")
def crea_backup_db(
    admin: str = Depends(require_admin),
):
    """Esegue un dump completo del database PostgreSQL e lo archivia nella cartella backups/."""
    _garantisci_cartella_backups()
    db_params = _parse_db_url()
    if not db_params:
        raise HTTPException(500, "Configurazione DATABASE_URL non disponibile")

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

    try:
        proc = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
        if proc.returncode != 0:
            # Se pg_dump non è installato localmente, fallback a dump testo sql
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
        return {
            "message": f"Backup creato con successo: {filename}",
            "nome_file": filename,
            "dimensione": _formatta_bytes(stat.st_size),
        }
    except Exception as e:
        raise HTTPException(500, f"Impossibile generare il backup: {e}")


@router.get("/scarica/{nome_file}")
def scarica_backup(
    nome_file: str,
    admin: str = Depends(require_admin),
):
    """Permette all'amministratore di scaricare un file di backup."""
    # Protezione path traversal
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
            if proc.returncode not in (0, 1):  # 1 può essere emesso per warning non fatali di clean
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
