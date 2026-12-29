import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import './secondary-b.css';

function MessageRow({ msg }) {
  return (
    <div className="tr-msg">
      <div className="tr-msg-head">
        <div className="tr-msg-author">{msg.author || 'Unknown'}</div>
        <div className="tr-msg-time">{msg.timestamp || ''}</div>
      </div>
      <div className="tr-msg-body">
        {msg.content || <span className="muted">(no text)</span>}
        {(msg.attachments || []).map((url, i) => (
          <div key={i} className="tr-attach">
            <a href={url} target="_blank" rel="noopener noreferrer">Attachment: {url}</a>
          </div>
        ))}
        {(msg.embeds || []).map((e, i) => (
          <div key={i} className="tr-embed">
            <strong>{e.title || 'Embed'}</strong>{e.description ? ` - ${e.description}` : ''}
          </div>
        ))}
      </div>
    </div>
  );
}

function MetaItem({ label, value }) {
  return (
    <div className="tr-meta-item">
      <span className="tr-meta-label">{label}</span>
      <span className="tr-meta-value">{value || '-'}</span>
    </div>
  );
}

export default function Transcript() {
  const { ticketId } = useParams();
  const [state, setState] = useState({ loading: true, expired: false, error: '', data: null });

  useEffect(() => {
    // A mistyped link (/transcripts/abc) is not a valid ticket id. Do not send
    // a request that answers 422 and fills the console; show the not-found state.
    if (!/^[0-9]+$/.test(String(ticketId || ''))) {
      setState({ loading: false, expired: true, error: '', data: null });
      return undefined;
    }
    let cancelled = false;
    fetch(`/api/v1/transcripts/view/${ticketId}`)
      .then(async (resp) => {
        const body = await resp.json().catch(() => null);
        if (cancelled) return;
        if (!resp.ok || !body?.ok) {
          setState({ loading: false, expired: !!body?.expired, error: body?.message || `Transcript could not be loaded (HTTP ${resp.status}).`, data: null });
          return;
        }
        setState({ loading: false, expired: false, error: '', data: body });
      })
      .catch(() => {
        if (!cancelled) setState({ loading: false, expired: false, error: 'Network error while loading the transcript.', data: null });
      });
    return () => { cancelled = true; };
  }, [ticketId]);

  const { loading, expired, error, data } = state;
  const expiryNote = data ? 'This transcript link expires 14 days after the ticket was closed.' : '';

  return (
    <>
      <SEO title={data ? `Transcript #${data.ticket_number || ticketId}` : 'Transcript'} description="Closed OPS ROOM support ticket transcript." path={`/transcripts/${ticketId}`} />

      <section className="page">
        <div className="container container--narrow">
          <div className="page-head">
            <h1>
              {loading ? 'Loading transcript…' : expired ? 'This transcript has expired.' : data ? `Ticket #${data.ticket_number || ticketId}` : 'Transcript unavailable'}
            </h1>
            <p className="lead">
              {expired
                ? 'Closed-ticket transcripts are retained for 14 days, after which the public link is removed for privacy. If you need a copy of this conversation, please open a new support ticket.'
                : error
                  ? error
                  : loading
                    ? 'Retrieving the archived conversation…'
                    : expiryNote}
            </p>
          </div>

          {!loading && !expired && data && (
            <>
              <div className="tr-actions">
                <a className="btn btn-secondary btn-sm" href={`/api/v1/transcripts/${ticketId}/pdf`} target="_blank" rel="noopener noreferrer">
                  Download PDF
                </a>
              </div>

              <div className="tr-meta">
                <MetaItem label="Subject" value={data.subject} />
                <MetaItem label="Creator" value={data.creator_name} />
                <MetaItem label="Priority" value={data.priority} />
                <MetaItem label="Assigned" value={data.assigned_staff || 'None'} />
                <MetaItem label="Opened" value={data.opened_at} />
                <MetaItem label="Closed" value={data.closed_at} />
                <MetaItem label="Closed by" value={data.closed_by} />
                <MetaItem label="Close reason" value={data.close_reason} />
              </div>

              {(data.messages || []).length === 0 ? (
                <p className="muted">No messages were recorded for this ticket.</p>
              ) : (
                <div className="tr-messages">
                  {(data.messages || []).map((m, i) => <MessageRow key={i} msg={m} />)}
                </div>
              )}
            </>
          )}

          {!loading && (expired || error) && !data && (
            <div className="tr-foot">
              <Link to="/support" className="btn btn-secondary">Contact support</Link>
            </div>
          )}
        </div>
      </section>
    </>
  );
}
