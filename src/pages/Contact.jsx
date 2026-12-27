import { useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import './support.css';

const DISCORD_INVITE = 'https://discord.gg/Dv6fNAjhAt';

export default function Support() {
  const [form, setForm] = useState({ name: '', email: '', subject: '', message: '' });
  const [sending, setSending] = useState(false);
  const [status, setStatus] = useState(null); // { ok, message } | null

  const update = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setSending(true);
    setStatus(null);
    try {
      const resp = await fetch('/api/v1/support', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok !== true) {
        setStatus({ ok: false, message: data?.error || `Request failed (HTTP ${resp.status}).` });
      } else {
        setStatus({ ok: true, message: 'Message sent. We will get back to you at the email you provided.' });
        setForm({ name: '', email: '', subject: '', message: '' });
      }
    } catch (err) {
      setStatus({ ok: false, message: 'Could not reach the support service. Try again shortly, or email support@opsroom.live.' });
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <SEO title={PAGE_TITLES.contact} description="OPS ROOM support: submit a message, join the Discord community, or check the documentation." path="/support" />

      <section className="page">
        <div className="container">
          <div className="page-head">
            <span className="eyebrow">Support</span>
            <h1>Get help with OPS ROOM.</h1>
            <p className="lead">
              Send us a message, ask the community on Discord, or check the documentation first.
            </p>
          </div>

          <div className="sup-channels">
            <div className="sup-channel">
              <h3>Email support</h3>
              <p>Installer, telemetry or adapter problems. Response is typical within 24 hours.</p>
              <a href="mailto:support@opsroom.live">support@opsroom.live</a>
            </div>
            <div className="sup-channel">
              <h3>Documentation</h3>
              <p>Installation, aircraft adapters, integrations and troubleshooting.</p>
              <Link to="/documentation">Open the documentation</Link>
            </div>
            <div className="sup-channel">
              <h3>Community</h3>
              <p>Real-time help from other OPS ROOM operators. Bug reports are welcome.</p>
              <a href={DISCORD_INVITE} target="_blank" rel="noopener noreferrer">Join the Discord</a>
            </div>
          </div>

          <div className="sup-form-wrap">
            <div className="sup-form-intro">
              <h2>Send us a message</h2>
              <p>
                For anything that does not belong on a public Discord thread, such as installer
                or licensing issues, adapter problems, or private questions, use this form.
                It lands directly in the OPS ROOM support inbox.
              </p>
              <p className="faint small">Usually answered within 24 hours.</p>
            </div>

            <form className="sup-form" onSubmit={submit} noValidate={false}>
              {status && (
                <div
                  className={`sup-status ${status.ok ? 'sup-status--ok' : 'sup-status--err'}`}
                  role="status"
                >
                  {status.message}
                </div>
              )}

              <div className="sup-row">
                <div className="sup-field">
                  <label htmlFor="sup-name">Name</label>
                  <input
                    id="sup-name" type="text" value={form.name} onChange={update('name')} required
                    placeholder="Your name or VATSIM callsign"
                  />
                </div>
                <div className="sup-field">
                  <label htmlFor="sup-email">Email</label>
                  <input
                    id="sup-email" type="email" value={form.email} onChange={update('email')} required
                    placeholder="you@example.com"
                  />
                </div>
              </div>

              <div className="sup-field">
                <label htmlFor="sup-subject">Subject</label>
                <input
                  id="sup-subject" type="text" value={form.subject} onChange={update('subject')} required
                  placeholder="Brief summary of your issue"
                />
              </div>

              <div className="sup-field">
                <label htmlFor="sup-message">Message</label>
                <textarea
                  id="sup-message" rows={6} value={form.message} onChange={update('message')} required
                  placeholder="Describe the issue, what you expected, and what you tried."
                />
              </div>

              <div className="sup-actions">
                <button className="btn btn-primary" type="submit" disabled={sending}>
                  {sending ? 'Sending…' : 'Send message'}
                </button>
              </div>
            </form>
          </div>
        </div>
      </section>
    </>
  );
}
