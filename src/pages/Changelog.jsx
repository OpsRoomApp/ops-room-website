import { useEffect, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import './secondary-a.css';

function shortDate(iso) {
  if (!iso) return '';
  const d = iso.slice(0, 10); // YYYY-MM-DD
  const parts = d.split('-');
  if (parts.length !== 3) return d;
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const m = months[parseInt(parts[1], 10) - 1];
  return m ? `${m} ${parseInt(parts[2], 10)}, ${parts[0]}` : d;
}

const NOTES_MD = { h1: 'h2', h2: 'h3', h3: 'h4', h4: 'h5' };

/* Each entry already shows its version and date in .cl-meta. Drop the note's
   own opening title (for example "# OPS ROOM v0.25.1 Release Notes") so the
   entry does not repeat the version in a second heading. */
function stripReleaseTitle(md) {
  if (!md) return '';
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  let i = 0;
  while (i < lines.length && lines[i].trim() === '') i += 1;
  if (i < lines.length && /^#{1,2}\s+OPS ROOM\s+v?\d/i.test(lines[i].trim())) {
    i += 1;
    while (i < lines.length && lines[i].trim() === '') i += 1;
  }
  return lines.slice(i).join('\n');
}

export default function Changelog() {
  const [releases, setReleases] = useState(null); // null = loading
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const resp = await fetch('/api/public/releases');
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        if (!cancelled) setReleases(data.releases || []);
      } catch (e) {
        if (!cancelled) setError('Could not load the changelog right now. Please try again in a moment.');
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <>
      <SEO title={PAGE_TITLES.changelog} description="What's new in OPS ROOM - release notes for every version." path="/changelog" />

      <section className="page">
        <div className="container container--narrow">
          <div className="page-head">
            <span className="eyebrow">Changelog</span>
            <h1>What&apos;s new.</h1>
            <p className="lead">
              OPS ROOM is freeware for Windows and works alongside Microsoft Flight Simulator
              2020 and 2024 - from briefing to debrief, in one app.
            </p>
          </div>

          <div className="cl-list">
            {error && <p className="cl-message cl-message--error">{error}</p>}
            {!error && releases === null && <p className="cl-message">Loading release history…</p>}
            {!error && releases !== null && releases.length === 0 && (
              <p className="cl-message">No releases published yet. Check back soon.</p>
            )}
            {releases &&
              releases.map((r) => (
                <article key={r.version} className="cl-entry">
                  <div className="cl-meta">
                    <span className="cl-version">v{r.version}</span>
                    <span className="cl-date">{shortDate(r.published_at)}</span>
                  </div>
                  <div className="cl-body prose">
                    <ReactMarkdown remarkPlugins={[remarkGfm]} components={NOTES_MD}>
                      {stripReleaseTitle(r.notes) || '*No release notes for this version.*'}
                    </ReactMarkdown>
                  </div>
                </article>
              ))}
          </div>
        </div>
      </section>
    </>
  );
}
