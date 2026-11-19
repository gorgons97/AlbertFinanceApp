from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, validator
from typing import Optional, List

from ...database import get_db
from ...models import Utente, Notifica
from ..auth import require_admin

router = APIRouter(prefix="/api/notifiche", tags=["Admin - Notifiche"])


class InviaNotificaRequest(BaseModel):
    titolo: str
    messaggio: str
    target: str = 'tutti'  # 'tutti' | 'standard' | 'vip' | 'personalizzato'
    email_destinatari: Optional[str] = None
    tipo: Optional[int] = 2  # 2=info, 3=messaggio

    @validator('target')
    def valida_target(cls, v):
        ammessi = ['tutti', 'standard', 'vip', 'personalizzato']
        if v not in ammessi:
            raise ValueError(f"Target non valido. Ammessi: {ammessi}")
        return v


@router.post("/")
def invia_notifica_broadcast(
    data: InviaNotificaRequest,
    admin: str = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """
    Invia notifiche mirate agli utenti:
    - tutti: tutti gli utenti registrati
    - standard: utenti con is_vip == False
    - vip: utenti con is_vip == True
    - personalizzato: lista di email separate da virgola o singola email
    """
    if not data.titolo.strip():
        raise HTTPException(400, "Il titolo della notifica non può essere vuoto")

    query = db.query(Utente)

    if data.target == 'standard':
        query = query.filter(Utente.is_vip == False)
    elif data.target == 'vip':
        query = query.filter(Utente.is_vip == True)
    elif data.target == 'personalizzato':
        if not data.email_destinatari or not data.email_destinatari.strip():
            raise HTTPException(400, "Specifica almeno un indirizzo email per il target personalizzato")
        # Split email separate da virgola e rimuovi spazi
        email_list = [e.strip().lower() for e in data.email_destinatari.split(",") if e.strip()]
        if not email_list:
            raise HTTPException(400, "Nessun indirizzo email valido specificato")
        query = query.filter(Utente.email.in_(email_list))

    destinatari = query.all()
    if not destinatari:
        return {
            "message": "Nessun destinatario trovato per i criteri specificati",
            "conteggio": 0,
        }

    nuove_notifiche = [
        Notifica(
            id_utente=u.id_utente,
            id_mittente=None,  # Notifica di sistema dall'Admin
            tipo=data.tipo or 2,
            titolo=data.titolo.strip(),
            messaggio=data.messaggio.strip() if data.messaggio else "",
            letto=False,
        )
        for u in destinatari
    ]

    db.add_all(nuove_notifiche)
    db.commit()

    return {
        "message": f"Notifica inviata con successo a {len(nuove_notifiche)} utente/i",
        "conteggio": len(nuove_notifiche),
        "target": data.target,
    }
