import React, { useState, useEffect, useCallback } from 'react';
import { useTranslation } from 'react-i18next';
import { trd } from '../../i18n';
import api from '../../api';
import ConfirmModal from './ConfirmModal';
import './TransazioniPeriodiche.css';

const TIPI_ICONE = { spesa: '💸', guadagno: '💰', trasferimento: '🔄' };
const GIORNI_SETTIMANA = [
    { id: 1, label: 'Lunedì' },
    { id: 2, label: 'Martedì' },
    { id: 3, label: 'Mercoledì' },
    { id: 4, label: 'Giovedì' },
    { id: 5, label: 'Venerdì' },
    { id: 6, label: 'Sabato' },
    { id: 7, label: 'Domenica' },
];

const MESI = [
    { id: 1, label: 'Gennaio' },
    { id: 2, label: 'Febbraio' },
    { id: 3, label: 'Marzo' },
    { id: 4, label: 'Aprile' },
    { id: 5, label: 'Maggio' },
    { id: 6, label: 'Giugno' },
    { id: 7, label: 'Luglio' },
    { id: 8, label: 'Agosto' },
    { id: 9, label: 'Settembre' },
    { id: 10, label: 'Ottobre' },
    { id: 11, label: 'Novembre' },
    { id: 12, label: 'Dicembre' },
];

const TransazioniPeriodiche = ({ onTransazioneCreata, onVaiATransazioni }) => {
    const { t } = useTranslation();
    const [periodiche, setPeriodiche] = useState([]);
    const [portafogli, setPortafogli] = useState([]);
    const [categorie, setCategorie] = useState([]);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState('');
    const [success, setSuccess] = useState('');

    // Modal Form State
    const [modalOpen, setModalOpen] = useState(false);
    const [editingItem, setEditingItem] = useState(null);

    const [formTipo, setFormTipo] = useState('spesa');
    const [formPortafoglio, setFormPortafoglio] = useState('');
    const [formDestinazione, setFormDestinazione] = useState('');
    const [formCategoria, setFormCategoria] = useState('');
    const [formImporto, setFormImporto] = useState('');
    const [formDescrizione, setFormDescrizione] = useState('');
    const [formTipoPeriodica, setFormTipoPeriodica] = useState('ogni_giorno');
    const [formVal1, setFormVal1] = useState(1);
    const [formVal2, setFormVal2] = useState(1);
    const [formAttivo, setFormAttivo] = useState(true);

    // Delete Modal
    const [deleteTarget, setDeleteTarget] = useState(null);

    const caricaDati = useCallback(async () => {
        try {
            setLoading(true);
            const [rPf, rCat, rPer] = await Promise.all([
                api.get('/api/portafogli/'),
                api.get('/api/categorie/'),
                api.get('/api/transazioni-periodiche/'),
            ]);
            setPortafogli(rPf.data);
            setCategorie(rCat.data);
            setPeriodiche(rPer.data);
        } catch {
            setError(t('Errore nel caricamento dati'));
        } finally {
            setLoading(false);
        }
    }, [t]);

    useEffect(() => {
        caricaDati();
    }, [caricaDati]);

    const apriCrea = () => {
        setEditingItem(null);
        setFormTipo('spesa');
        setFormPortafoglio(portafogli.length > 0 ? String(portafogli[0].id_portafoglio) : '');
        setFormDestinazione(portafogli.length > 1 ? String(portafogli[1].id_portafoglio) : '');
        const catSpesa = categorie.filter(c => c.tipo === 'spesa');
        setFormCategoria(catSpesa.length > 0 ? String(catSpesa[0].id_categoria) : '');
        setFormImporto('');
        setFormDescrizione('');
        setFormTipoPeriodica('ogni_giorno');
        setFormVal1(1);
        setFormVal2(1);
        setFormAttivo(true);
        setModalOpen(true);
    };

    const apriModifica = (tp) => {
        setEditingItem(tp);
        setFormTipo(tp.tipo);
        setFormPortafoglio(String(tp.id_portafoglio));
        setFormDestinazione(tp.id_portafoglio_destinazione ? String(tp.id_portafoglio_destinazione) : '');
        setFormCategoria(tp.id_categoria ? String(tp.id_categoria) : '');
        setFormImporto(String(tp.importo));
        setFormDescrizione(tp.descrizione || '');
        setFormTipoPeriodica(tp.tipo_periodica);
        setFormVal1(tp.val_1 || 1);
        setFormVal2(tp.val_2 || 1);
        setFormAttivo(tp.attivo);
        setModalOpen(true);
    };

    const salva = async (e) => {
        e.preventDefault();
        try {
            setError('');
            const payload = {
                id_portafoglio: parseInt(formPortafoglio),
                id_categoria: formTipo !== 'trasferimento' ? parseInt(formCategoria) : null,
                id_portafoglio_destinazione: formTipo === 'trasferimento' ? parseInt(formDestinazione) : null,
                tipo: formTipo,
                importo: parseFloat(formImporto),
                descrizione: formDescrizione.trim(),
                tipo_periodica: formTipoPeriodica,
                val_1: parseInt(formVal1) || null,
                val_2: parseInt(formVal2) || null,
                attivo: formAttivo,
            };

            if (editingItem) {
                await api.put(`/api/transazioni-periodiche/${editingItem.id_transazione_periodica}`, payload);
                setSuccess(t('Transazione periodica aggiornata!'));
            } else {
                await api.post('/api/transazioni-periodiche/', payload);
                setSuccess(t('Transazione periodica creata con successo!'));
            }

            setModalOpen(false);
            caricaDati();
            setTimeout(() => setSuccess(''), 3000);
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t("Errore durante il salvataggio"));
        }
    };

    const toggleAttivo = async (id) => {
        try {
            await api.patch(`/api/transazioni-periodiche/${id}/toggle`);
            setPeriodiche(prev => prev.map(p => p.id_transazione_periodica === id ? { ...p, attivo: !p.attivo } : p));
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t('Errore cambio stato'));
        }
    };

    const eseguiOra = async (id) => {
        try {
            setError('');
            const res = await api.post(`/api/transazioni-periodiche/${id}/esegui-ora`);
            setSuccess(res.data.message || t('Transazione eseguita con successo!'));
            caricaDati();
            if (onTransazioneCreata) {
                onTransazioneCreata();
            }
            setTimeout(() => setSuccess(''), 6000);
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t('Errore esecuzione immediata'));
        }
    };

    const confermaElimina = async () => {
        if (!deleteTarget) return;
        try {
            await api.delete(`/api/transazioni-periodiche/${deleteTarget.id_transazione_periodica}`);
            setPeriodiche(prev => prev.filter(p => p.id_transazione_periodica !== deleteTarget.id_transazione_periodica));
            setDeleteTarget(null);
            setSuccess(t('Transazione periodica eliminata'));
            setTimeout(() => setSuccess(''), 2500);
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t('Errore eliminazione'));
        }
    };

    const formattaFrequenza = (tp) => {
        switch (tp.tipo_periodica) {
            case 'ogni_giorno':
                return t('Ogni giorno');
            case 'ogni_tot_giorni':
                return `${t('Ogni')} ${tp.val_1} ${t('giorni')}${tp.val_2 !== null ? ` (${t('mancano')} ${tp.val_2} gg)` : ''}`;
            case 'settimanale': {
                const g = GIORNI_SETTIMANA.find(item => item.id === tp.val_1);
                return `${t('Ogni settimana')} (${t(g ? g.label : 'Giorno')} )`;
            }
            case 'mensile':
                return `${t('Il giorno')} ${tp.val_1} ${t('di ogni mese')} (${t('ultimo giorno per mesi più brevi')})`;
            case 'annuale': {
                const m = MESI.find(item => item.id === tp.val_2);
                return `${t('Ogni anno il')} ${tp.val_1} ${t(m ? m.label : '')}`;
            }
            default:
                return tp.tipo_periodica;
        }
    };

    const catDisp = categorie.filter(c => c.tipo === formTipo);

    if (loading) return <p className="tp-loading">{t('Caricamento transazioni periodiche...')}</p>;

    return (
        <div className="tp-container">
            <div className="tp-header">
                <div>
                    <h3 className="tp-title">🔄 {t('Transazioni Periodiche')}</h3>
                    <p className="tp-header-desc">{t('Imposta pagamenti, entrate e trasferimenti ricorrenti automatici.')}</p>
                </div>
                <button className="tp-btn-new" onClick={apriCrea}>
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5"><path d="M12 5v14M5 12h14"/></svg>
                    {t('Nuova Periodica')}
                </button>
            </div>

            {error && <div className="transazioni-message error">{error}</div>}
            {success && (
                <div className="transazioni-message success tp-success-banner">
                    <span>{success}</span>
                    {onVaiATransazioni && (
                        <button
                            type="button"
                            className="tp-btn-goto-transazioni"
                            onClick={onVaiATransazioni}
                        >
                            {t('Vedi in Tutte le Transazioni')} →
                        </button>
                    )}
                </div>
            )}

            {periodiche.length === 0 ? (
                <div className="tp-empty-state">
                    <div className="tp-empty-icon">📅</div>
                    <div className="tp-empty-title">{t('Nessuna transazione periodica')}</div>
                    <div className="tp-empty-desc">{t('Non hai ancora impostato transazioni ricorrenti come mutui, affitti, stipendi o abbonamenti.')}</div>
                    <button className="tp-btn-new" onClick={apriCrea}>
                        {t('Crea la prima periodica')}
                    </button>
                </div>
            ) : (
                <div className="tp-list">
                    {periodiche.map(tp => (
                        <div key={tp.id_transazione_periodica} className={`tp-card ${!tp.attivo ? 'inattivo' : ''}`}>
                            <div className="tp-card-header">
                                <div className="tp-card-main-info">
                                    <div className="tp-icon">{TIPI_ICONE[tp.tipo] || '💳'}</div>
                                    <div className="tp-details">
                                        <div className="tp-desc">{tp.descrizione || t(tp.tipo.charAt(0).toUpperCase() + tp.tipo.slice(1))}</div>
                                        <div className="tp-meta">
                                            {tp.tipo === 'trasferimento' ? (
                                                <span>{t('Da')}: <strong>{tp.nome_portafoglio}</strong> → {t('A')}: <strong>{tp.nome_portafoglio_destinazione}</strong></span>
                                            ) : (
                                                <span>{tp.nome_portafoglio} · {tp.nome_categoria}</span>
                                            )}
                                        </div>
                                    </div>
                                </div>
                                <div className="tp-amount-box">
                                    <div className={`tp-amount ${tp.tipo}`}>
                                        {tp.direzione === 2 ? '+' : '-'}{tp.importo.toFixed(2)} €
                                    </div>
                                    <span className={`tp-badge-tag ${tp.attivo ? 'attivo' : 'pausa'}`}>
                                        {tp.attivo ? t('Attiva') : t('In pausa')}
                                    </span>
                                </div>
                            </div>

                            <div className="tp-schedule-info">
                                <span className="tp-schedule-icon">⏰</span>
                                <div>
                                    <strong>{t('Frequenza')}:</strong> {formattaFrequenza(tp)}
                                    {tp.data_ultima_esecuzione && (
                                        <span className="tp-schedule-last">
                                            • {t('Ultima esecuzione')}: {tp.data_ultima_esecuzione}
                                        </span>
                                    )}
                                </div>
                            </div>

                            <div className="tp-actions">
                                <button className="tp-action-btn btn-run" onClick={() => eseguiOra(tp.id_transazione_periodica)} title={t('Esegui ora')}>
                                    ⚡ {t('Esegui adesso')}
                                </button>
                                <button className="tp-action-btn" onClick={() => toggleAttivo(tp.id_transazione_periodica)}>
                                    {tp.attivo ? `⏸️ ${t('Sospendi')}` : `▶️ ${t('Attiva')}`}
                                </button>
                                <button className="tp-action-btn" onClick={() => apriModifica(tp)}>
                                    ✏️ {t('Modifica')}
                                </button>
                                <button className="tp-action-btn btn-delete" onClick={() => setDeleteTarget(tp)}>
                                    🗑️ {t('Elimina')}
                                </button>
                            </div>
                        </div>
                    ))}
                </div>
            )}

            {/* Modal Creazione / Modifica */}
            {modalOpen && (
                <div className="tp-modal-overlay">
                    <div className="tp-modal">
                        <h4 className="tp-modal-title">
                            {editingItem ? t('Modifica Transazione Periodica') : t('Nuova Transazione Periodica')}
                        </h4>

                        <form onSubmit={salva} className="tp-form">
                            {/* Tipologia */}
                            <div className="tp-form-group">
                                <label>{t('Tipologia')}</label>
                                <div className="transazioni-tabs">
                                    {['spesa', 'guadagno', 'trasferimento'].map(tipo => (
                                        <button key={tipo} type="button"
                                            className={`transazioni-tab ${formTipo === tipo ? 'active' : ''}`}
                                            onClick={() => setFormTipo(tipo)}>
                                            {TIPI_ICONE[tipo]} {t(tipo.charAt(0).toUpperCase() + tipo.slice(1))}
                                        </button>
                                    ))}
                                </div>
                            </div>

                            {/* Portafoglio / Origine & Destinazione */}
                            {formTipo === 'trasferimento' ? (
                                <div style={{ display: 'flex', gap: '0.75rem' }}>
                                    <div className="tp-form-group" style={{ flex: 1 }}>
                                        <label>{t('Portafoglio Origine')}</label>
                                        <select className="transazioni-input" value={formPortafoglio}
                                            onChange={e => setFormPortafoglio(e.target.value)} required>
                                            {portafogli.map(p => <option key={p.id_portafoglio} value={p.id_portafoglio}>{p.nome}</option>)}
                                        </select>
                                    </div>
                                    <div className="tp-form-group" style={{ flex: 1 }}>
                                        <label>{t('Portafoglio Destinazione')}</label>
                                        <select className="transazioni-input" value={formDestinazione}
                                            onChange={e => setFormDestinazione(e.target.value)} required>
                                            {portafogli.map(p => <option key={p.id_portafoglio} value={p.id_portafoglio}>{p.nome}</option>)}
                                        </select>
                                    </div>
                                </div>
                            ) : (
                                <div style={{ display: 'flex', gap: '0.75rem' }}>
                                    <div className="tp-form-group" style={{ flex: 1 }}>
                                        <label>{t('Portafoglio')}</label>
                                        <select className="transazioni-input" value={formPortafoglio}
                                            onChange={e => setFormPortafoglio(e.target.value)} required>
                                            {portafogli.map(p => <option key={p.id_portafoglio} value={p.id_portafoglio}>{p.nome}</option>)}
                                        </select>
                                    </div>
                                    <div className="tp-form-group" style={{ flex: 1 }}>
                                        <label>{t('Categoria')}</label>
                                        <select className="transazioni-input" value={formCategoria}
                                            onChange={e => setFormCategoria(e.target.value)} required>
                                            {catDisp.map(c => (
                                                <option key={c.id_categoria} value={c.id_categoria}>
                                                    {c.id_categoria_padre ? `↳ ${c.nome} (${c.nome_categoria_padre || ''})` : c.nome}
                                                </option>
                                            ))}
                                        </select>
                                    </div>
                                </div>
                            )}

                            {/* Importo e Descrizione */}
                            <div style={{ display: 'flex', gap: '0.75rem' }}>
                                <div className="tp-form-group" style={{ flex: 1 }}>
                                    <label>{t('Importo (€)')}</label>
                                    <input type="number" className="transazioni-input" placeholder="0.00"
                                        value={formImporto} onChange={e => setFormImporto(e.target.value)}
                                        step="0.01" min="0.01" required />
                                </div>
                                <div className="tp-form-group" style={{ flex: 2 }}>
                                    <label>{t('Descrizione')}</label>
                                    <input type="text" className="transazioni-input" placeholder={t('es. Rata mutuo, Abbonamento...')}
                                        value={formDescrizione} onChange={e => setFormDescrizione(e.target.value)} maxLength={200} />
                                </div>
                            </div>

                            {/* Periodicità */}
                            <div className="tp-form-group">
                                <label>{t('Frequenza di ripetizione')}</label>
                                <select className="transazioni-input" value={formTipoPeriodica}
                                    onChange={e => setFormTipoPeriodica(e.target.value)}>
                                    <option value="ogni_giorno">{t('Ogni giorno')}</option>
                                    <option value="ogni_tot_giorni">{t('Ogni tot giorni')}</option>
                                    <option value="settimanale">{t('Settimanalmente')}</option>
                                    <option value="mensile">{t('Mensile')}</option>
                                    <option value="annuale">{t('Annuale')}</option>
                                </select>
                            </div>

                            {/* Campi dinamici per periodicità */}
                            {formTipoPeriodica === 'ogni_tot_giorni' && (
                                <div className="tp-form-group">
                                    <label>{t('Intervallo di giorni (Delta)')}</label>
                                    <input type="number" className="transazioni-input" min="1" max="365"
                                        value={formVal1} onChange={e => setFormVal1(e.target.value)} required />
                                    <span className="tp-form-hint">{t('La transazione si ripeterà ogni N giorni a partire dalla mezzanotte.')}</span>
                                </div>
                            )}

                            {formTipoPeriodica === 'settimanale' && (
                                <div className="tp-form-group">
                                    <label>{t('Giorno della settimana')}</label>
                                    <select className="transazioni-input" value={formVal1}
                                        onChange={e => setFormVal1(e.target.value)} required>
                                        {GIORNI_SETTIMANA.map(g => (
                                            <option key={g.id} value={g.id}>{t(g.label)}</option>
                                        ))}
                                    </select>
                                </div>
                            )}

                            {formTipoPeriodica === 'mensile' && (
                                <div className="tp-form-group">
                                    <label>{t('Giorno del mese (1 - 31)')}</label>
                                    <input type="number" className="transazioni-input" min="1" max="31"
                                        value={formVal1} onChange={e => setFormVal1(e.target.value)} required />
                                    <span className="tp-form-hint">
                                        ℹ️ {t('Nei mesi con meno giorni (es. 28 a febbraio, 30 ad aprile) verrà eseguita l\'ultimo giorno del mese.')}
                                    </span>
                                </div>
                            )}

                            {formTipoPeriodica === 'annuale' && (
                                <div style={{ display: 'flex', gap: '0.75rem' }}>
                                    <div className="tp-form-group" style={{ flex: 1 }}>
                                        <label>{t('Mese')}</label>
                                        <select className="transazioni-input" value={formVal2}
                                            onChange={e => setFormVal2(e.target.value)} required>
                                            {MESI.map(m => (
                                                <option key={m.id} value={m.id}>{t(m.label)}</option>
                                            ))}
                                        </select>
                                    </div>
                                    <div className="tp-form-group" style={{ flex: 1 }}>
                                        <label>{t('Giorno del mese (1 - 31)')}</label>
                                        <input type="number" className="transazioni-input" min="1" max="31"
                                            value={formVal1} onChange={e => setFormVal1(e.target.value)} required />
                                    </div>
                                </div>
                            )}

                            <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginTop: '0.5rem' }}>
                                <input type="checkbox" id="tp-attivo-check" checked={formAttivo}
                                    onChange={e => setFormAttivo(e.target.checked)} />
                                <label htmlFor="tp-attivo-check" className="tp-checkbox-label">
                                    {t('Attiva subito questa regola di ricorrenza')}
                                </label>
                            </div>

                            <div className="tp-form-actions">
                                <button type="button" className="tp-btn-cancel" onClick={() => setModalOpen(false)}>
                                    {t('Annulla')}
                                </button>
                                <button type="submit" className="tp-btn-new">
                                    {editingItem ? t('Aggiorna') : t('Crea Regola')}
                                </button>
                            </div>
                        </form>
                    </div>
                </div>
            )}

            {/* Modal Conferma Eliminazione */}
            <ConfirmModal
                isOpen={Boolean(deleteTarget)}
                title={t('Elimina Transazione Periodica')}
                message={t('Sei sicuro di voler eliminare questa transazione periodica? Le transazioni già create in passato non verranno eliminate.')}
                onConfirm={confermaElimina}
                onCancel={() => setDeleteTarget(null)}
            />
        </div>
    );
};

export default TransazioniPeriodiche;
