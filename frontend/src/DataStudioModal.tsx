import { ChangeEvent, useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Download, FileSpreadsheet, RotateCcw, Upload, X } from 'lucide-react';
import { ApiFn, DataBadge, apiUrl, fmtDate } from './uiUtils';

type AnyObj = Record<string, any>;

const CATEGORY_LABELS: Record<string, string> = {
  prices: 'Price Observations (Channel-Separated)',
  competitors: 'Competitors & Market Entities',
  products: 'Products / Menu Items',
  signals: 'Market Signals & News',
  search_interest: 'Relative Search Interest (0-100)',
  performance: 'Performance KPIs',
  revenue: 'Revenue Actuals',
};

const DOC_EXTS = new Set(['.pdf', '.docx', '.txt', '.md', '.json', '.png', '.jpg', '.jpeg']);

function fileExt(name: string): string {
  const dot = name.lastIndexOf('.');
  return dot >= 0 ? name.slice(dot).toLowerCase() : '';
}

function fileToBase64(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const res = String(reader.result || '');
      const comma = res.indexOf(',');
      resolve(comma >= 0 ? res.slice(comma + 1) : res);
    };
    reader.onerror = () => reject(new Error('Could not read file.'));
    reader.readAsDataURL(file);
  });
}

export default function DataStudioModal({
  api,
  businesses,
  defaultBusinessId,
  defaultCategory = 'prices',
  onClose,
  onImported,
}: {
  api: ApiFn;
  businesses: AnyObj[];
  defaultBusinessId: number | null;
  defaultCategory?: string;
  onClose: () => void;
  onImported: () => void;
}) {
  const [businessId, setBusinessId] = useState<number>(defaultBusinessId || businesses[0]?.id || 0);
  const [category, setCategory] = useState<string>(defaultCategory);
  const [filename, setFilename] = useState('');
  const [base64, setBase64] = useState('');
  const [sheetName, setSheetName] = useState<string | undefined>(undefined);
  const [preview, setPreview] = useState<AnyObj | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [dataClass, setDataClass] = useState<'imported' | 'observed' | 'user_supplied' | 'demo'>('imported');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [docFile, setDocFile] = useState<{ name: string; b64: string; ext: string } | null>(null);
  const [batches, setBatches] = useState<AnyObj[]>([]);
  const [tab, setTab] = useState<'upload' | 'history'>('upload');

  async function loadBatches() {
    try {
      const rows = await api('/api/data-studio/batches').then((r) => r.json());
      setBatches(rows);
    } catch {
      setBatches([]);
    }
  }

  useEffect(() => {
    loadBatches();
  }, []);

  async function runPreview(fname: string, b64: string, targetCat: string, sName?: string, customMap?: Record<string, string>) {
    setBusy(true);
    setError('');
    try {
      const data = await api('/api/data-studio/preview', {
        method: 'POST',
        body: JSON.stringify({
          business_id: businessId,
          target_category: targetCat,
          filename: fname,
          content_base64: b64,
          sheet_name: sName,
          column_mapping: customMap && Object.keys(customMap).length ? customMap : undefined,
        }),
      }).then((r) => r.json());
      setPreview(data);
      setMapping(data.suggested_mapping || {});
      setSheetName(data.selected_sheet);
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Preview failed.');
      setPreview(null);
    } finally {
      setBusy(false);
    }
  }

  async function handleFileChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const ext = fileExt(file.name);
    if (DOC_EXTS.has(ext)) {
      if (file.size > 8 * 1024 * 1024) {
        setError('Document exceeds the 8 MB limit.');
        return;
      }
      try {
        const b64 = await fileToBase64(file);
        setDocFile({ name: file.name, b64, ext });
        setFilename('');
        setBase64('');
        setPreview(null);
        setError('');
        setNotice('');
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Could not read selected document.');
      }
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      setError('File exceeds the 5 MB limit.');
      return;
    }
    try {
      const b64 = await fileToBase64(file);
      setDocFile(null);
      setFilename(file.name);
      setBase64(b64);
      setNotice('');
      await runPreview(file.name, b64, category);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not read selected file.');
    }
  }

  async function handleSaveDocumentAsset() {
    if (!docFile || !businessId) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const res = await api('/api/ops/assets', {
        method: 'POST',
        body: JSON.stringify({
          business_id: businessId,
          asset_type: 'document',
          title: docFile.name.replace(/\.[^.]+$/, '') || docFile.name,
          description: `Uploaded via Data Studio for AI document analysis (${docFile.ext})`,
          filename: docFile.name,
          content_base64: docFile.b64,
        }),
      }).then((r) => r.json());
      setNotice(`Saved '${docFile.name}' to Business Assets. ${res.extract_note || ''} Open Chat and click '+' to analyze this document with live Gemini.`);
      setDocFile(null);
      onImported();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not save document.');
    } finally {
      setBusy(false);
    }
  }

  async function handleCommit() {
    if (!preview || !base64) return;
    setBusy(true);
    setError('');
    try {
      const res = await api('/api/data-studio/commit', {
        method: 'POST',
        body: JSON.stringify({
          business_id: businessId,
          target_category: category,
          filename,
          content_base64: base64,
          sheet_name: sheetName,
          column_mapping: mapping,
          data_class: dataClass,
          confirm: true,
        }),
      }).then((r) => r.json());
      setNotice(`Imported ${res.imported_count} valid ${res.target_category} row(s) (batch #${res.batch_id}). ${res.error_count} invalid & ${res.duplicate_count} duplicate skipped.`);
      setPreview(null);
      setFilename('');
      setBase64('');
      await loadBatches();
      onImported();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Import commit failed.');
    } finally {
      setBusy(false);
    }
  }

  async function handleRollback(batchId: number) {
    setError('');
    try {
      const res = await api(`/api/data-studio/batches/${batchId}/rollback`, { method: 'POST' }).then((r) => r.json());
      setNotice(`Rolled back batch #${batchId}: removed ${res.deleted_count} imported record(s).`);
      await loadBatches();
      onImported();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Rollback failed.');
    }
  }

  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <section className="modal" style={{ width: 'min(880px, 100%)' }} role="dialog" aria-modal="true" aria-label="Data Studio Import">
        <div className="modal-head">
          <div>
            <div className="eyebrow muted">DATA STUDIO</div>
            <h2 style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <FileSpreadsheet size={18} /> Safe CSV & Excel (.xlsx) Import
            </h2>
          </div>
          <button type="button" className="icon-button" aria-label="Close Data Studio" onClick={onClose}><X size={16} /></button>
        </div>

        <div className="sw-tabs">
          <button type="button" className={`sw-tab ${tab === 'upload' ? 'active' : ''}`} onClick={() => setTab('upload')}><Upload size={13} /> Import dataset</button>
          <button type="button" className={`sw-tab ${tab === 'history' ? 'active' : ''}`} onClick={() => setTab('history')}>Import history ({batches.length})</button>
        </div>

        {error && <div className="alert" role="alert"><span>{error}</span><button type="button" onClick={() => setError('')}>×</button></div>}
        {notice && <div className="sw-notice-ok"><span><CheckCircle2 size={14} style={{ verticalAlign: 'middle' }} /> {notice}</span><button type="button" className="link-button" onClick={() => setNotice('')}>Dismiss</button></div>}

        {tab === 'history' ? (
          batches.length === 0 ? (
            <p className="subtle-note">No datasets imported yet.</p>
          ) : (
            <div className="table-scroll">
              <table>
                <thead><tr><th>Batch</th><th>File</th><th>Category</th><th>Valid / Err / Dup</th><th>Status</th><th>Date</th><th>Actions</th></tr></thead>
                <tbody>
                  {batches.map((b) => (
                    <tr key={b.id}>
                      <td>#{b.id}</td>
                      <td><b>{b.filename}</b>{b.sheet_name ? <small style={{ display: 'block', color: '#707882' }}>{b.sheet_name}</small> : null}</td>
                      <td>{b.target_category}</td>
                      <td>{b.valid_count} / {b.error_count} / {b.duplicate_count}</td>
                      <td><DataBadge label={b.status} variant={b.status === 'committed' ? 'observed' : 'demo'} /></td>
                      <td>{fmtDate(b.created_at)}</td>
                      <td style={{ display: 'flex', gap: 6 }}>
                        <a className="outline" href={apiUrl(`/api/data-studio/batches/${b.id}/download`)} target="_blank" rel="noopener noreferrer" style={{ textDecoration: 'none', padding: '4px 8px', fontSize: 11 }}><Download size={12} /></a>
                        {b.status === 'committed' && (
                          <button type="button" className="outline" style={{ padding: '4px 8px', fontSize: 11 }} onClick={() => handleRollback(b.id)}>
                            <RotateCcw size={12} /> Rollback
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : (
          <div style={{ display: 'grid', gap: 12 }}>
            <div className="sw-form-grid">
              <label>
                Target business
                <select className="sw-select" value={businessId} onChange={(e) => setBusinessId(Number(e.target.value))}>
                  {businesses.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                </select>
              </label>
              <label>
                Data category
                <select
                  className="sw-select"
                  value={category}
                  onChange={(e) => {
                    const next = e.target.value;
                    setCategory(next);
                    if (base64 && filename) runPreview(filename, base64, next);
                  }}
                >
                  {Object.entries(CATEGORY_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                </select>
              </label>
              <label>
                Provenance / data class
                <select className="sw-select" value={dataClass} onChange={(e) => setDataClass(e.target.value as any)}>
                  <option value="imported">Imported dataset</option>
                  <option value="observed">Observed market data</option>
                  <option value="user_supplied">User supplied</option>
                  <option value="demo">DEMO / Illustrative</option>
                </select>
              </label>
              <label>
                Upload spreadsheet (.csv/.xlsx) or document (.pdf/.docx/.txt/.md/.json/image)
                <input type="file" accept=".csv,.xlsx,.pdf,.docx,.txt,.md,.json,.png,.jpg,.jpeg" className="sw-input" onChange={handleFileChange} disabled={!businessId || busy} />
              </label>
            </div>

            {docFile && (
              <div className="panel" style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 12, borderColor: '#d0d7de', background: '#f8fafb' }}>
                <div style={{ maxWidth: 560 }}>
                  <strong>Document detected: {docFile.name}</strong>
                  <p className="subtle-note" style={{ margin: '4px 0 0' }}>
                    Spreadsheets (<code>.csv</code>, <code>.xlsx</code>) import rows directly into Market Watch tables.
                    Unstructured documents (<code>.docx</code>, <code>.pdf</code>, <code>.txt</code>, <code>.md</code>, <code>.json</code>, images) are saved to your business Assets with automatic text extraction and analyzed directly inside <b>AI Chat</b>.
                  </p>
                </div>
                <button type="button" className="accent-btn" disabled={busy} onClick={handleSaveDocumentAsset}>
                  Save Document for AI Analysis
                </button>
              </div>
            )}

            <div style={{ fontSize: 11.5, color: '#616a74' }}>
              Safety: Formulas and macros are ignored. Cells are parsed strictly as untrusted data. Invalid rows are reported transparently — never silently discarded.
            </div>

            {busy && <div className="panel">Validating dataset…</div>}

            {preview && (
              <>
                <div className="sw-kpi-grid">
                  <div className="sw-kpi-card"><small>Total rows</small><strong>{preview.total_rows}</strong><span>{preview.filename}</span></div>
                  <div className="sw-kpi-card"><small>Valid rows</small><strong style={{ color: '#1f7452' }}>{preview.valid_count}</strong><span>Ready to import</span></div>
                  <div className="sw-kpi-card"><small>Validation errors</small><strong style={{ color: preview.error_count ? '#a32c2c' : '#161a1d' }}>{preview.error_count}</strong><span>Flagged below</span></div>
                  <div className="sw-kpi-card"><small>Duplicates skipped</small><strong>{preview.duplicate_count}</strong><span>Preserves distinct dates/channels</span></div>
                </div>

                {preview.sheets?.length > 1 && (
                  <label style={{ fontSize: 12, fontWeight: 600 }}>
                    Worksheet:{' '}
                    <select className="sw-select" value={sheetName} onChange={(e) => { setSheetName(e.target.value); runPreview(filename, base64, category, e.target.value); }}>
                      {preview.sheets.map((s: string) => <option key={s} value={s}>{s}</option>)}
                    </select>
                  </label>
                )}

                <div className="panel">
                  <div className="panel-head">
                    <h3>Column mapping</h3>
                    <button type="button" className="outline" onClick={() => runPreview(filename, base64, category, sheetName, mapping)}>Re-validate mapping</button>
                  </div>
                  <div className="sw-form-grid" style={{ marginTop: 10 }}>
                    {(preview.available_fields || []).map((field: string) => {
                      const isReq = (preview.required_fields || []).includes(field);
                      return (
                        <label key={field}>
                          {field.replace(/_/g, ' ')} {isReq ? '*' : ''}
                          <select
                            className="sw-select"
                            value={mapping[field] || ''}
                            onChange={(e) => setMapping((m) => ({ ...m, [field]: e.target.value }))}
                          >
                            <option value="">— unmapped —</option>
                            {(preview.headers || []).map((h: string) => (
                              <option key={h} value={h}>{h} ({preview.column_types?.[h] || 'text'})</option>
                            ))}
                          </select>
                        </label>
                      );
                    })}
                  </div>
                </div>

                {preview.issues?.length > 0 && (
                  <div className="panel" style={{ maxHeight: 160, overflow: 'auto' }}>
                    <h3 style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 6 }}><AlertTriangle size={14} color="#a66800" /> Validation & duplicate notes ({preview.issues.length})</h3>
                    {preview.issues.slice(0, 20).map((iss: AnyObj, idx: number) => (
                      <div key={idx} style={{ fontSize: 11.5, padding: '3px 0', color: iss.severity === 'error' ? '#a32c2c' : '#705000' }}>
                        <b>Row {iss.row}:</b> {iss.message}
                      </div>
                    ))}
                  </div>
                )}

                {preview.preview_rows?.length > 0 && (
                  <div className="panel table-panel">
                    <div className="table-scroll">
                      <table>
                        <thead><tr>{preview.headers.map((h: string) => <th key={h}>{h}</th>)}</tr></thead>
                        <tbody>
                          {preview.preview_rows.slice(0, 5).map((r: AnyObj, idx: number) => (
                            <tr key={idx}>{preview.headers.map((h: string) => <td key={h}>{r[h] || '—'}</td>)}</tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
                  <button type="button" className="outline" onClick={onClose}>Cancel</button>
                  <button type="button" className="primary" disabled={busy || preview.valid_count === 0} onClick={handleCommit}>
                    Confirm & import {preview.valid_count} row(s)
                  </button>
                </div>
              </>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
