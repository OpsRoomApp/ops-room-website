import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import Reveal from '../components/Reveal.jsx';
import { PACK_COUNT } from '../data/packs.js';
import { EVERY_AIRLINE_LINE } from '../data/proOffer.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './packs.css';

/*
 * Airline packs page (round 0.69.0).
 * Only real content: four real clips, the pack count from src/data/packs.js,
 * one real screenshot. No airline names beyond the four with audio.
 * The one Pro sentence on this page is the hero lead (EVERY_AIRLINE_LINE).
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
            <h1 id="pk-title">Every airline, its own crew.</h1>
            <p className="lead">{EVERY_AIRLINE_LINE}</p>

            <div className="pk-count">
              <p className="pk-count-main">
                <span className="pk-count-num">{PACK_COUNT}</span>
                <span className="pk-count-label">airline packs in the library</span>
              </p>
            </div>
          </div>

          <div className="pk-listen">
            <AnnouncementPlayer />
            <p className="pk-listen-note">Real recordings from the airline packs.</p>
          </div>
        </div>
      </section>

      {/* How packs work: three facts and one real screen */}
      <section className="section pk-how" aria-labelledby="pk-how-title">
        <div className="container pk-how-grid">
          <Reveal className="pk-how-copy">
            <h2 id="pk-how-title">Packs download on their own.</h2>
            <ol className="pk-facts">
              {HOW_FACTS.map((fact) => (
                <li key={fact.lead}>
                  <p>
                    <strong>{fact.lead}</strong>{fact.rest ? ` ${fact.rest}` : ''}
                  </p>
                </li>
              ))}
            </ol>
          </Reveal>
          <figure className="feature-shot pk-shot">
            <img
              src={shotWebp('packs-098.png', 800)}
              srcSet={shotWebpSet('packs-098.png')}
              sizes="(max-width: 640px) calc(100vw - 42px), (max-width: 900px) calc(100vw - 74px), (max-width: 1100px) 541px, 590px"
              alt="OPS ROOM Theme and airline packs screen"
              width="1600"
              height="1000"
              loading="lazy"
              decoding="async"
            />
          </figure>
        </div>
      </section>

      {/* Closing call to action. No price, no table, no second Pro sentence. */}
      <section className="section pk-close" aria-labelledby="pk-close-title">
        <div className="container pk-close-grid">
          <Reveal className="pk-close-copy">
            <h2 id="pk-close-title">The full library lives in the app.</h2>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              {proOn && (
                <Link to="/pro" className="btn btn-secondary">See what Pro includes</Link>
              )}
            </div>
          </Reveal>
          <div className="pk-close-links">
            <Link to="/features" className="text-link">See the modules</Link>
            <Link to="/flight" className="text-link">Read the flight story</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
