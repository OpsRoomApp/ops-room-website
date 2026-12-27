import { useCallback, useEffect, useRef, useState } from 'react';
import { Helmet } from 'react-helmet-async';
import { Link, useSearchParams } from 'react-router-dom';
import NotFound from './NotFound.jsx';
import './pro.css';

/*
 * Pro thank-you page (/pro/thanks).
 * Stripe redirects here after payment with ?session_id=...
 * The page asks the admin API for the order and shows the licence key once it is paid.
 * It sits behind the same /api/pro-page.json flag as /pro and stays noindex.
 * The key is always shown here, even when the email is not sent, so nobody is locked out.
 */

const POLL_MS = 2000;
const POLL_LIMIT_MS = 90000;

function maskEmail(raw) {
  const email = String(raw || '').trim();
  const at = email.indexOf('@');
  if (at <= 0) return 'your email';
  const name = email.slice(0, at);
  const domain = email.slice(at + 1);
  const head = name.slice(0, 1);
  return `${head}${name.length > 1 ? '***' : ''}@${domain}`;
}

function ThanksPage() {
  const [searchParams] = useSearchParams();
  const sessionId = (searchParams.get('session_id') || '').trim();
  const [order, setOrder] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  const [timedOut, setTimedOut] = useState(false);
  const [copied, setCopied] = useState(false);
  const startedAt = useRef(Date.now());

  const loadOrder = useCallback(async () => {
    if (!sessionId) return;
    try {
      const resp = await fetch(`/api/stripe/order?session_id=${encodeURIComponent(sessionId)}`, { cache: 'no-store' });
      const body = await resp.json().catch(() => null);
      if (resp.ok && body && body.ok === true) {
        setOrder(body);
        setError('');
      } else if (resp.status === 404) {
        setError('We could not find that order. Check the link in your email, or contact support@opsroom.live.');
      } else {
        setError('We could not load your order right now. Try again in a moment.');
      }
    } catch {
      setError('We could not load your order right now. Check your connection and try again.');
    } finally {
      setLoading(false);
    }
  }, [sessionId]);

  useEffect(() => {
    setLoading(true);
    setOrder(null);
    setError('');
    setTimedOut(false);
    setCopied(false);
    startedAt.current = Date.now();
    if (sessionId) loadOrder();
  }, [sessionId, loadOrder]);

  const fulfilled = !!(order && (order.status === 'fulfilled' || order.paid === true) && order.licence_key);
  const waiting = !!sessionId && !fulfilled && !error && !timedOut;

  useEffect(() => {
    if (!waiting) return undefined;
    const timer = setInterval(() => {
      if (Date.now() - startedAt.current > POLL_LIMIT_MS) {
        setTimedOut(true);
        return;
      }
      loadOrder();
    }, POLL_MS);
    return () => clearInterval(timer);
  }, [waiting, loadOrder]);

  const handleCopy = async () => {
    if (!order || !order.licence_key) return;
    try {
      await navigator.clipboard.writeText(order.licence_key);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      setCopied(false);
    }
  };

  const handleRefresh = () => {
    setTimedOut(false);
    setLoading(true);
    startedAt.current = Date.now();
    loadOrder();
  };

  return (
    <>
      <Helmet>
        <title>Thank you: OPS ROOM Pro</title>
        <meta name="robots" content="noindex, nofollow" />
        <meta name="description" content="Your OPS ROOM Pro licence key." />
      </Helmet>

      <section className="page pro-page">
        <div className="container container--narrow">
          <span className="eyebrow">OPS ROOM Pro</span>
          <h1 className="thanks-title">
            {fulfilled ? 'Thank you. Your Pro licence is ready.' : 'Thank you for your order.'}
          </h1>

          {!sessionId && (
            <div className="surface surface-pad thanks-card">
              <p className="thanks-text">
                This page needs the order link from Stripe. If you just paid, open the link from your
                email, or go back to the Pro page.
              </p>
              <div className="btn-row" style={{ marginTop: '1.25rem' }}>
                <Link to="/pro" className="btn btn-primary">Back to Pro</Link>
                <Link to="/support" className="btn btn-ghost">Contact support</Link>
              </div>
            </div>
          )}

          {sessionId && error && (
            <div className="surface surface-pad thanks-card" role="alert">
              <p className="thanks-text">{error}</p>
              <div className="btn-row" style={{ marginTop: '1.25rem' }}>
                <button type="button" className="btn btn-primary" onClick={handleRefresh}>Retry</button>
                <Link to="/support" className="btn btn-ghost">Contact support</Link>
              </div>
            </div>
          )}

          {sessionId && !error && fulfilled && (
            <div className="surface surface-pad thanks-card">
              <h2 className="thanks-label">Your Pro licence key</h2>
              <div className="key-box">
                <code className="key" aria-label="Your licence key">{order.licence_key}</code>
                <button type="button" className="btn btn-secondary btn-sm" onClick={handleCopy}>
                  {copied ? 'Copied' : 'Copy key'}
                </button>
              </div>
              <p className="thanks-small">Up to 6 PCs. To move Pro to a new PC, deactivate the key on the old PC first.</p>

              <p className="thanks-delivery">
                {order.delivery === 'sent'
                  ? `We emailed your key to ${maskEmail(order.email)}.`
                  : 'Email delivery is not set up yet. Copy your key from this page and keep it safe.'}
              </p>

              <ol className="steps thanks-steps">
                <li>Keep this key safe. It is the only thing you need to unlock Pro.</li>
                <li>Open OPS ROOM and go to Licence.</li>
                <li>Paste the key and press Activate. Pro unlocks at once.</li>
              </ol>

              <p className="thanks-ref">
                Order reference: <span className="mono">{order.order_ref || sessionId.slice(-12)}</span>
              </p>
              <div className="btn-row" style={{ marginTop: '1.5rem' }}>
                <Link to="/" className="btn btn-secondary">Back to OPS ROOM</Link>
              </div>
            </div>
          )}

          {sessionId && !error && !fulfilled && timedOut && (
            <div className="surface surface-pad thanks-card" role="status">
              <p className="thanks-text">
                Payment is still being confirmed. This can take a moment after the card is charged.
                Press Refresh to check again. If it still does not show, write to support@opsroom.live.
              </p>
              <div className="btn-row" style={{ marginTop: '1.25rem' }}>
                <button type="button" className="btn btn-primary" onClick={handleRefresh}>Refresh</button>
                <Link to="/support" className="btn btn-ghost">Contact support</Link>
              </div>
            </div>
          )}

          {sessionId && !error && !fulfilled && !timedOut && (
            <div className="surface surface-pad thanks-card" role="status" aria-live="polite">
              <p className="thanks-text">
                {loading ? 'Checking your payment…' : 'Payment received. Preparing your licence key…'}
              </p>
              <p className="thanks-small">Do not close this page. Your key will appear here in a few seconds.</p>
            </div>
          )}

          <p className="pro-support" style={{ marginTop: '2rem' }}>
            Questions or a lost key: <a href="mailto:support@opsroom.live">support@opsroom.live</a>
          </p>
        </div>
      </section>
    </>
  );
}

function Checking() {
  return (
    <section className="page">
      <div className="container">
        <p className="muted">Checking this page…</p>
      </div>
    </section>
  );
}

export default function ProThanks() {
  const [state, setState] = useState('checking');

  useEffect(() => {
    let alive = true;
    fetch('/api/pro-page.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (alive) setState(data && data.enabled === true ? 'on' : 'off');
      })
      .catch(() => {
        if (alive) setState('off');
      });
    return () => {
      alive = false;
    };
  }, []);

  if (state === 'on') return <ThanksPage />;
  if (state === 'off') return <NotFound />;
  return <Checking />;
}
