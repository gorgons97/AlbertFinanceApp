"""
Unit test per la logica di calcolo delle periodicità (Issue #68).
"""
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

from app.models import TransazionePeriodica
from app.services.transazioni_periodiche_service import (
    valuta_scadenza,
    calcola_giorno_scadenza_mensile,
)


def test_fine_mese():
    # Febbraio 2026 ha 28 giorni
    assert calcola_giorno_scadenza_mensile(2026, 2, 31) == 28
    assert calcola_giorno_scadenza_mensile(2026, 2, 30) == 28
    assert calcola_giorno_scadenza_mensile(2026, 2, 28) == 28
    assert calcola_giorno_scadenza_mensile(2026, 2, 15) == 15

    # Aprile ha 30 giorni
    assert calcola_giorno_scadenza_mensile(2026, 4, 31) == 30
    assert calcola_giorno_scadenza_mensile(2026, 4, 30) == 30
    assert calcola_giorno_scadenza_mensile(2026, 4, 10) == 10

    # Gennaio ha 31 giorni
    assert calcola_giorno_scadenza_mensile(2026, 1, 31) == 31
    print("✓ test_fine_mese SUPERATO")


def test_valuta_scadenza():
    # 1. Ogni giorno
    tp_giorno = TransazionePeriodica(
        attivo=True, tipo_periodica=1, data_ultima_esecuzione=None
    )
    assert valuta_scadenza(tp_giorno, date(2026, 5, 10)) is True

    # Se già eseguita oggi, non deve riscatattare
    tp_giorno.data_ultima_esecuzione = date(2026, 5, 10)
    assert valuta_scadenza(tp_giorno, date(2026, 5, 10)) is False

    # 2. Ogni tot giorni
    tp_tot = TransazionePeriodica(
        attivo=True, tipo_periodica=2, val_1=10, val_2=0, data_ultima_esecuzione=None
    )
    assert valuta_scadenza(tp_tot, date(2026, 5, 10)) is True

    tp_tot.val_2 = 3
    assert valuta_scadenza(tp_tot, date(2026, 5, 10)) is False

    # 3. Settimanale (es. Mercoledì = 3)
    # 2026-11-19 è Giovedì (isoweekday = 4)
    oggi = date(2026, 11, 19)
    assert oggi.isoweekday() == 4

    tp_sett = TransazionePeriodica(
        attivo=True, tipo_periodica=3, val_1=4, data_ultima_esecuzione=None
    )
    assert valuta_scadenza(tp_sett, oggi) is True

    tp_sett_lun = TransazionePeriodica(
        attivo=True, tipo_periodica=3, val_1=1, data_ultima_esecuzione=None
    )
    assert valuta_scadenza(tp_sett_lun, oggi) is False

    # 4. Mensile con gestione fine mese (giorno 30 su febbraio)
    feb_28 = date(2026, 2, 28)
    tp_mese = TransazionePeriodica(
        attivo=True, tipo_periodica=4, val_1=30, data_ultima_esecuzione=None
    )
    assert valuta_scadenza(tp_mese, feb_28) is True

    feb_27 = date(2026, 2, 27)
    assert valuta_scadenza(tp_mese, feb_27) is False

    # 5. Annuale (es. 15 Agosto)
    tp_ann = TransazionePeriodica(
        attivo=True, tipo_periodica=5, val_1=15, val_2=8, data_ultima_esecuzione=None
    )
    assert valuta_scadenza(tp_ann, date(2026, 8, 15)) is True
    assert valuta_scadenza(tp_ann, date(2026, 8, 14)) is False
    assert valuta_scadenza(tp_ann, date(2026, 9, 15)) is False

    print("✓ test_valuta_scadenza SUPERATO")


if __name__ == "__main__":
    test_fine_mese()
    test_valuta_scadenza()
    print("TUTTI I TEST SUPERATI!")
