import { useEffect, useState } from 'react';

type Data = Record<string, any>;
const fields: [string, string, number?][] = [
  ['population', 'Potential customers in the segment'],
  ['serviceable_percent', 'Serviceable share of TAM (%)', 100],
  ['obtainable_percent', 'Obtainable share of SAM (%)', 100],
  ['annual_spend_inr', 'Annual spend per customer (INR)'],
];
const labels: Record<string, string> = {
  population: 'Population',
  serviceable_percent: 'Serviceable share',
  obtainable_percent: 'Obtainable share',
  annual_spend_inr: 'Annual spend',
};

export function validateMarketSizing(value: Data | null | undefined): string {
  if (!value) return '';
  const checks: [string, string, number][] = [
    ['population', 'Potential customers', 1_000_000_000_000],
    ['serviceable_percent', 'Serviceable share (%)', 100],
    ['obtainable_percent', 'Obtainable share (%)', 100],
    ['annual_spend_inr', 'Annual spend per customer (INR)', 1_000_000_000],
  ];
  for (const [key, label, max] of checks) {
    const raw = value[key];
    if (raw === null || raw === undefined || raw === '') continue;
    const num = Number(raw);
    if (!Number.isFinite(num) || num < 0 || num > max) {
      return `Market sizing: ${label} must be between 0 and ${max.toLocaleString('en-IN')}.`;
    }
  }
  const refs = Array.isArray(value.references) ? value.references : [];
  for (let i = 0; i < refs.length; i++) {
    const r = refs[i] || {};
    if (String(r.title || '').trim().length < 2) {
      return `Market sizing reference #${i + 1}: enter a title of at least 2 characters, or remove the reference.`;
    }
    const url = String(r.url || '').trim();
    if (url && !/^https?:\/\/[^/\s]+/i.test(url)) {
      return `Market sizing reference #${i + 1}: URL must start with http:// or https://.`;
    }
    const observed = String(r.observed_on || '').trim();
    if (observed && !/^\d{4}-\d{2}-\d{2}$/.test(observed)) {
      return `Market sizing reference #${i + 1}: observed date must use YYYY-MM-DD.`;
    }
  }
  return '';
}

export function MarketSizingFields({
  value,
  onChange,
  sources = [],
  openSignal = 0,
}: {
  value: Data | null | undefined;
  onChange: (v: Data | null) => void;
  sources?: Data[];
  openSignal?: number;
}) {
  const [open, setOpen] = useState(!!value);
  useEffect(() => {
    if (openSignal > 0) setOpen(true);
  }, [openSignal]);
  const v = value || {};
  function update(key: string, item: any) {
    onChange({ ...v, [key]: item });
  }
  function reference(i: number, key: string, item: string) {
    update(
      'references',
      (v.references || []).map((r: Data, n: number) => (n === i ? { ...r, [key]: item } : r)),
    );
  }
  return (
    <details className="market-editor wide" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>
        Market sizing assumptions <small>Optional</small>
      </summary>
      <p>Enter your estimates and their basis. Unknown values can remain blank.</p>
      <div className="form-grid">
        {([
          ['segment', 'Customer segment'],
          ['geography', 'Market geography'],
        ] as const).map(([k, l]) => (
          <label key={k}>
            {l}
            <input value={v[k] || ''} onChange={(e) => update(k, e.target.value)} />
          </label>
        ))}
        {fields.map(([k, l, max]) => (
          <label key={k}>
            {l}
            <input
              type="number"
              min="0"
              max={max}
              step="any"
              value={v[k] ?? ''}
              onChange={(e) => update(k, e.target.value === '' ? null : Number(e.target.value))}
            />
          </label>
        ))}
        {([
          ['methodology', 'Sizing methodology and assumptions'],
          ['demand_evidence', 'Demand evidence or validation plan'],
          ['entry_constraints', 'Regional opportunities and entry constraints'],
        ] as const).map(([k, l]) => (
          <label className="wide" key={k}>
            {l}
            <textarea rows={2} value={v[k] || ''} onChange={(e) => update(k, e.target.value)} />
          </label>
        ))}
        {sources.length > 0 && (v.references || []).length < 20 && (
          <label className="wide">
            Add a retrieved candidate as a reference
            <select
              value=""
              onChange={(e) => {
                const source = sources[Number(e.target.value)];
                if (source) {
                  update('references', [
                    ...(v.references || []),
                    {
                      field: 'population',
                      title: source.title || 'Retrieved source',
                      url: source.url || '',
                      observed_on: (source.retrieved_at || '').slice(0, 10),
                      note: 'Candidate only. Verify the numeric claim and select the input it supports.',
                    },
                  ]);
                }
              }}
            >
              <option value="" disabled>
                Select a source to review
              </option>
              {sources.map((source, i) => (
                <option key={i} value={i}>
                  {source.title || source.url}
                </option>
              ))}
            </select>
          </label>
        )}
        {(v.references || []).map((r: Data, i: number) => (
          <div className="reference-editor wide" key={i}>
            <label>
              Input supported
              <select value={r.field} onChange={(e) => reference(i, 'field', e.target.value)}>
                {Object.entries(labels).map(([k, l]) => (
                  <option key={k} value={k}>
                    {l}
                  </option>
                ))}
              </select>
            </label>
            {([
              ['title', 'Reference title'],
              ['url', 'Reference URL (optional)'],
              ['observed_on', 'Observed date (optional)'],
              ['note', 'What this reference supports'],
            ] as const).map(([k, l]) => (
              <label key={k}>
                {l}
                <input
                  type={k === 'observed_on' ? 'date' : k === 'url' ? 'url' : 'text'}
                  required={k === 'title'}
                  minLength={k === 'title' ? 2 : undefined}
                  value={r[k] || ''}
                  onChange={(e) => reference(i, k, e.target.value)}
                />
              </label>
            ))}
            <button
              type="button"
              className="outline"
              onClick={() =>
                update(
                  'references',
                  v.references.filter((_: Data, n: number) => n !== i),
                )
              }
            >
              Remove reference
            </button>
          </div>
        ))}
        <div className="wide">
          <button
            type="button"
            className="outline"
            onClick={() =>
              update('references', [
                ...(v.references || []),
                { field: 'population', title: '', url: '', observed_on: '', note: '' },
              ])
            }
            disabled={(v.references || []).length >= 20}
          >
            Add reference
          </button>{' '}
          {value && (
            <button
              type="button"
              className="outline"
              onClick={() => {
                onChange(null);
                setOpen(false);
              }}
            >
              Clear sizing inputs
            </button>
          )}
        </div>
      </div>
    </details>
  );
}

export function MarketSizingPanel({ sizing, sample }: { sizing: Data | undefined; sample: boolean }) {
  const money = (v: number) =>
    new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 2 }).format(v);
  return (
    <section className="panel market-sizing-panel">
      <div className="panel-head">
        <div>
          <div className="eyebrow muted">MARKET OPPORTUNITY · {sample ? 'DEMO HYPOTHESIS' : 'CALCULATED FROM ASSUMPTIONS'}</div>
          <h3>Market sizing</h3>
          <p>{sample ? 'Illustrative demo assumptions' : 'User-entered assumptions'} · annual revenue opportunity in INR</p>
        </div>
      </div>
      {!sizing || sizing.status !== 'complete' ? (
        <p className="subtle-note">
          Sizing is incomplete. Add{' '}
          {sizing?.missing_inputs?.map((x: string) => x.replaceAll('_', ' ')).join(', ') || 'market sizing assumptions'}{' '}
          in the scenario editor to calculate an estimate.
        </p>
      ) : (
        <>
          <div className="sizing-values">
            {([
              ['TAM', 'tam_inr'],
              ['SAM', 'sam_inr'],
              ['SOM', 'som_inr'],
            ] as const).map(([label, key]) => (
              <div key={key}>
                <small>{label}</small>
                <b>{money(sizing.values[key])}</b>
              </div>
            ))}
          </div>
          <p>
            <b>{sizing.inputs.segment}</b> · {sizing.inputs.geography}
          </p>
          <p>{sizing.inputs.methodology}</p>
          {sizing.inputs.demand_evidence && (
            <p>
              <b>Demand evidence</b> · {sizing.inputs.demand_evidence}
            </p>
          )}
          {sizing.inputs.entry_constraints && (
            <p>
              <b>Entry considerations</b> · {sizing.inputs.entry_constraints}
            </p>
          )}
          <details className="calculation-notes">
            <summary>Methodology and references</summary>
            <p>{Object.values(sizing.formulas || {}).join(' · ')}</p>
            <p>{sizing.limitations}</p>
            <p>{sizing.provenance}</p>
            <p>
              Population {sizing.inputs.population} · Serviceable {sizing.inputs.serviceable_percent}% · Obtainable{' '}
              {sizing.inputs.obtainable_percent}% · Annual spend {money(sizing.inputs.annual_spend_inr)}
            </p>
            {(sizing.references || []).map((r: Data, i: number) => (
              <p key={i}>
                {labels[r.field]} · {r.title} · {r.observed_on || 'Date not supplied'}{' '}
                {r.url && /^https?:\/\//i.test(r.url) && (
                  <a href={r.url} target="_blank" rel="noreferrer">
                    View reference
                  </a>
                )}{' '}
                · {r.note}
              </p>
            ))}
            {!!sizing.inputs_without_references?.length && (
              <p>
                Inputs without references · {sizing.inputs_without_references.map((k: string) => labels[k]).join(', ')}
              </p>
            )}
            {(sizing.reference_matches || []).map((r: Data, i: number) => (
              <p key={i}>
                {labels[r.field]} · {r.status}
              </p>
            ))}
            {!(sizing.references || []).length && (
              <p>No references supplied. Validate inputs before relying on the estimate.</p>
            )}
          </details>
        </>
      )}
    </section>
  );
}
