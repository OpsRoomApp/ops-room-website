import { useState, useEffect, useCallback } from 'react';
import {
  PageHeader,
  Section,
  Tabs,
  Stat,
  Badge,
  EmptyState,
  ErrorState,
  Loading,
} from '../components/ui.jsx';

const ORDERS_API = '/api/stripe/orders';
const STATUS_API = '/api/stripe/status';

function fmtTime(value) {
  if (value === null || value === undefined || value === '') return '-';
  if (typeof value === 'number') {
    const ms = value > 1e12 ? value : value * 1000;
    const d = new Date(ms);
    return Number.isNaN(d.getTime()) ? '-' : d.toISOString().slice(0, 19).replace('T', ' ');
  }
  return String(value).slice(0, 19).replace('T', ' ');
}

function fmtAmount(order) {
  const cents = Number(order.amount_cents);
  if (!Number.isFinite(cents)) return '-';
  const cur = String(order.currency || 'eur').toUpperCase();
  const amount = (cents / 100).toFixed(2);
  return cur === 'EUR' ? `€${amount}` : `${amount} ${cur}`;
}

const STATUS_TONE = { pending: 'warn', paid: 'accent', fulfilled: 'ok', failed: 'err' };
const DELIVERY_TONE = { sent: 'ok', logged: 'accent', failed: 'err', none: 'neutral' };

function deliveryLabel(delivery) {
  if (delivery === 'sent') return 'sent';
  if (delivery === 'logged') return 'Shown in panel';
  if (delivery === 'failed') return 'failed';
  return '-';
}

function maskKey(key) {
  const text = String(key || '').toUpperCase();
  if (text.length < 4) return '****';
  const prefix = text.startsWith('OR-') ? 'OR-' : text.startsWith('OPS') ? 'OPS' : '';
  return `${prefix}****-****-****-${text.slice(-4)}`;
}

function statusLabel(order) {
  if (order.status === 'fulfilled') return 'fulfilled';
  return order.status || '-';
}

function isPaid(order) {
  return (order.status === 'fulfilled' || order.status === 'paid') && order.delivery !== 'failed';
}

function isFailed(order) {
  return order.status === 'failed' || order.delivery === 'failed';
}

function isPending(order) {
  return order.status === 'pending' || !order.status;
}

export default function Orders() {
  const [orders, setOrders] = useState([]);
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [tab, setTab] = useState('all');
  const [resending, setResending] = useState('');
  const [copied, setCopied] = useState('');
  const [notice, setNotice] = useState('');
  const [revealed, setRevealed] = useState({});

  const load = useCallback(() => {
    setLoading(true);
    setError('');
    Promise.all([
      fetch(`${ORDERS_API}?limit=100`, { credentials: 'include' }).then((r) =>
        r.ok ? r.json() : Promise.reject(new Error(`${r.status}`))
      ),
      fetch(STATUS_API, { credentials: 'include' }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
    ])
      .then(([ordersData, statusData]) => {
        setOrders(Array.isArray(ordersData.orders) ? ordersData.orders : []);
        setStatus(statusData);
      })
      .catch(() => setError('Failed to load Stripe orders.'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleResend = async (sessionId) => {
    setResending(sessionId);
    setNotice('');
    try {
      const resp = await fetch(`${ORDERS_API}/${encodeURIComponent(sessionId)}/resend-email`, {
        method: 'POST',
        credentials: 'include',
      });
      const body = await resp.json().catch(() => ({}));
      if (!resp.ok || body.ok === false) {
        setNotice(body.detail || body.error || 'Could not resend the email.');
      } else if (body.sent) {
        setNotice('Key emailed again.');
      } else {
        setNotice('Email is not configured on the server. The key stays visible here.');
      }
      load();
    } catch {
      setNotice('Network error while resending the email.');
    } finally {
      setResending('');
    }
  };

  // The API only returns masked keys. Show / Copy asks for one full key on demand.
  const revealKey = async (sessionId) => {
    const resp = await fetch(`${ORDERS_API}/${encodeURIComponent(sessionId)}/licence-key`, {
      credentials: 'include',
    });
    if (!resp.ok) throw new Error('reveal failed');
    const body = await resp.json();
    return body.licence_key || '';
  };

  const handleToggleReveal = async (sessionId) => {
    if (revealed[sessionId]) {
      setRevealed((prev) => ({ ...prev, [sessionId]: '' }));
      return;
    }
    setNotice('');
    try {
      const key = await revealKey(sessionId);
      setRevealed((prev) => ({ ...prev, [sessionId]: key }));
    } catch {
      setNotice('Could not reveal the licence key.');
    }
  };

  const handleCopy = async (sessionId) => {
    try {
      const key = revealed[sessionId] || (await revealKey(sessionId));
      await navigator.clipboard.writeText(key);
      setCopied(sessionId);
      setTimeout(() => setCopied((v) => (v === sessionId ? '' : v)), 2000);
    } catch {
      setNotice('Copy failed. Open Show and copy the key by hand.');
    }
  };

  const paid = orders.filter(isPaid);
  const pending = orders.filter(isPending);
  const failed = orders.filter((o) => !isPending(o) && isFailed(o));

  const visible =
    tab === 'all'
      ? orders
      : tab === 'paid'
        ? paid
        : tab === 'pending'
          ? pending
          : orders.filter(isFailed);

  const tabs = [
    { id: 'all', label: 'All', count: orders.length },
    { id: 'paid', label: 'Paid', count: paid.length },
    { id: 'pending', label: 'Pending', count: pending.length },
    { id: 'failed', label: 'Failed', count: failed.length },
  ];

  const mode = status?.mode || 'none';
  const enabled = status?.enabled === true;
  const modeTone = mode === 'live' ? 'ok' : mode === 'test' ? 'warn' : 'neutral';

  return (
    <>
      <PageHeader
        title="Orders"
        subtitle="Stripe Pro purchases and licence delivery."
        actions={
          <button type="button" className="btn btn-sm" onClick={load} disabled={loading}>
            {loading ? 'Refreshing…' : 'Refresh'}
          </button>
        }
      />

      {notice && <div className="mb-1"><div className="empty-state" role="status">{notice}</div></div>}

      {error && (
        <div className="mb-1">
          <ErrorState message={error} onRetry={load} />
        </div>
      )}

      {loading && orders.length === 0 ? (
        <Loading label="Loading orders…" />
      ) : (
        <>
          <Section title="Checkout status">
            <div className="grid-3">
              <Stat
                label="Stripe"
                value={<Badge tone={modeTone}>{mode === 'none' ? 'not configured' : mode}</Badge>}
                sub={
                  enabled
                    ? 'Checkout is open'
                    : mode === 'none'
                      ? 'Stripe keys are not set on the server yet.'
                      : 'Pro sales are closed. Checkout is off. Existing licences keep working.'
                }
              />
              <Stat label="Price" value={status?.price || '24.99 EUR'} sub="One-time payment" />
              <Stat
                label="Orders"
                value={orders.length}
                sub={`${paid.length} paid · ${pending.length} pending`}
              />
            </div>
          </Section>

          <Tabs tabs={tabs} value={tab} onChange={setTab} />

          <Section flush>
            {visible.length === 0 ? (
              <EmptyState title="No orders here">
                {orders.length === 0
                  ? 'No Stripe purchases yet. Paid orders show the licence key here.'
                  : 'No orders have this status.'}
              </EmptyState>
            ) : (
              <div className="table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Date</th>
                      <th>Email</th>
                      <th className="num">Amount</th>
                      <th>Status</th>
                      <th>Licence key</th>
                      <th>Delivery</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((o) => (
                      <tr key={o.session_id}>
                        <td className="dim" style={{ whiteSpace: 'nowrap' }}>{fmtTime(o.paid_at || o.created_at)}</td>
                        <td>{o.email || '-'}</td>
                        <td className="num" style={{ whiteSpace: 'nowrap' }}>{fmtAmount(o)}</td>
                        <td><Badge tone={STATUS_TONE[o.status] || 'neutral'}>{statusLabel(o)}</Badge></td>
                        <td>
                          {o.has_licence_key ? (
                            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexWrap: 'wrap' }}>
                              <span className="mono-dim" style={{ whiteSpace: 'nowrap' }}>
                                {revealed[o.session_id] || o.licence_key_masked || maskKey(o.session_id)}
                              </span>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => handleToggleReveal(o.session_id)}
                              >
                                {revealed[o.session_id] ? 'Hide' : 'Show'}
                              </button>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => handleCopy(o.session_id)}
                                aria-label={`Copy licence key for ${o.email || o.session_id}`}
                              >
                                {copied === o.session_id ? 'Copied' : 'Copy'}
                              </button>
                            </div>
                          ) : (
                            <span className="dim">-</span>
                          )}
                        </td>
                        <td>
                          <Badge tone={DELIVERY_TONE[o.delivery] || 'neutral'}>{deliveryLabel(o.delivery)}</Badge>
                          {o.delivery_detail && (
                            <div className="dim" style={{ fontSize: 11.5, maxWidth: '28ch', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} title={o.delivery_detail}>
                              {o.delivery_detail}
                            </div>
                          )}
                        </td>
                        <td>
                          <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                            {o.has_licence_key && (
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => handleResend(o.session_id)}
                                disabled={resending === o.session_id}
                              >
                                {resending === o.session_id ? 'Sending…' : 'Resend email'}
                              </button>
                            )}
                            {!o.has_licence_key && <span className="dim">-</span>}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Section>
        </>
      )}
    </>
  );
}
