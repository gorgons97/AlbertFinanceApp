"""
Servizio per la gestione e lo scheduling delle transazioni periodiche (Issue #68).

Logica di periodicità:
1. ogni_giorno (tipo_periodica=1):
   - Scatta ogni giorno se data_ultima_esecuzione != oggi.
2. ogni_tot_giorni (tipo_periodica=2):
   - val_1: Delta giorni (es. 10).
   - val_2: Counter dei giorni mancanti.
   - Quando val_2 <= 0, scatta l'aggiunta, data_ultima_esecuzione = oggi e val_2 viene reimpostato a (val_1 - 1).
   - Negli altri giorni val_2 viene decrementato di 1.
3. settimanale (tipo_periodica=3):
   - val_1: Giorno della settimana da 1 (Lunedì) a 7 (Domenica).
   - Scatta se oggi.isoweekday() == val_1 e non ancora eseguita oggi.
4. mensile (tipo_periodica=4):
   - val_1: Giorno del mese (1..31).
   - Gestione fine mese: se il mese corrente ha meno giorni (es. 28 a febbraio, 30 ad aprile),
     scatta l'ultimo giorno del mese (min(val_1, ultimo_giorno_mese)).
5. annuale (tipo_periodica=5):
   - val_1: Giorno del mese (1..31).
   - val_2: Mese (1..12).
   - Scatta se oggi.month == val_2 e oggi.day == min(val_1, ultimo_giorno_mese).
"""

import calendar
import logging
from datetime import date as date_type, time as time_type
from typing import Optional, List
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy.orm import Session

from ..models import (
    TransazionePeriodica, Transazione, Portafoglio, Categoria,
    TIPO_PERIODICA, TIPO_PERIODICA_REV,
)
from ..services.saldi import ricalcola_saldo

logger = logging.getLogger(__name__)


def _to_decimal(val) -> Decimal:
    if val is None:
        return Decimal("0.00")
    return Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ultimo_giorno_del_mese(anno: int, mese: int) -> int:
    return calendar.monthrange(anno, mese)[1]


def calcola_giorno_scadenza_mensile(anno: int, mese: int, giorno_desiderato: int) -> int:
    """Restituisce il giorno effettivo di scadenza per il mese dato, gestendo
    i mesi con meno giorni dell'atteso (es. giorno 31 su febbraio -> 28 o 29)."""
    ultimo = _ultimo_giorno_del_mese(anno, mese)
    return min(max(1, giorno_desiderato), ultimo)


def valuta_scadenza(tp: TransazionePeriodica, oggi: date_type) -> bool:
    """Verifica se una transazione periodica attiva e' in scadenza nella data data."""
    if not tp.attivo:
        return False

    # Evita doppie esecuzioni nello stesso giorno
    if tp.data_ultima_esecuzione == oggi:
        return False

    t_per = tp.tipo_periodica

    # 1. Ogni giorno
    if t_per == 1:
        return True

    # 2. Ogni tot giorni
    if t_per == 2:
        if not tp.val_1 or tp.val_1 <= 0:
            return False
        # Se il contatore è nullo o <= 0, scatta oggi
        return (tp.val_2 is None or tp.val_2 <= 0)

    # 3. Settimanalmente (1=Lunedì .. 7=Domenica)
    if t_per == 3:
        if not tp.val_1 or not (1 <= tp.val_1 <= 7):
            return False
        return oggi.isoweekday() == tp.val_1

    # 4. Mensile
    if t_per == 4:
        if not tp.val_1:
            return False
        target_day = calcola_giorno_scadenza_mensile(oggi.year, oggi.month, tp.val_1)
        return oggi.day == target_day

    # 5. Annuale
    if t_per == 5:
        if not tp.val_1 or not tp.val_2 or not (1 <= tp.val_2 <= 12):
            return False
        if oggi.month != tp.val_2:
            return False
        target_day = calcola_giorno_scadenza_mensile(oggi.year, oggi.month, tp.val_1)
        return oggi.day == target_day

    return False


def _get_or_create_categoria_trasferimento(db: Session, nome: str, tipo: int) -> Categoria:
    cat = db.query(Categoria).filter(Categoria.nome == nome, Categoria.tipo == tipo).first()
    if not cat:
        cat = Categoria(nome=nome, tipo=tipo)
        db.add(cat)
        db.flush()
    return cat


def esegui_transazione_periodica(
    db: Session,
    tp: TransazionePeriodica,
    data_riferimento: Optional[date_type] = None,
) -> List[Transazione]:
    """Crea la transazione (o la coppia di transazioni se trasferimento) corrispondente
    alla transazione periodica specificata e aggiorna data_ultima_esecuzione e contatori."""
    oggi = data_riferimento or date_type.today()
    ora_default = time_type(0, 0, 0)
    create: List[Transazione] = []

    importo = _to_decimal(tp.importo)

    if tp.tipo in (1, 2):  # Spesa o Guadagno
        direzione = 1 if tp.tipo == 1 else 2
        t = Transazione(
            id_utente=tp.id_utente,
            id_portafoglio=tp.id_portafoglio,
            id_categoria=tp.id_categoria,
            tipo=tp.tipo,
            direzione=direzione,
            importo=importo,
            descrizione=tp.descrizione or "",
            data_transazione=oggi,
            ora_transazione=ora_default,
        )
        db.add(t)
        db.flush()
        ricalcola_saldo(db, tp.id_portafoglio)
        create.append(t)

    elif tp.tipo == 3:  # Trasferimento
        if not tp.id_portafoglio_destinazione:
            raise ValueError("Per un trasferimento e' richiesto un portafoglio di destinazione")

        cat_out = _get_or_create_categoria_trasferimento(db, "Trasferimento in uscita", 3)
        cat_in = _get_or_create_categoria_trasferimento(db, "Trasferimento in entrata", 3)

        pf_orig = db.query(Portafoglio).filter(Portafoglio.id_portafoglio == tp.id_portafoglio).first()
        pf_dest = db.query(Portafoglio).filter(Portafoglio.id_portafoglio == tp.id_portafoglio_destinazione).first()
        desc = tp.descrizione or f"Trasferimento periodico da {pf_orig.nome if pf_orig else ''} a {pf_dest.nome if pf_dest else ''}"

        uscita = Transazione(
            id_utente=tp.id_utente,
            id_portafoglio=tp.id_portafoglio,
            id_categoria=cat_out.id_categoria,
            tipo=3,
            direzione=1,
            importo=importo,
            descrizione=desc,
            data_transazione=oggi,
            ora_transazione=ora_default,
        )
        db.add(uscita)
        db.flush()

        entrata = Transazione(
            id_utente=tp.id_utente,
            id_portafoglio=tp.id_portafoglio_destinazione,
            id_categoria=cat_in.id_categoria,
            tipo=3,
            direzione=2,
            importo=importo,
            descrizione=desc,
            data_transazione=oggi,
            ora_transazione=ora_default,
            id_transazione_collegata=uscita.id_transazione,
        )
        db.add(entrata)
        db.flush()
        uscita.id_transazione_collegata = entrata.id_transazione

        ricalcola_saldo(db, tp.id_portafoglio)
        ricalcola_saldo(db, tp.id_portafoglio_destinazione)
        create.extend([uscita, entrata])

    # Aggiorna lo stato della transazione periodica
    tp.data_ultima_esecuzione = oggi
    if tp.tipo_periodica == 2:
        # Reset del counter al delta - 1 (in modo che riparta il conteggio per la prossima volta)
        delta = tp.val_1 or 1
        tp.val_2 = max(0, delta - 1)

    db.flush()
    return create


def processa_transazioni_periodiche_del_giorno(
    db: Session,
    data_riferimento: Optional[date_type] = None,
) -> dict:
    """Cicla su tutte le transazioni periodiche attive:
    - Se in scadenza oggi: esegue la transazione, aggiorna saldo e resetta counter.
    - Se non in scadenza ed è di tipo 'ogni tot giorni': decrementa il counter val_2 se > 0.
    """
    oggi = data_riferimento or date_type.today()
    periodiche = db.query(TransazionePeriodica).filter(TransazionePeriodica.attivo == True).all()

    eseguite = 0
    decrementate = 0

    for tp in periodiche:
        try:
            if valuta_scadenza(tp, oggi):
                esegui_transazione_periodica(db, tp, data_riferimento=oggi)
                eseguite += 1
                logger.info(
                    f"[PERIODICHE] Eseguita transazione periodica #{tp.id_transazione_periodica} "
                    f"(utente={tp.id_utente}, tipo={tp.tipo}, importo={tp.importo})"
                )
            elif tp.tipo_periodica == 2 and tp.data_ultima_esecuzione != oggi:
                # Se non e' scattata oggi ma fa parte della catena ogni tot giorni, decrementa counter
                if tp.val_2 is not None and tp.val_2 > 0:
                    tp.val_2 -= 1
                    decrementate += 1
        except Exception as e:
            logger.error(f"[PERIODICHE] Errore elaborando #{tp.id_transazione_periodica}: {e}", exc_info=True)

    db.commit()
    return {"eseguite": eseguite, "decrementate": decrementate, "data": str(oggi)}
