import { useTranslation } from 'react-i18next';
import React, { useState, useRef, useEffect } from 'react';
import { trd } from '../../i18n';
import api from '../../api';
import './Impostazioni.css';

const TIPI = [
    { valore: 'spesa', etichetta: 'Spese' },
    { valore: 'guadagno', etichetta: 'Guadagni' },
    { valore: 'trasferimento', etichetta: 'Trasferimenti' },
];

// Pannello filtri riusabile (per export ed eliminazione transazioni)
const FiltriTransazioni = ({
    mode, setMode,
    tipi, setTipi,
    categorieDisponibili, categorie, setCategorie,
    portafogliDisponibili, portafogli, setPortafogli,
    dal, setDal, al, setAl,
}) => {
    const { t } = useTranslation();
    const toggle = (list, setList, v) =>
        setList(list.includes(v) ? list.filter(x => x !== v) : [...list, v]);

    return (
        <div className="filtri-panel">
            <div className="filtri-mode">
                <button
                    type="button"
                    className={`filtri-mode-btn ${mode === 'tutto' ? 'active' : ''}`}
                    onClick={() => setMode('tutto')}>
                    {t('Tutto')}
                </button>
                <button
                    type="button"
                    className={`filtri-mode-btn ${mode === 'filtra' ? 'active' : ''}`}
                    onClick={() => setMode('filtra')}>
                    {t('Filtra')}
                </button>
            </div>

            {mode === 'filtra' && (
                <div className="filtri-body">
                    <div className="filtri-gruppo">
                        <span className="filtri-label">{t("Tipo")}</span>
                        <div className="filtri-chips">
                            {TIPI.map(tipoItem => (
                                <label key={tipoItem.valore} className="chip">
                                    <input type="checkbox"
                                        checked={tipi.includes(tipoItem.valore)}
                                        onChange={() => toggle(tipi, setTipi, tipoItem.valore)} />
                                    {t(tipoItem.etichetta)}
                                </label>
                            ))}
                        </div>
                    </div>

                    <div className="filtri-gruppo">
                        <span className="filtri-label">{t("Categorie")}</span>
                        <div className="filtri-chips">
                            {categorieDisponibili.length === 0 && <span className="filtri-vuoto">{t("Nessuna categoria")}</span>}
                            {categorieDisponibili.map(c => (
                                <label key={c.id_categoria} className="chip">
                                    <input type="checkbox"
                                        checked={categorie.includes(c.id_categoria)}
                                        onChange={() => toggle(categorie, setCategorie, c.id_categoria)} />
                                    {c.nome}
                                </label>
                            ))}
                        </div>
                    </div>

                    <div className="filtri-gruppo">
                        <span className="filtri-label">{t("Portafogli")}</span>
                        <div className="filtri-chips">
                            {portafogliDisponibili.length === 0 && <span className="filtri-vuoto">{t("Nessun portafoglio")}</span>}
                            {portafogliDisponibili.map(p => (
                                <label key={p.id_portafoglio} className="chip">
                                    <input type="checkbox"
                                        checked={portafogli.includes(p.id_portafoglio)}
                                        onChange={() => toggle(portafogli, setPortafogli, p.id_portafoglio)} />
                                    {p.nome}
                                </label>
                            ))}
                        </div>
                    </div>

                    <div className="filtri-gruppo filtri-date">
                        <span className="filtri-label">{t("Periodo")}</span>
                        <div className="filtri-date-row">
                            <label>Da
                                <input type="date" value={dal} onChange={e => setDal(e.target.value)} />
                            </label>
                            <label>A
                                <input type="date" value={al} onChange={e => setAl(e.target.value)} />
                            </label>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
};

const Impostazioni = ({ onLogout, currentUser }) => {
    const { t, i18n } = useTranslation();
    const fileRef = useRef(null);
    const [userProfile, setUserProfile] = useState(currentUser || null);
    const [importing, setImporting] = useState(false);
    const [result, setResult] = useState(null);
    const [error, setError] = useState('');

    // Liste disponibili per i filtri
    const [categorie, setCategorie] = useState([]);
    const [portafogli, setPortafogli] = useState([]);

    // Cambio password
    const [pwAttuale, setPwAttuale] = useState('');
    const [pwNuova, setPwNuova] = useState('');
    const [pwConferma, setPwConferma] = useState('');
    const [pwMsg, setPwMsg] = useState('');
    const [pwOk, setPwOk] = useState(false);

    // Eliminazione dati (azioni semplici: portafogli/categorie/utente)
    const [elimModal, setElimModal] = useState(null); // { tipo, titolo, descrizione }
    const [elimPw, setElimPw] = useState('');
    const [elimMsg, setElimMsg] = useState('');
    const [elimBusy, setElimBusy] = useState(false);
    const [elimOk, setElimOk] = useState(false);

    // Eliminazione transazioni smart
    const [elimTransOpen, setElimTransOpen] = useState(false);
    const [elimTransMode, setElimTransMode] = useState('tutto');
    const [elimTransTipi, setElimTransTipi] = useState([]);
    const [elimTransCategorie, setElimTransCategorie] = useState([]);
    const [elimTransPortafogli, setElimTransPortafogli] = useState([]);
    const [elimTransDal, setElimTransDal] = useState('');
    const [elimTransAl, setElimTransAl] = useState('');
    const [elimTransPw, setElimTransPw] = useState('');
    const [elimTransMsg, setElimTransMsg] = useState('');
    const [elimTransBusy, setElimTransBusy] = useState(false);
    const [elimTransOk, setElimTransOk] = useState(false);

    // Export smart
    const [exportOpen, setExportOpen] = useState(false);
    const [exportMode, setExportMode] = useState('tutto');
    const [exportTipi, setExportTipi] = useState([]);
    const [exportCategorie, setExportCategorie] = useState([]);
    const [exportPortafogli, setExportPortafogli] = useState([]);
    const [exportDal, setExportDal] = useState('');
    const [exportAl, setExportAl] = useState('');
    const [exportBusy, setExportBusy] = useState(false);

    // Accordion delle macrocategorie (una sezione aperta alla volta)
    const [aperta, setAperta] = useState(null);
    const toggleSezione = (k) => setAperta(prev => (prev === k ? null : k));

    useEffect(() => {
        api.get('/api/categorie/').then(r => setCategorie(r.data)).catch(() => {});
        api.get('/api/portafogli/').then(r => setPortafogli(r.data)).catch(() => {});
        if (!userProfile) {
            api.get('/api/auth/me').then(r => setUserProfile(r.data)).catch(() => {});
        }
    }, [userProfile]);

    const handleImport = async (e) => {
        const file = e.target.files?.[0];
        if (!file) return;
        setImporting(true); setError(''); setResult(null);
        try {
            const formData = new FormData();
            formData.append('file', file);
            const res = await api.post('/api/backup/import', formData, {
                headers: { 'Content-Type': 'multipart/form-data' },
            });
            setResult(res.data);
        } catch (err) {
            setError(trd(err.response?.data?.detail) || t("Errore durante l'import"));
        } finally {
            setImporting(false);
        }
    };

    const apriExport = () => {
        setExportOpen(true);
        setExportMode('tutto');
        setExportTipi([]); setExportCategorie([]); setExportPortafogli([]);
        setExportDal(''); setExportAl('');
    };

    const eseguiExport = async () => {
        setExportBusy(true); setError('');
        try {
            const params = {};
            if (exportMode === 'filtra') {
                if (exportTipi.length) params.tipi = exportTipi.join(',');
                if (exportCategorie.length) params.id_categorie = exportCategorie.join(',');
                if (exportPortafogli.length) params.id_portafogli = exportPortafogli.join(',');
                if (exportDal) params.dal = exportDal;
                if (exportAl) params.al = exportAl;
            }
            const res = await api.get('/api/backup/export', { responseType: 'blob', params });
            const url = window.URL.createObjectURL(new Blob([res.data]));
            const a = document.createElement('a');
            a.href = url;
            a.download = 'albert_backup.csv';
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
            setExportOpen(false);
        } catch (err) {
            setError(t("Errore durante l'export"));
        } finally {
            setExportBusy(false);
        }
    };

    const scaricaEsempio = async (formato) => {
        try {
            setError('');
            const res = await api.get('/api/backup/import/esempio', { responseType: 'blob', params: { formato } });
            const url = window.URL.createObjectURL(new Blob([res.data]));
            const a = document.createElement('a');
            a.href = url;
            a.download = `albert_esempio_import.${formato}`;
            document.body.appendChild(a);
            a.click();
            a.remove();
            window.URL.revokeObjectURL(url);
        } catch (err) {
            setError(t("Errore durante il download dell'esempio"));
        }
    };

    const cambiaPassword = async (e) => {
        e.preventDefault();
        setPwMsg(''); setPwOk(false);
        if (!pwAttuale || !pwNuova || !pwConferma) {
            setPwMsg(t('Compila tutti i campi'));
            return;
        }
        if (pwNuova.length < 8) {
            setPwMsg(t('La nuova password deve avere almeno 8 caratteri'));
            return;
        }
        if (pwNuova !== pwConferma) {
            setPwMsg(t('Le password non coincidono'));
            return;
        }
        try {
            const res = await api.post('/api/auth/change-password', {
                password_attuale: pwAttuale,
                nuova_password: pwNuova,
            });
            setPwMsg(t(res.data.message || 'Password aggiornata'));
            setPwOk(true);
            setPwAttuale(''); setPwNuova(''); setPwConferma('');
        } catch (err) {
            setPwMsg(t(trd(err.response?.data?.detail) || 'Errore durante il cambio password'));
        }
    };

    // ----- Azioni di eliminazione dati (semplici) -----
    const apriModalElim = (tipo) => {
        const definizioni = {
            portafogli: {
                titolo: 'Elimina tutti i portafogli',
                descrizione: 'Verranno rimossi i tuoi portafogli e le transazioni ad essi collegate. Se un portafoglio è condiviso, la proprietà passa al cointestatario più anziano.',
            },
            categorie: {
                titolo: 'Elimina tutte le categorie',
                descrizione: 'Verranno rimosse le tue categorie e le transazioni ad esse collegate.',
            },
            utente: {
                titolo: 'Elimina account',
                descrizione: 'Verranno rimossi definitivamente il tuo account e tutti i dati ad esso collegati. Azione irreversibile.',
            },
        };
        setElimModal({ tipo, ...definizioni[tipo] });
        setElimPw(''); setElimMsg(''); setElimOk(false);
    };

    const chiudiModalElim = () => {
        if (elimBusy) return;
        setElimModal(null); setElimPw(''); setElimMsg('');
    };

    const confermaEliminazione = async () => {
        if (!elimPw) { setElimMsg(t('Inserisci la password per confermare')); return; }
        setElimBusy(true); setElimMsg(''); setElimOk(false);
        try {
            const res = await api.post(`/api/eliminazione/${elimModal.tipo}`, { password: elimPw });
            setElimMsg(t(res.data.message || 'Operazione completata')); setElimOk(true);
            if (elimModal.tipo === 'utente' && onLogout) {
                setElimModal(null);
                setTimeout(() => onLogout(), 500);
            } else {
                if (elimModal.tipo === 'portafogli') {
                    api.get('/api/portafogli/').then(r => setPortafogli(r.data)).catch(() => {});
                } else if (elimModal.tipo === 'categorie') {
                    api.get('/api/categorie/').then(r => setCategorie(r.data)).catch(() => {});
                }
                setElimModal(null);
                setElimPw('');
                setElimMsg('');
            }
        } catch (err) {
            setElimMsg(t(trd(err.response?.data?.detail) || "Errore durante l'eliminazione"));
        } finally {
            setElimBusy(false);
        }
    };

    // ----- Eliminazione transazioni smart -----
    const apriElimTrans = () => {
        setElimTransOpen(true);
        setElimTransMode('tutto');
        setElimTransTipi([]); setElimTransCategorie([]); setElimTransPortafogli([]);
        setElimTransDal(''); setElimTransAl('');
        setElimTransPw(''); setElimTransMsg(''); setElimTransOk(false);
    };

    const confermaElimTrans = async () => {
        if (!elimTransPw) { setElimTransMsg(t('Inserisci la password per confermare')); return; }
        setElimTransBusy(true); setElimTransMsg(''); setElimTransOk(false);
        try {
            const body = { password: elimTransPw, tutto: elimTransMode === 'tutto' };
            if (elimTransMode === 'filtra') {
                body.tipi = elimTransTipi;
                body.id_categorie = elimTransCategorie;
                body.id_portafogli = elimTransPortafogli;
                body.dal = elimTransDal || undefined;
                body.al = elimTransAl || undefined;
            }
            const res = await api.post('/api/eliminazione/transazioni/filtrate', body);
            setElimTransMsg(t(res.data.message || 'Operazione completata')); setElimTransOk(true);
            setElimTransOpen(false);
            setElimTransPw('');
            setElimTransMsg('');
        } catch (err) {
            setElimTransMsg(t(trd(err.response?.data?.detail) || "Errore durante l'eliminazione"));
        } finally {
            setElimTransBusy(false);
        }
    };

    const azioniEliminazione = [
            { tipo: 'transazioni', icona: '💸', titolo: 'Transazioni', descrizione: 'Elimina tutte le tue transazioni, oppure solo quelle che corrispondono a filtri specifici.' },
            { tipo: 'portafogli', icona: '👛', titolo: 'Portafogli', descrizione: 'Elimina tutti i portafogli (escluso Generale) e le transazioni collegate.' },
            { tipo: 'categorie', icona: '🏷', titolo: 'Categorie', descrizione: 'Elimina tutte le categorie e le transazioni collegate.' },
            { tipo: 'utente', icona: '🗑', titolo: 'Account', descrizione: 'Elimina definitivamente account e tutti i dati collegati.' },
        ];

        const SEZIONI = [
            { chiave: 'lingua', icona: '🌍', titolo: 'Lingua', sottotitolo: 'Cambia la lingua dell\'applicazione / Change app language' },
            { chiave: 'backup', icona: '💾', titolo: 'Backup e Ripristino', sottotitolo: 'Esporta il tuo archivio o importa un backup da file' },
            { chiave: 'password', icona: '🔑', titolo: 'Cambia Password', sottotitolo: 'Aggiorna la password del tuo account' },
            { chiave: 'eliminazione', icona: '🗑', titolo: 'Eliminazione Dati', sottotitolo: 'Azioni irreversibili, richiedono la password' },
        ];

        return (
            <div className="impostazioni-page">
                <h2>{t("Impostazioni")}</h2>

                {userProfile && (
                    <div className="impostazioni-profile-card">
                        <div className="profile-card-left">
                            <div className="profile-avatar">👤</div>
                            <div className="profile-details">
                                <div className="profile-name">
                                    {userProfile.nome} {userProfile.cognome}
                                    {userProfile.is_vip ? (
                                        <span className="vip-badge-pill" title={t('Utente VIP')}>⭐ VIP</span>
                                    ) : (
                                        <span className="free-badge-pill" title={t('Account Standard')}>{t('Base')}</span>
                                    )}
                                </div>
                                <div className="profile-email">{userProfile.email}</div>
                            </div>
                        </div>
                    </div>
                )}

                <div className="acc-container">
                    {SEZIONI.map(s => (
                        <div key={s.chiave} className={`acc-item ${aperta === s.chiave ? 'open' : ''}`}>
                            <button
                                type="button"
                                className="acc-head"
                                onClick={() => toggleSezione(s.chiave)}
                                aria-expanded={aperta === s.chiave}>
                                <span className="acc-icon">{s.icona}</span>
                                <span className="acc-testi">
                                    <span className="acc-titolo">{t(s.titolo)}</span>
                                    <span className="acc-sottotitolo">{t(s.sottotitolo)}</span>
                                </span>
                                <span className="acc-freccia">{aperta === s.chiave ? '▴' : '▾'}</span>
                            </button>

                            {aperta === s.chiave && (
                                <div className="acc-body">
                                    {s.chiave === 'lingua' && (
                                        <>
                                            <p className="impostazioni-desc">
                                                {t('Seleziona la tua lingua preferita')}
                                            </p>
                                            <select 
                                                value={i18n.resolvedLanguage} 
                                                onChange={(e) => i18n.changeLanguage(e.target.value)}
                                                className="categorie-input"
                                                style={{ maxWidth: '300px', display: 'block', marginTop: '10px' }}
                                            >
                                                <option value="it">🇮🇹 Italiano</option>
                                                <option value="en">🇬🇧 English</option>
                                            </select>
                                        </>
                                    )}

                                    {s.chiave === 'backup' && (
                                        <>
                                            <p className="impostazioni-desc">
                                                {t('Esporta le tue transazioni in un file CSV (tutte o filtrate), o importa un backup da file XLSX/CSV.')}
                                            </p>

                                            <div className="backup-actions">
                                                <div className="backup-card">
                                                    <span className="backup-icon">📤</span>
                                                    <h4>{t('Esporta dati')}</h4>
                                                    <p>{t('Scarica un file CSV con tutte le transazioni, oppure seleziona filtri (tipo, categorie, portafogli, periodo).')}</p>
                                                    <button className="backup-btn backup-btn-export" onClick={apriExport}>
                                                        {t('Esporta CSV')}
                                                    </button>
                                                </div>

                                                <div className="backup-card">
                                                    <span className="backup-icon">📥</span>
                                                    <h4>{t('Importa backup')}</h4>
                                                    <p>{t('Carica un file XLSX o CSV. Verranno creati automaticamente portafogli, categorie e transazioni mancanti.')}</p>
                                                    <input type="file" ref={fileRef} onChange={handleImport}
                                                        accept=".xlsx,.xls,.csv" style={{ display: 'none' }} />
                                                    <button className="backup-btn backup-btn-import"
                                                        onClick={() => fileRef.current?.click()}
                                                        disabled={importing}>
                                                        {importing ? t('Importazione in corso...') : t('Carica file')}
                                                    </button>
                                                    <p style={{ fontSize: '0.85em', marginTop: 12, marginBottom: 6 }}>
                                                        {t('Non sai come compilare il file? Scarica un esempio:')}
                                                    </p>
                                                    <div style={{ display: 'flex', gap: 8, justifyContent: 'center', flexWrap: 'wrap' }}>
                                                        <button type="button" className="backup-btn" onClick={() => scaricaEsempio('csv')}>
                                                            {t('Esempio CSV')}
                                                        </button>
                                                        <button type="button" className="backup-btn" onClick={() => scaricaEsempio('xlsx')}>
                                                            {t('Esempio Excel')}
                                                        </button>
                                                    </div>
                                                </div>
                                            </div>

                                            {error && <div className="impostazioni-message error">{error}</div>}

                                            {result && (
                                                <div className="impostazioni-message success">
                                                    <strong>{t('Import completato!')}</strong>
                                                    <ul>
                                                        <li>{result.portafogli_creati} {t('portafogli creati')}</li>
                                                        <li>{result.categorie_create} {t('categorie create')}</li>
                                                        <li>{result.transazioni_importate} {t('transazioni importate')}</li>
                                                        <li>{result.totale_righe} {t('righe processate')}</li>
                                                    </ul>
                                                </div>
                                            )}
                                        </>
                                    )}

                                    {s.chiave === 'password' && (
                                        <>
                                            <p className="impostazioni-desc">
                                                {t('Aggiorna la password del tuo account.')}
                                            </p>
                                            <form onSubmit={cambiaPassword} className="password-form">
                                                <input type="password" placeholder={t("Password attuale")}
                                                    value={pwAttuale} onChange={e => setPwAttuale(e.target.value)} />
                                                <input type="password" placeholder={t("Nuova password (min 8 caratteri)")}
                                                    value={pwNuova} onChange={e => setPwNuova(e.target.value)} />
                                                <input type="password" placeholder={t("Conferma nuova password")}
                                                    value={pwConferma} onChange={e => setPwConferma(e.target.value)} />
                                                <button type="submit" className="backup-btn backup-btn-export">{t('Aggiorna Password')}</button>
                                            </form>
                                            {pwMsg && (
                                                <div className={`impostazioni-message ${pwOk ? 'success' : 'error'}`}>{pwMsg}</div>
                                            )}
                                        </>
                                    )}

                                    {s.chiave === 'eliminazione' && (
                                        <>
                                            <p className="impostazioni-desc">
                                                {t('Azioni irreversibili_desc')}
                                            </p>

                                            <div className="elim-actions">
                                                {azioniEliminazione.map(a => (
                                                    <div key={a.tipo} className={`elim-card ${a.tipo === 'utente' ? 'elim-card-danger' : ''}`}>
                                                        <span className="elim-icon">{a.icona}</span>
                                                        <h4>{t('Elimina')} {t(a.titolo)}</h4>
                                                        <p>{t(a.descrizione)}</p>
                                                        <button
                                                            className={`backup-btn elim-btn ${a.tipo === 'utente' ? 'elim-btn-danger' : ''}`}
                                                            onClick={() => a.tipo === 'transazioni' ? apriElimTrans() : apriModalElim(a.tipo)}>
                                                            {t('Elimina')} {t(a.titolo)}
                                                        </button>
                                                    </div>
                                                ))}
                                            </div>
                                        </>
                                    )}
                                </div>
                            )}
                        </div>
                    ))}
                </div>

            {/* Modal eliminazione semplice (portafogli/categorie/utente) */}
            {elimModal && (
                <div className="modal-overlay" onClick={chiudiModalElim}>
                    <div className="modal-content elim-modal" onClick={e => e.stopPropagation()}>
                        <h3>{elimModal.titolo ? t(elimModal.titolo) : ''}</h3>
                        <p className="elim-modal-desc">{elimModal.descrizione ? t(elimModal.descrizione) : ''}</p>
                        <input
                            type="password"
                            className="elim-password-input"
                            placeholder={t("Inserisci la password")}
                            value={elimPw}
                            onChange={e => setElimPw(e.target.value)}
                            disabled={elimBusy}
                        />
                        {elimMsg && <div className={`impostazioni-message ${elimOk ? 'success' : 'error'}`}>{elimMsg}</div>}
                        <div className="modal-actions">
                            <button className="modal-btn modal-btn-cancel" onClick={chiudiModalElim} disabled={elimBusy}>{t("Annulla")}</button>
                            <button className="modal-btn modal-btn-danger" onClick={confermaEliminazione} disabled={elimBusy}>
                                {elimBusy ? t('Eliminazione...') : t('Conferma eliminazione')}
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Modal eliminazione transazioni smart */}
            {elimTransOpen && (
                <div className="modal-overlay" onClick={() => !elimTransBusy && setElimTransOpen(false)}>
                    <div className="modal-content elim-modal elim-modal-wide" onClick={e => e.stopPropagation()}>
                        <h3>{t('Elimina transazioni')}</h3>
                        <p className="elim-modal-desc">
                            {t('Scegli se eliminare tutte le transazioni o solo quelle che corrispondono ai filtri selezionati.')}
                        </p>
                        <FiltriTransazioni
                            mode={elimTransMode} setMode={setElimTransMode}
                            tipi={elimTransTipi} setTipi={setElimTransTipi}
                            categorieDisponibili={categorie} categorie={elimTransCategorie} setCategorie={setElimTransCategorie}
                            portafogliDisponibili={portafogli} portafogli={elimTransPortafogli} setPortafogli={setElimTransPortafogli}
                            dal={elimTransDal} setDal={setElimTransDal}
                            al={elimTransAl} setAl={setElimTransAl}
                        />
                        <input
                            type="password"
                            className="elim-password-input"
                            placeholder={t("Inserisci la password per confermare")}
                            value={elimTransPw}
                            onChange={e => setElimTransPw(e.target.value)}
                            disabled={elimTransBusy}
                        />
                        {elimTransMsg && <div className={`impostazioni-message ${elimTransOk ? 'success' : 'error'}`}>{elimTransMsg}</div>}
                        <div className="modal-actions">
                            <button className="modal-btn modal-btn-cancel" onClick={() => setElimTransOpen(false)} disabled={elimTransBusy}>{t("Annulla")}</button>
                            <button className="modal-btn modal-btn-danger" onClick={confermaElimTrans} disabled={elimTransBusy}>
                                {elimTransBusy ? t('Eliminazione...') : t('Conferma eliminazione')}
                            </button>
                        </div>
                    </div>
                </div>
            )}

            {/* Modal export smart */}
            {exportOpen && (
                <div className="modal-overlay" onClick={() => !exportBusy && setExportOpen(false)}>
                    <div className="modal-content elim-modal elim-modal-wide" onClick={e => e.stopPropagation()}>
                        <h3>{t('Esporta transazioni')}</h3>
                        <p className="elim-modal-desc">
                            {t('Scegli se esportare tutte le transazioni o solo quelle che corrispondono ai filtri selezionati.')}
                        </p>
                        <FiltriTransazioni
                            mode={exportMode} setMode={setExportMode}
                            tipi={exportTipi} setTipi={setExportTipi}
                            categorieDisponibili={categorie} categorie={exportCategorie} setCategorie={setExportCategorie}
                            portafogliDisponibili={portafogli} portafogli={exportPortafogli} setPortafogli={setExportPortafogli}
                            dal={exportDal} setDal={setExportDal}
                            al={exportAl} setAl={setExportAl}
                        />
                        <div className="modal-actions">
                            <button className="modal-btn modal-btn-cancel" onClick={() => setExportOpen(false)} disabled={exportBusy}>{t("Annulla")}</button>
                            <button className="modal-btn modal-btn-primary" onClick={eseguiExport} disabled={exportBusy}>
                                {exportBusy ? t('Esportazione...') : t('Scarica CSV')}
                            </button>
                        </div>
                    </div>
                </div>
            )}
        </div>
    );
};

export default Impostazioni;
