import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import Reveal from '../components/Reveal.jsx';
import { PACK_COUNT } from '../data/packs.js';
import { EVERY_AIRLINE_LINE } from '../data/proOffer.js';
import './packs.css';

/*
 * Airline packs page (round 0.69.0).
 * Only real content: four real clips, the pack count from src/data/packs.js,
 * one real screenshot. No airline names beyond the four with audio.
 */

const HOW_FACTS = [
  {
    lead: 'One pack for each airline in the library.',
    rest: 'The app reads the airline in your SimBrief plan and fetches the matching pack.',
  },
  {
    lead: 'Packs update on their own.',
    rest: 'A new pack does not need a new installer.',
  },
  {
    lead: 'Each pack also brings the airline background for the tablet.',
    rest: '',
  },
];

function useProFlag() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    let alive = true;
    fetch('/api/pro-page.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => { if (alive) setOn(Boolean(data && data.enabled === true)); })
      .catch(() => { if (alive) setOn(false); });
    return () => { alive = false; };
  }, []);
  return on;
}

export default function Packs() {
  const proOn = useProFlag();

  return (
    <div className="pk-page">
      <SEO
        title="Airline announcement packs: hear real clips | OPS ROOM"
        description={`OPS ROOM airline announcement packs: ${PACK_COUNT} packs in the library. Hear four real clips from British Airways, Lufthansa, Ryanair and Emirates, and see how packs work in the app.`}
        path="/airline-packs"
        keywords="OPS ROOM airline announcement packs, airline cabin announcements, British Airways announcements, Lufthansa announcements, Ryanair announcements, Emirates announcements, MSFS cabin crew"
      />

      {/* Hero: the promise, the real count, the real clips */}
      <section className="pk-hero" aria-labelledby="pk-title">
        <div className="container pk-hero-grid">
          <div className="pk-hero-copy">
            <span className="eyebrow">Airline packs</span>
            <h1 id="pk-title">Every airline, its own crew.</h1>
            <p className="lead">{EVERY_AIRLINE_LINE}</p>

            <div className="pk-count">
              <p className="pk-count-main">
                <span className="pk-count-num">{PACK_COUNT}</span>
                <span className="pk-count-label">airline packs in the library</span>
              </p>
              <p className="pk-count-sub">
                4 real clips on this page: British Airways, Lufthansa, Ryanair and Emirates.
              </p>
            </div>
          </div>

          <div className="pk-listen">
            <div className="pk-listen-head">
              <span className="pk-kicker">Real clips</span>
              <p className="pk-listen-line">Real announcements from the airline packs. Press play.</p>
            </div>
            <AnnouncementPlayer />
            <p className="pk-listen-note">
              Each clip is a real recording from the pack for that airline, converted to MP3 for this page.
            </p>
          </div>
        </div>
      </section>

      {/* How packs work: three facts and one real screen */}
      <Reveal as="section" className="section" aria-labelledby="pk-how-title">
        <div className="container pk-how-grid">
          <div className="pk-how-copy">
            <span className="eyebrow">How packs work</span>
            <h2 id="pk-how-title">Packs download on their own.</h2>
            <p className="pk-how-lead">
              Nothing airline-specific ships in the installer. The app fetches only the pack it needs.
            </p>
            <ol className="pk-facts">
              {HOW_FACTS.map((fact, i) => (
                <li key={fact.lead}>
                  <span className="pk-fact-num" aria-hidden="true">{String(i + 1).padStart(2, '0')}</span>
                  <p>
                    <strong>{fact.lead}</strong>{fact.rest ? ` ${fact.rest}` : ''}
                  </p>
                </li>
              ))}
            </ol>
          </div>
          <figure className="feature-shot pk-shot">
            <img
              src="/screenshots/packs.png"
              alt="OPS ROOM Theme and airline packs screen"
              width="2880"
              height="1800"
              loading="lazy"
              decoding="async"
            />
            <figcaption>Theme and airline packs. Real OPS ROOM screen.</figcaption>
          </figure>
        </div>
      </Reveal>

      {/* Free and Pro: no price, no table, no seat copy here */}
      <Reveal as="section" className="section" aria-labelledby="pk-freepro-title">
        <div className="container pk-freepro-grid">
          <div className="pk-freepro-head">
            <span className="eyebrow">Free and Pro</span>
            <h2 id="pk-freepro-title">The default set is free. Pro opens the library.</h2>
          </div>
          <div className="pk-freepro-body">
            <p>
              The bundled default announcements and one airline background stay free. Pro unlocks
              all {PACK_COUNT} airline packs and the full set of airline backgrounds for the tablet.
            </p>
            <p className="pk-freepro-note">Available as an optional one-time licence in the app.</p>
            <div className="btn-row pk-freepro-actions">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              {proOn && (
                <Link to="/pro" className="btn btn-secondary">See what Pro includes</Link>
              )}
            </div>
          </div>
        </div>
      </Reveal>

      {/* Quiet end note */}
      <section className="pk-end" aria-label="More about OPS ROOM">
        <div className="container pk-end-row">
          <p>This page plays four real clips. The full library lives in the app.</p>
          <div className="pk-end-links">
            <Link to="/features" className="text-link">See the modules</Link>
            <Link to="/flight" className="text-link">Read the flight story</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
