type Finding = Record<string, any>;

function Value({ value }: { value: any }) {
  if (value == null || value === '') return <span>Not available</span>;
  if (Array.isArray(value))
    return value.length ? (
      <ul>
        {value.map((v, i) => (
          <li key={i}>
            <Value value={v} />
          </li>
        ))}
      </ul>
    ) : (
      <span>None recorded</span>
    );
  if (typeof value === 'object')
    return (
      <dl>
        {Object.entries(value).map(([k, v]) => (
          <div key={k}>
            <dt>{k.replaceAll('_', ' ')}</dt>
            <dd>
              <Value value={v} />
            </dd>
          </div>
        ))}
      </dl>
    );
  return <span>{String(value)}</span>;
}

export default function AgentOutput({ value }: { value: Finding }) {
  if (Array.isArray(value.risks) && value.risks.some((r: any) => r && typeof r === 'object' && 'severity' in r)) {
    const risks: Finding[] = value.risks.filter((r: any) => r && typeof r === 'object');
    return (
      <div className="agent-output">
        <div className="table-scroll risk-matrix">
          <table>
            <caption>Risk matrix by likelihood and impact</caption>
            <thead>
              <tr>
                <th>Likelihood</th>
                {[1, 2, 3, 4, 5].map((n) => (
                  <th key={n}>Impact {n}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[5, 4, 3, 2, 1].map((l) => (
                <tr key={l}>
                  <th>{l}</th>
                  {[1, 2, 3, 4, 5].map((i) => {
                    const count = risks.filter((r) => r.likelihood === l && r.impact === i).length;
                    return (
                      <td key={i} className={count ? 'risk-occupied' : ''}>
                        {count || '—'}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {risks.map((r, i) => (
          <div className="risk-row" key={i}>
            <span className="risk-score">{r.severity}/25</span>
            <div>
              <b>{r.risk}</b>
              <p>
                {r.category} · Likelihood {r.likelihood}/5 · Impact {r.impact}/5
              </p>
              <small>Mitigation · {r.mitigation || 'Review with the business owner.'}</small>
            </div>
          </div>
        ))}
      </div>
    );
  }
  if (Array.isArray(value.competitors)) {
    const competitors: Finding[] = value.competitors.filter((v: any) => v && typeof v === 'object');
    return (
      <div className="agent-output">
        {competitors.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Alternative</th>
                  <th>Offering &amp; Positioning</th>
                  <th>Pricing / GTM</th>
                  <th>Strengths</th>
                  <th>Weaknesses</th>
                  <th>Evidence</th>
                </tr>
              </thead>
              <tbody>
                {competitors.map((c, i) => (
                  <tr key={i}>
                    <td>
                      <b>{c.name || c.type || 'Alternative'}</b>
                      <small>{[c.category, c.type].filter(Boolean).join(' · ')}</small>
                      {c.geographic_presence && <small>{c.geographic_presence}</small>}
                    </td>
                    <td>
                      <Value value={c.main_offering || c.positioning || 'Not specified'} />
                    </td>
                    <td>
                      <Value value={c.pricing || 'Unavailable'} />
                      {c.distribution_gtm && <small>{c.distribution_gtm}</small>}
                    </td>
                    <td>
                      <Value value={c.strengths} />
                    </td>
                    <td>
                      <Value value={c.weaknesses} />
                    </td>
                    <td>
                      <Value value={c.evidence} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="subtle-note">Competitor discovery was inconclusive; no named competitors met evidence criteria.</p>
        )}
        {Object.entries(value)
          .filter(([k]) => k !== 'competitors')
          .map(([k, v]) => (
            <div className="output-field" key={k}>
              <b>{k.replaceAll('_', ' ')}</b>
              <Value value={v} />
            </div>
          ))}
      </div>
    );
  }
  return (
    <div className="agent-output">
      {Object.entries(value).map(([k, v]) => {
        if (k === 'calculation' && v && typeof v === 'object') {
          return (
            <div className="output-field" key={k}>
              <b>Deterministic financial schedule</b>
              <span>
                Status: {String((v as Finding).status || 'available')} — full capital breakdown, scenarios, cash runway,
                and 6-variable sensitivity matrix are displayed in the <b>Finance &amp; Runway</b> section above.
              </span>
            </div>
          );
        }
        if (k === 'market_sizing' && v && typeof v === 'object') {
          return (
            <div className="output-field" key={k}>
              <b>Market sizing calculation</b>
              <span>
                Status: {String((v as Finding).status || 'available')} — full TAM / SAM / SOM breakdown and references
                are displayed in the <b>Market Sizing</b> section above.
              </span>
            </div>
          );
        }
        if (k === 'sources' && Array.isArray(v)) {
          return (
            <div className="output-field" key={k}>
              <b>sources ({v.length})</b>
              {v.length ? (
                <ul>
                  {v.map((s: any, idx: number) => {
                    const url = typeof s?.url === 'string' && /^https?:\/\//i.test(s.url) ? s.url : '';
                    return (
                      <li key={idx}>
                        {url ? (
                          <a href={url} target="_blank" rel="noreferrer">{s.title || s.source_domain || url}</a>
                        ) : (
                          <span>{s?.title || 'Source URL unavailable'}</span>
                        )}
                        {s?.source_domain ? <small> · {s.source_domain}</small> : null}
                      </li>
                    );
                  })}
                </ul>
              ) : (
                <span>No live sources retrieved (demo hypothesis or research unavailable).</span>
              )}
            </div>
          );
        }
        return (
          <div className="output-field" key={k}>
            {typeof v === 'object' && v !== null && !Array.isArray(v) ? (
              <details>
                <summary>{k.replaceAll('_', ' ')}</summary>
                <Value value={v} />
              </details>
            ) : (
              <>
                <b>{k.replaceAll('_', ' ')}</b>
                <Value value={v} />
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}
