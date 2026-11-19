"""
Unit test per le route e le funzionalità del modulo Admin (Issue #20).
"""
import os
from unittest.mock import MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["ADMIN_USERNAME"] = "testadmin"
os.environ["ADMIN_PASSWORD"] = "testpass"

from app.database import Base
from app.models import Utente, Notifica, ImpostazioneSistema, BuonoSconto
from app.admin.routes.utenti import lista_utenti_admin, imposta_status_vip, SetVipRequest
from app.admin.routes.notifiche import invia_notifica_broadcast, InviaNotificaRequest
from app.admin.routes.impostazioni import (
    leggi_piani, salva_piani, PianiRequest,
    lista_buoni_sconto, crea_buono_sconto, BuonoScontoCreate,
)
from app.admin.routes.backup import _formatta_bytes

engine = create_engine("sqlite:///:memory:")
TestingSessionLocal = sessionmaker(bind=engine)
Base.metadata.create_all(bind=engine)


def test_privacy_utenti():
    db = TestingSessionLocal()
    # Inserisci utente di test con dati sensibili
    u = Utente(
        nome="Mario", cognome="Rossi", email="mario@test.it",
        password_hash="secret_hash", is_vip=False
    )
    db.add(u)
    db.commit()

    utenti = lista_utenti_admin(admin="testadmin", db=db)
    assert len(utenti) >= 1
    primo = utenti[0]

    # Verifica che contenga solo le chiavi autorizzate
    chiavi_attese = {"id_utente", "nome", "cognome", "email", "is_vip", "data_creazione"}
    assert set(primo.keys()) == chiavi_attese

    # Verifica che NON ci siano password hash o relazioni esposte
    assert "password_hash" not in primo
    assert "password" not in primo
    assert "portafogli" not in primo
    assert "transazioni" not in primo
    assert primo["email"] == "mario@test.it"
    assert primo["is_vip"] is False
    print("✓ test_privacy_utenti SUPERATO")


def test_assegna_vip():
    db = TestingSessionLocal()
    u = db.query(Utente).first()
    res = imposta_status_vip(id_utente=u.id_utente, data=SetVipRequest(is_vip=True), admin="testadmin", db=db)
    assert res["is_vip"] is True

    # Verifica sul DB
    db.refresh(u)
    assert u.is_vip is True
    print("✓ test_assegna_vip SUPERATO")


def test_invia_notifiche():
    db = TestingSessionLocal()
    # Crea un utente standard e un utente VIP
    u_std = Utente(nome="Standard", cognome="User", email="std@test.it", is_vip=False)
    u_vip = Utente(nome="VIP", cognome="User", email="vip@test.it", is_vip=True)
    db.add_all([u_std, u_vip])
    db.commit()

    # 1. Notifica a tutti
    res_tutti = invia_notifica_broadcast(
        data=InviaNotificaRequest(titolo="News", messaggio="Tutti", target="tutti"),
        admin="testadmin", db=db
    )
    assert res_tutti["conteggio"] >= 3

    # 2. Notifica solo VIP
    res_vip = invia_notifica_broadcast(
        data=InviaNotificaRequest(titolo="Esclusivo", messaggio="Solo VIP", target="vip"),
        admin="testadmin", db=db
    )
    assert res_vip["conteggio"] == 2  # Mario (VIP da prima) + VIP User

    # 3. Notifica personalizzata per email
    res_custom = invia_notifica_broadcast(
        data=InviaNotificaRequest(
            titolo="Personale", messaggio="A std",
            target="personalizzato", email_destinatari="std@test.it"
        ),
        admin="testadmin", db=db
    )
    assert res_custom["conteggio"] == 1
    print("✓ test_invia_notifiche SUPERATO")


def test_piani_e_buoni():
    db = TestingSessionLocal()
    # Salva piani
    salva_piani(PianiRequest(costo_mensile=7.99, costo_annuale=79.90), admin="testadmin", db=db)
    piani = leggi_piani(admin="testadmin", db=db)
    assert piani["costo_mensile"] == 7.99
    assert piani["costo_annuale"] == 79.90

    # Crea buono sconto
    crea_buono_sconto(BuonoScontoCreate(codice="WELCOME20", tipo="percentuale", valore=20), admin="testadmin", db=db)
    buoni = lista_buoni_sconto(admin="testadmin", db=db)
    assert any(b["codice"] == "WELCOME20" and b["valore"] == 20.0 for b in buoni)
    print("✓ test_piani_e_buoni SUPERATO")


def test_formatta_bytes():
    assert "1.0 KB" in _formatta_bytes(1024)
    assert "1.0 MB" in _formatta_bytes(1024 * 1024)
    print("✓ test_formatta_bytes SUPERATO")


if __name__ == "__main__":
    test_privacy_utenti()
    test_assegna_vip()
    test_invia_notifiche()
    test_piani_e_buoni()
    test_formatta_bytes()
    print("TUTTI I TEST ADMIN SUPERATI CON SUCCESSO!")
