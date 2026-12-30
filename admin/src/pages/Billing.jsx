import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  PageHeader,
  Section,
  Stat,
  Badge,
  Loading,
  ErrorState,
} from '../components/ui.jsx';

const SUMMARY_API = '/api/billing/summary';
const COSTS_API = '/api/billing/costs';
const CURRENCIES = ['EUR', 'USD', 'GBP'];

const REASONS = {
  stripe_key_not_set: 'Stripe key is not set on the server.',
  stripe_unreachable: 'Stripe did not answer.',
  stripe_bad_response: 'Stripe returned an unexpected reply.',
};

function reasonText(reason) {
  const text = String(reason || '');
  const http = text.match(/^stripe_http_(\d+)$/);
  if (http) return `Stripe answered HTTP ${http[1]}.`;
  return REASONS[text] || 'Stripe data is not available.';
}

function fmtMoney(value, currency) {
  if (value === null || value === undefined || value === '') return 'not set';
  const n = Number(value);
  if (!Number.isFinite(n)) return 'not set';
  const code = String(currency || 'EUR').toUpperCase();
  try {
    return new Intl.NumberFormat('en-GB', {
      style: 'currency',
      currency: code,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(n);
  } catch {
    return `${n.toFixed(2)} ${code}`;
  }
}

function fmtCount(value) {
  if (value === null || value === undefined) return '-';
  const n = Number(value);
  return Number.isFinite(n) ? n.toLocaleString('en-GB') : '-';
}

function fmtTime(value) {
  if (!value) return '';
  const text = String(value);
  const d = new Date(text);
  if (Number.isNaN(d.getTime())) return text;
  return d.toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
}

function SalesCard({ data, test = false }) {
  const blocks = Array.isArray(data?.by_currency) ? data.by_currency : [];
  const key = data?.key || {};
  return (
    <div className={`billing-sales-card${test ? ' billing-sales-test' : ''}`}>
      <div className="billing-sales-head">
        <div className="billing-sales-title">
          {test ? 'Test sales' : 'Live sales'}
          {test && <Badge tone="warn">Test data</Badge>}
        </div>
        <Badge tone={data?.available ? 'ok' : 'neutral'}>{data?.available ? 'connected' : 'not set'}</Badge>
      </div>
      <div className="billing-keyline">{key.present ? `Key ${key.masked}` : `${key.name || 'Stripe key'} not set`}</div>
      {!data?.available && <p className="billing-reason">{reasonText(data?.reason)}</p>}
      {data?.available && blocks.length === 0 && (
        <p className="billing-reason">No {test ? 'test ' : ''}payments this month.</p>
      )}
      {data?.available && blocks.map((block) => (
        <div key={block.currency} className="billing-sales-figures">
          <Stat
            label="Sales"
            value={fmtMoney(block.gross, block.currency)}
            sub={`Projected ${fmtMoney(block.projected?.gross, block.currency)}`}
          />
          <Stat
            label="Stripe fees"
            value={fmtMoney(block.fees, block.currency)}
            sub={`Projected ${fmtMoney(block.projected?.fees, block.currency)}`}
          />
          <Stat
            label="Net"
            value={fmtMoney(block.net, block.currency)}
            sub={`Projected ${fmtMoney(block.projected?.net, block.currency)}`}
          />
          <Stat
            label="Payments"
            value={fmtCount(block.count)}
            sub={`Projected ${fmtCount(block.projected?.count)}`}
          />
        </div>
      ))}
    </div>
  );
}

function fmtRate(value) {
  const n = Number(value);
  if (!Number.isFinite(n)) return '-';
  return `$${n.toFixed(n !== 0 && Math.abs(n) < 0.01 ? 4 : 2)}`;
}

function usageText(id, m = {}) {
  if (id === 'cerebras') {
    return `${fmtCount(m.calls || 0)} calls · ${fmtCount(m.prompt_tokens || 0)} in / ${fmtCount(m.completion_tokens || 0)} out tokens`;
  }
  if (id === 'azure') {
    return `${fmtCount(m.characters || 0)} characters · ${fmtCount(Math.round(m.seconds || 0))} s audio · ${fmtCount(m.calls || 0)} calls`;
  }
  if (id === 'assemblyai') {
    return `${m.minutes_stream ?? 0} min stream · ${m.minutes_file ?? 0} min files · ${fmtCount(m.sessions || 0)} sessions · ${fmtCount(m.customers || 0)} customers`;
  }
  if (id === 'elevenlabs') {
    const models = Object.entries(m.by_model || {});
    const modelText = models.length > 0
      ? ` (${models.map(([name, chars]) => `${name} ${fmtCount(chars)}`).join(', ')})`
      : '';
    const credits = Number(m.credits) || 0;
    return `${fmtCount(m.characters || 0)} characters${modelText} · ~${fmtCount(Math.round(credits))} credits · ${fmtCount(m.calls || 0)} calls`;
  }
  return '-';
}

function rateText(id, r = {}) {
  if (id === 'cerebras') {
    return `${fmtRate(r.cerebras_input_usd_per_mtok)}/M input · ${fmtRate(r.cerebras_output_usd_per_mtok)}/M output`;
  }
  if (id === 'azure') {
    const extra = Number(r.azure_speech_usd_per_hour) > 0 ? ` · ${fmtRate(r.azure_speech_usd_per_hour)}/h audio` : '';
    return `${fmtRate(r.azure_speech_usd_per_mchars)}/1M characters${extra}`;
  }
  if (id === 'assemblyai') {
    return `${fmtRate(r.assemblyai_stream_usd_per_hour)}/h stream · ${fmtRate(r.assemblyai_file_usd_per_hour)}/h files`;
  }
  if (id === 'elevenlabs') {
    const plan = r.elevenlabs_usd_per_month === undefined ? 'plan not set' : `${fmtRate(r.elevenlabs_usd_per_month)}/month plan (Creator)`;
    const credits = r.elevenlabs_credits_per_month === undefined ? 'credits not set' : `${fmtCount(r.elevenlabs_credits_per_month)} credits`;
    const cheap = r.elevenlabs_credits_per_char_flash ?? '-';
    const full = r.elevenlabs_credits_per_char_v3 ?? '-';
    return `${plan} · ${credits} · Flash/Turbo ${cheap} credit/char · v3/v4/Multilingual ${full} credit/char`;
  }
  return '-';
}

export default function Billing() {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [rows, setRows] = useState({});
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState('');
  const [saveError, setSaveError] = useState('');

  const applySettings = useCallback((settings) => {
    if (!settings) return;
    const fallbackCurrency = CURRENCIES.includes(settings.currency) ? settings.currency : 'EUR';
    const entries = settings.items || {};
    const next = {};
    Object.keys(entries).forEach((key) => {
      const entry = entries[key];
      if (entry === null || entry === undefined) {
        next[key] = { value: '', currency: fallbackCurrency };
      } else if (typeof entry === 'object') {
        next[key] = {
          value: entry.amount === null || entry.amount === undefined ? '' : String(entry.amount),
          currency: CURRENCIES.includes(entry.currency) ? entry.currency : fallbackCurrency,
        };
      } else {
        next[key] = { value: String(entry), currency: fallbackCurrency };
      }
    });
    setRows(next);
  }, []);

  const load = useCallback((keepNotice = false) => {
    setLoading(true);
    setError('');
    if (!keepNotice) setNotice('');
    return fetch(SUMMARY_API, { credentials: 'include', cache: 'no-store' })
      .then(async (resp) => {
        const body = await resp.json().catch(() => ({}));
        if (!resp.ok || body.ok === false) {
          throw new Error(body.detail || body.error || `HTTP ${resp.status}`);
        }
        setSummary(body);
        applySettings(body.settings);
        return true;
      })
      .catch((err) => {
        setError(err?.message ? `Failed to load billing: ${err.message}` : 'Failed to load billing.');
        return false;
      })
      .finally(() => setLoading(false));
  }, [applySettings]);

  useEffect(() => { load(); }, [load]);

  const manualItems = useMemo(() => {
    const items = summary?.expenses?.items || [];
    return items.filter((item) => item.kind === 'manual');
  }, [summary]);

  const save = async () => {
    setSaving(true);
    setNotice('');
    setSaveError('');
    const items = {};
    for (const item of manualItems) {
      const row = rows[item.id] || { value: '', currency: 'EUR' };
      const raw = String(row.value ?? '').trim().replace(',', '.');
      if (raw === '') {
        items[item.id] = null;
        continue;
      }
      const num = Number(raw);
      if (!Number.isFinite(num) || num < 0 || num > 1000000 || /[eE]/.test(raw)) {
        setSaving(false);
        setSaveError('Enter 0 or a positive amount. Leave a field blank if it is not set.');
        return;
      }
      items[item.id] = { amount: Math.round(num * 100) / 100, currency: row.currency };
    }
    try {
      const resp = await fetch(COSTS_API, {
        method: 'PUT',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ items }),
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok || body.ok === false) {
        setSaveError(body.detail || body.error || `Could not save costs (HTTP ${resp.status}).`);
        return;
      }
      const reloaded = await load(true);
      if (reloaded) {
        setNotice('Costs saved.');
      } else {
        setSaveError('Costs saved on the server, but the page could not reload. Press Refresh.');
      }
    } catch {
      setSaveError('Network error while saving costs.');
    } finally {
      setSaving(false);
    }
  };

  const items = summary?.expenses?.items || [];
  const totals = summary?.expenses?.totals || [];
  const yearly = summary?.expenses?.yearly || null;
  const yearlyItems = yearly?.items || [];
  const yearlyTotals = yearly?.totals || [];
  const usage = summary?.usage || null;
  const usageProviders = usage?.providers || [];
  const usageTotals = usage?.totals || [];
  const licenceUsage = usage?.licences || null;
  const licenceRows = Array.isArray(licenceUsage?.items) ? licenceUsage.items : [];
  const licenceTotals = licenceUsage?.totals || {};
  const usageRates = usage?.rates || {};
  const azureFeed = summary?.azure_feed || null;
  const expenseById = useMemo(() => {
    const map = {};
    items.forEach((item) => { map[item.id] = item; });
    return map;
  }, [items]);

  return (
    <div>
      <PageHeader
        title="Billing"
        subtitle="Sales and expenses for the current month."
        actions={
          <>
            {summary && (
              <span className="dim billing-asof">
                {summary.month} · day {summary.as_of.day} of {summary.as_of.days_in_month}
              </span>
            )}
            <button type="button" className="btn btn-sm" onClick={() => load()} disabled={loading}>
              {loading ? 'Refreshing…' : 'Refresh'}
            </button>
          </>
        }
      />

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={() => load()} />
        </div>
      )}

      {loading && !summary && !error && <Loading label="Loading billing…" />}

      {summary && (
        <>
          <Section title="Sales" subtitle="Live and test are counted separately. Projected figures use the same run rate.">
            <div className="billing-sales-grid">
              <SalesCard data={summary.sales?.live} />
              <SalesCard data={summary.sales?.test} test />
            </div>
          </Section>

          <Section
            title="Usage this month"
            subtitle="Counted by our own servers on OCI. A hand-entered cost in Monthly costs overrides the metered cost."
            flush
          >
            <div className="table-wrap">
              <table className="data-table billing-table">
                <thead>
                  <tr>
                    <th>Provider</th>
                    <th>Usage this month</th>
                    <th>Rate (server config)</th>
                    <th className="num">Cost to date</th>
                    <th className="num">Projected month end</th>
                    <th>State</th>
                  </tr>
                </thead>
                <tbody>
                  {usageProviders.map((u) => {
                    const exp = expenseById[u.id];
                    return (
                      <tr key={u.id}>
                        <td>
                          <span>{u.label}</span>
                          <span className="dim billing-tag">{u.currency}</span>
                        </td>
                        <td>{usageText(u.id, u.metrics)}</td>
                        <td className="billing-rate-cell">{rateText(u.id, usageRates)}</td>
                        <td className="num">
                          {u.has_usage ? fmtMoney(u.cost_mtd, u.currency) : <span className="dim">not set</span>}
                        </td>
                        <td className="num">
                          {u.has_usage ? fmtMoney(u.projected_cost, u.currency) : <span className="dim">-</span>}
                        </td>
                        <td>
                          {u.has_usage ? <Badge tone="ok">metered</Badge> : <Badge tone="neutral">no usage</Badge>}
                          {exp?.override && <span className="dim billing-inline-note">Hand override used in the totals.</span>}
                          {u.note && !exp?.override && <span className="dim billing-inline-note">{u.note}</span>}
                        </td>
                      </tr>
                    );
                  })}
                  {usageTotals.map((total) => (
                    <tr key={`usage-total-${total.currency}`} className="billing-total-row">
                      <td>Metered total ({total.currency})</td>
                      <td className="dim">{total.providers_metered} of {usageProviders.length} providers metered</td>
                      <td />
                      <td className="num">{fmtMoney(total.cost_mtd, total.currency)}</td>
                      <td className="num">{fmtMoney(total.projected, total.currency)}</td>
                      <td />
                    </tr>
                  ))}
                  {usageProviders.length > 0 && usageTotals.length === 0 && (
                    <tr>
                      <td colSpan={6} className="dim">No metered usage this month yet. Rows stay at not set until usage arrives or you enter a cost by hand.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="billing-azure-feed">
              <span className="billing-usage-label">Azure Cost Management</span>
              {azureFeed?.available ? (
                <span>
                  Actual cost this month: <strong>{fmtMoney(azureFeed.amount, azureFeed.currency)}</strong>
                  <span className="dim"> {azureFeed.note}</span>
                </span>
              ) : azureFeed?.configured ? (
                <span className="dim">
                  Feed not available ({String(azureFeed.reason || 'unknown').replace(/_/g, ' ')}). The rest of the page is not affected.
                </span>
              ) : (
                <span className="dim">
                  Optional feed not set. Add the Azure Cost Management service principal on the Server page.
                </span>
              )}
            </div>
            <div className="billing-foot">
              {usage?.note || 'Rates come from the server config (BILLING_RATES_FILE or BILLING_RATE_* env).'}
            </div>
          </Section>

          <Section
            title="Per licence this month"
            subtitle="Cloud STT minutes (speech relay, monthly cap) and cloud TTS characters (Azure and ElevenLabs, cache hits excluded) for each licence."
            flush
          >
            <div className="table-wrap">
              <table className="data-table billing-table">
                <thead>
                  <tr>
                    <th>Licence</th>
                    <th>Plan</th>
                    <th>State</th>
                    <th>Cloud STT minutes used / cap</th>
                    <th className="num">STT remaining</th>
                    <th className="num">TTS characters</th>
                  </tr>
                </thead>
                <tbody>
                  {licenceRows.length === 0 && (
                    <tr>
                      <td colSpan={6} className="dim">No licence usage this month yet. Rows appear when a licence exists and usage arrives.</td>
                    </tr>
                  )}
                  {licenceRows.map((row) => (
                    <tr key={row.licence_id || `${row.label}-${row.key_masked}`}>
                      <td>
                        <span>{row.label || row.key_masked || '-'}</span>
                        {row.key_masked && row.key_masked !== row.label && <span className="dim billing-tag">{row.key_masked}</span>}
                      </td>
                      <td><Badge tone={(row.plan || '').toLowerCase() === 'pro' ? 'accent' : 'neutral'}>{row.plan || 'standard'}</Badge></td>
                      <td className="dim">{row.status || '-'}</td>
                      <td>{row.stt_used_minutes ?? 0} / {row.stt_cap_minutes ?? '-'} min</td>
                      <td className="num">{row.stt_remaining_minutes ?? '-'} min</td>
                      <td className="num">{fmtCount(row.tts_characters || 0)}</td>
                    </tr>
                  ))}
                  {licenceRows.length > 0 && (
                    <tr className="billing-total-row">
                      <td>Total ({fmtCount(licenceTotals.licences ?? licenceRows.length)} licences)</td>
                      <td />
                      <td />
                      <td>{licenceTotals.stt_minutes ?? 0} min</td>
                      <td />
                      <td className="num">{fmtCount(licenceTotals.tts_characters || 0)}</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <div className="billing-foot">
              {licenceUsage?.month ? `Month ${licenceUsage.month}. ` : ''}
              Cloud STT minutes count audio seconds sent through the speech relay; the cap resets on the 1st of each month (UTC). TTS characters count only cloud synthesis (Azure and ElevenLabs); cache hits and local voices are free.
            </div>
          </Section>

          <Section title="Expenses" subtitle="Month to date and projected to the end of the month." flush>
            <div className="table-wrap">
              <table className="data-table billing-table">
                <thead>
                  <tr>
                    <th>Cost</th>
                    <th className="num">Month to date</th>
                    <th className="num">Projected</th>
                    <th>State</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item, index) => (
                    <tr key={`${item.id}-${item.currency}-${index}`}>
                      <td>
                        <span>{item.label}</span>
                        <span className="dim billing-tag">{item.kind === 'auto' ? 'from Stripe' : item.currency}</span>
                      </td>
                      <td className="num">
                        {item.set ? fmtMoney(item.live, item.currency) : <span className="dim">not set</span>}
                      </td>
                      <td className="num">
                        {item.set ? fmtMoney(item.projected, item.currency) : <span className="dim">-</span>}
                      </td>
                      <td>
                        {item.kind === 'auto' ? (
                          item.set ? null : <Badge tone="neutral">not set</Badge>
                        ) : (
                          item.set ? <Badge tone="ok">set</Badge> : <Badge tone="neutral">not set</Badge>
                        )}
                        {item.note && <span className="dim billing-inline-note">{item.note}</span>}
                      </td>
                    </tr>
                  ))}
                  {totals.map((total) => (
                    <tr key={`total-${total.currency}`} className="billing-total-row">
                      <td>Total ({total.currency})</td>
                      <td className="num">{fmtMoney(total.live, total.currency)}</td>
                      <td className="num">{fmtMoney(total.projected, total.currency)}</td>
                      <td><span className="dim">{total.items_set} of {items.length} items set</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="billing-foot">
              {summary.formula}
              {totals.length > 1 ? ' Totals are shown per currency and are not added together.' : ''}
            </div>
          </Section>

          <Section
            title="Yearly fixed costs"
            subtitle="Recurring yearly charges. They are not in the monthly totals."
            flush
          >
            <div className="table-wrap">
              <table className="data-table billing-table">
                <thead>
                  <tr>
                    <th>Cost</th>
                    <th className="num">Amount per year</th>
                    <th>Next charge</th>
                    <th>State</th>
                  </tr>
                </thead>
                <tbody>
                  {yearlyItems.map((item) => (
                    <tr key={`yearly-${item.id}`}>
                      <td>
                        <span>{item.name || item.label}</span>
                        <span className="dim billing-tag">{item.currency} / year</span>
                      </td>
                      <td className="num">
                        {item.set ? fmtMoney(item.amount, item.currency) : <span className="dim">not set</span>}
                      </td>
                      <td>
                        {item.next_charge || <span className="dim">not set</span>}
                        {item.next_charge && item.days_until !== null && item.days_until !== undefined && (
                          <span className="dim"> (in {fmtCount(item.days_until)} days)</span>
                        )}
                      </td>
                      <td>
                        {item.set ? <Badge tone="ok">yearly</Badge> : <Badge tone="neutral">not set</Badge>}
                        {item.auto_renew
                          ? <Badge tone="ok">auto-renew on</Badge>
                          : <Badge tone="warn">auto-renew off</Badge>}
                        {item.note && <span className="dim billing-inline-note">{item.note}</span>}
                      </td>
                    </tr>
                  ))}
                  {yearlyItems.length === 0 && (
                    <tr>
                      <td colSpan={4} className="dim">No yearly fixed costs are set.</td>
                    </tr>
                  )}
                  {yearlyTotals.map((total) => (
                    <tr key={`yearly-total-${total.currency}`} className="billing-total-row">
                      <td>Total per year ({total.currency})</td>
                      <td className="num">{fmtMoney(total.yearly, total.currency)}</td>
                      <td />
                      <td><span className="dim">{total.items_set} of {yearlyItems.length} items set</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {yearlyTotals.length > 1 ? (
              <div className="billing-foot">Totals are shown per currency and are not added together.</div>
            ) : null}
          </Section>

          <Section title="Monthly costs" subtitle="Enter a month-to-date amount to override a metered usage cost by hand, or to set OCI. Leave a field blank to use the metered usage cost (or not set).">
            <div className="billing-form-grid">
              {manualItems.map((item) => {
                const row = rows[item.id] || { value: '', currency: 'EUR' };
                return (
                  <div className="form-group" key={item.id}>
                    <label htmlFor={`billing-${item.id}`}>{item.label}</label>
                    <div className="billing-input-row">
                      <input
                        id={`billing-${item.id}`}
                        type="number"
                        min="0"
                        step="0.01"
                        inputMode="decimal"
                        placeholder="not set"
                        value={row.value}
                        onChange={(e) => setRows((prev) => ({
                          ...prev,
                          [item.id]: { ...(prev[item.id] || { currency: 'EUR' }), value: e.target.value },
                        }))}
                      />
                      <select
                        className="billing-currency-select"
                        aria-label={`Currency for ${item.label}`}
                        value={row.currency}
                        onChange={(e) => setRows((prev) => ({
                          ...prev,
                          [item.id]: { ...(prev[item.id] || { value: '' }), currency: e.target.value },
                        }))}
                      >
                        {CURRENCIES.map((code) => (
                          <option key={code} value={code}>{code}</option>
                        ))}
                      </select>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="billing-form-actions">
              <button type="button" className="btn btn-primary btn-sm" onClick={save} disabled={saving}>
                {saving ? 'Saving…' : 'Save costs'}
              </button>
              {notice && <span className="billing-ok" role="status">{notice}</span>}
              {saveError && <span className="billing-err" role="alert">{saveError}</span>}
            </div>
            {summary.settings?.updated_at && (
              <div className="billing-note">
                Last saved {fmtTime(summary.settings.updated_at)}
                {summary.settings.updated_by ? ` by ${summary.settings.updated_by}` : ''}.
              </div>
            )}
          </Section>
        </>
      )}
    </div>
  );
}
