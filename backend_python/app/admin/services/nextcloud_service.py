import os
import base64
import json
import logging
import urllib.request
import urllib.error
from datetime import datetime
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from ...models import ImpostazioneSistema

logger = logging.getLogger("albert_admin_nextcloud")


class NextcloudConfigModel(BaseModel):
    abilitato: bool
    url: str = Field(default="")
    utente: str = Field(default="")
    password: Optional[str] = Field(default=None)
    cartella: str = Field(default="Backups/Albert")


def _normalizza_base_url(url: str) -> str:
    """Restituisce l'URL base di Nextcloud pulito da eventuali percorsi WebDAV incollati."""
    url = (url or "").strip().rstrip("/")
    if url and not (url.startswith("http://") or url.startswith("https://")):
        url = f"http://{url}"
    for marker in ["/remote.php/dav/files", "/remote.php/dav", "/remote.php/webdav"]:
        idx = url.find(marker)
        if idx != -1:
            url = url[:idx]
    return url.rstrip("/")


def _crea_auth_header(utente: str, password: str) -> Dict[str, str]:
    token = base64.b64encode(f"{utente}:{password}".encode("utf-8")).decode("utf-8")
    return {"Authorization": f"Basic {token}"}


def get_nextcloud_config(db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Recupera la configurazione di Nextcloud leggendo dalla tabella `impostazioni_sistema`
    con fallback sulle variabili d'ambiente (`NEXTCLOUD_BACKUP_ENABLED`, `NEXTCLOUD_URL`, ecc.).
    """
    config = {
        "abilitato": os.environ.get("NEXTCLOUD_BACKUP_ENABLED", "false").lower() in ("true", "1", "yes"),
        "url": os.environ.get("NEXTCLOUD_URL", ""),
        "utente": os.environ.get("NEXTCLOUD_USER", ""),
        "password": os.environ.get("NEXTCLOUD_PASSWORD", ""),
        "cartella": os.environ.get("NEXTCLOUD_FOLDER", "Backups/Albert"),
        "ultimo_sync": None,
        "ultimo_stato": None,
    }

    if db is not None:
        mappa_chiavi = {
            "nextcloud_abilitato": "abilitato",
            "nextcloud_url": "url",
            "nextcloud_utente": "utente",
            "nextcloud_password": "password",
            "nextcloud_cartella": "cartella",
            "nextcloud_ultimo_sync": "ultimo_sync",
            "nextcloud_ultimo_stato": "ultimo_stato",
        }
        items = db.query(ImpostazioneSistema).filter(
            ImpostazioneSistema.chiave.in_(mappa_chiavi.keys())
        ).all()

        for item in items:
            campo = mappa_chiavi.get(item.chiave)
            if campo == "abilitato":
                config["abilitato"] = item.valore.lower() in ("true", "1", "yes")
            elif campo and item.valore is not None:
                config[campo] = item.valore

    # Maschera la password per l'output sicuro verso l'UI
    ha_password = bool(config.get("password"))
    config_pubblica = dict(config)
    config_pubblica["password_impostata"] = ha_password
    config_pubblica["password"] = "••••••••" if ha_password else ""

    return {
        "privata": config,
        "pubblica": config_pubblica,
    }


def salva_nextcloud_config(db: Session, data: NextcloudConfigModel) -> Dict[str, Any]:
    """Salva le impostazioni di Nextcloud nel database."""
    valori = {
        "nextcloud_abilitato": "true" if data.abilitato else "false",
        "nextcloud_url": _normalizza_base_url(data.url),
        "nextcloud_utente": data.utente.strip(),
        "nextcloud_cartella": (data.cartella.strip() or "Backups/Albert").strip("/"),
    }

    # Aggiorna la password solo se fornita (non vuota e non mascherata)
    if data.password and data.password != "••••••••":
        valori["nextcloud_password"] = data.password

    for k, v in valori.items():
        item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == k).first()
        if not item:
            item = ImpostazioneSistema(chiave=k, valore=v)
            db.add(item)
        else:
            item.valore = v
    db.commit()

    return get_nextcloud_config(db)["pubblica"]


def testa_connessione_nextcloud(
    url: Optional[str] = None,
    utente: Optional[str] = None,
    password: Optional[str] = None,
    db: Optional[Session] = None,
) -> Dict[str, Any]:
    """Verifica l'autenticazione e la raggiungibilità del server Nextcloud via WebDAV."""
    if db is not None:
        cfg = get_nextcloud_config(db)["privata"]
        if not url:
            url = cfg.get("url", "")
        if not utente:
            utente = cfg.get("utente", "")
        if not password or password == "••••••••":
            password = cfg.get("password", "")

    base_url = _normalizza_base_url(url or "")
    if not base_url or not utente or not password:
        return {"success": False, "message": "URL, utente o password mancanti"}

    webdav_url = f"{base_url}/remote.php/dav/files/{utente}/"

    headers = _crea_auth_header(utente, password)
    headers["Depth"] = "0"
    headers["User-Agent"] = "Albert-Finance-Backup/1.0"

    try:
        req = urllib.request.Request(webdav_url, headers=headers, method="PROPFIND")
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.status
            if status in (200, 207):
                # Prova anche a leggere la versione da status.php per un feedback più ricco
                versione_info = ""
                try:
                    req_status = urllib.request.Request(f"{base_url}/status.php", timeout=5)
                    with urllib.request.urlopen(req_status) as resp_st:
                        data_st = json.loads(resp_st.read().decode("utf-8"))
                        versione_info = f" (Nextcloud v{data_st.get('versionstring', data_st.get('version', ''))})"
                except Exception:
                    pass

                return {
                    "success": True,
                    "message": f"Connessione WebDAV riuscita con successo{versione_info}!",
                    "endpoint": webdav_url,
                }
            return {
                "success": False,
                "message": f"Risposta inattesa da Nextcloud: HTTP {status}",
            }
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return {"success": False, "message": "Autenticazione fallita: nome utente o password non validi (usa una App Password)"}
        elif e.code == 404:
            return {"success": False, "message": f"Utente '{utente}' o endpoint non trovato ({webdav_url})"}
        elif e.code == 405:
            return {"success": False, "message": f"Metodo non consentito: controlla che l'URL punti all'istanza corretta"}
        return {"success": False, "message": f"Errore HTTP {e.code}: {e.reason}"}
    except Exception as e:
        return {"success": False, "message": f"Impossibile raggiungere Nextcloud: {e}"}


def garantisci_cartella_remota(base_url: str, utente: str, password: str, cartella: str) -> bool:
    """Crea ricorsivamente le cartelle remote su Nextcloud via HTTP MKCOL se non esistono."""
    parti = [p for p in cartella.strip("/").split("/") if p]
    headers = _crea_auth_header(utente, password)
    headers["User-Agent"] = "Albert-Finance-Backup/1.0"

    percorso_corrente = ""
    for p in parti:
        percorso_corrente = f"{percorso_corrente}/{p}" if percorso_corrente else p
        url_col = f"{base_url}/remote.php/dav/files/{utente}/{percorso_corrente}/"
        try:
            req = urllib.request.Request(url_col, headers=headers, method="MKCOL")
            with urllib.request.urlopen(req, timeout=10) as resp:
                pass
        except urllib.error.HTTPError as e:
            # 405 Method Not Allowed indica che la collezione esiste già
            if e.code not in (405, 301, 302):
                logger.warning(f"[NEXTCLOUD] MKCOL su {percorso_corrente} ha restituito {e.code}")
        except Exception as e:
            logger.warning(f"[NEXTCLOUD] Errore creazione cartella {percorso_corrente}: {e}")
            return False

    return True


def carica_backup_su_nextcloud(filepath: str, filename: str, db: Optional[Session] = None) -> Dict[str, Any]:
    """Carica un file di backup completato su Nextcloud via WebDAV (HTTP PUT)."""
    cfg = get_nextcloud_config(db)["privata"]
    if not cfg["abilitato"]:
        return {"caricato": False, "motivo": "Integrazione Nextcloud disattivata"}

    base_url = _normalizza_base_url(cfg["url"])
    utente = cfg["utente"]
    password = cfg["password"]
    cartella = (cfg["cartella"] or "Backups/Albert").strip("/")

    if not base_url or not utente or not password:
        msg_err = "Configurazione Nextcloud incompleta (URL, utente o password mancanti)"
        logger.warning(f"[NEXTCLOUD] {msg_err}")
        _aggiorna_stato_sync(db, False, msg_err)
        return {"caricato": False, "errore": msg_err}

    # Assicura che la cartella esista su Nextcloud
    garantisci_cartella_remota(base_url, utente, password, cartella)

    target_url = f"{base_url}/remote.php/dav/files/{utente}/{cartella}/{filename}"
    headers = _crea_auth_header(utente, password)
    headers["Content-Type"] = "application/octet-stream"
    headers["User-Agent"] = "Albert-Finance-Backup/1.0"

    try:
        stat = os.stat(filepath)
        headers["Content-Length"] = str(stat.st_size)

        with open(filepath, "rb") as f_data:
            req = urllib.request.Request(target_url, data=f_data, headers=headers, method="PUT")
            with urllib.request.urlopen(req, timeout=180) as resp:
                if resp.status in (200, 201, 204):
                    dim_kb = round(stat.st_size / 1024.0, 1)
                    msg_ok = f"Sincronizzato ({filename}, {dim_kb} KB)"
                    logger.info(f"[NEXTCLOUD] Backup caricato con successo su {target_url}")
                    _aggiorna_stato_sync(db, True, msg_ok)
                    return {
                        "caricato": True,
                        "url_remoto": target_url,
                        "messaggio": msg_ok,
                    }
                else:
                    msg_fail = f"Nextcloud ha restituito HTTP {resp.status}"
                    _aggiorna_stato_sync(db, False, msg_fail)
                    return {"caricato": False, "errore": msg_fail}

    except Exception as e:
        msg_fail = f"Errore caricamento: {e}"
        logger.error(f"[NEXTCLOUD] {msg_fail}", exc_info=True)
        _aggiorna_stato_sync(db, False, msg_fail)
        return {"caricato": False, "errore": msg_fail}


def elimina_backup_da_nextcloud(filename: str, db: Optional[Session] = None) -> bool:
    """Elimina un file di backup da Nextcloud (invocato dalla rotazione FIFO per non occupare spazio inutile)."""
    cfg = get_nextcloud_config(db)["privata"]
    if not cfg["abilitato"]:
        return False

    base_url = _normalizza_base_url(cfg["url"])
    utente = cfg["utente"]
    password = cfg["password"]
    cartella = (cfg["cartella"] or "Backups/Albert").strip("/")

    if not base_url or not utente or not password:
        return False

    target_url = f"{base_url}/remote.php/dav/files/{utente}/{cartella}/{filename}"
    headers = _crea_auth_header(utente, password)
    headers["User-Agent"] = "Albert-Finance-Backup/1.0"

    try:
        req = urllib.request.Request(target_url, headers=headers, method="DELETE")
        with urllib.request.urlopen(req, timeout=30) as resp:
            logger.info(f"[NEXTCLOUD ROTAZIONE] Rimosso backup obsoleto da Nextcloud: {filename} (HTTP {resp.status})")
            return True
    except urllib.error.HTTPError as e:
        # Se 404, non era presente o era già stato rimosso
        if e.code == 404:
            return True
        logger.warning(f"[NEXTCLOUD ROTAZIONE] Errore rimozione {filename}: HTTP {e.code}")
        return False
    except Exception as e:
        logger.warning(f"[NEXTCLOUD ROTAZIONE] Errore rimozione {filename}: {e}")
        return False


def _aggiorna_stato_sync(db: Optional[Session], successo: bool, messaggio: str):
    """Salva il timestamp e l'esito dell'ultimo sync nel database."""
    if db is None:
        return
    try:
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        for k, v in [("nextcloud_ultimo_sync", now_str), ("nextcloud_ultimo_stato", messaggio)]:
            item = db.query(ImpostazioneSistema).filter(ImpostazioneSistema.chiave == k).first()
            if not item:
                item = ImpostazioneSistema(chiave=k, valore=v)
                db.add(item)
            else:
                item.valore = v
        db.commit()
    except Exception as e:
        logger.warning(f"[NEXTCLOUD] Impossibile aggiornare stato sync in DB: {e}")
