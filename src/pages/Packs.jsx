import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import { PACK_COUNT } from '../data/packs.js';
import { FREE_PACKS, PRO_PACK_COUNT } from '../data/proOffer.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './packs.css';

export default function Packs() {
  return (
    <div className="pk-page">
      <SEO
        title="Airline announcement packs: hear real clips | OPS ROOM"
        description={`OPS ROOM airline announcement packs: ${PACK_COUNT} packs in the library. Hear four real clips and see how packs work in the app.`}
        path="/airline-packs"
        keywords="OPS ROOM airline announcement packs, airline cabin announcements, British Airways announcements, Lufthansa announcements, Ryanair announcements, Emirates announcements, MSFS cabin crew"
      />

      <section className="page pk-hero" aria-labelledby="pk-title">
        <div className="container">
          <div className="page-head">
            <h1 id="pk-title">Every airline has its own voice.</h1>
            <p className="lead">Pick an airline code and hear a real cabin announcement. Six packs are free and {PRO_PACK_COUNT} more come with Pro.</p>
          </div>

          <div className="pk-count">
            <p className="pk-count-num">{PACK_COUNT}</p>
            <p className="pk-count-label">airline packs in the library</p>
          </div>

          <div className="pk-listen">
            <AnnouncementPlayer />
          </div>
        </div>
      </section>

      <section className="section pk-how" aria-labelledby="pk-how-title">
        <div className="container">
          <div className="pk-how-head">
            <h2 id="pk-how-title">The packs live in the app.</h2>
            <p>Free packs: {FREE_PACKS.join(', ')}.</p>
          </div>
          <figure className="pk-shot">
            <img
              src={shotWebp('packs-099.png', 800)}
              srcSet={shotWebpSet('packs-099.png')}
              sizes="(max-width: 1280px) calc(100vw - 40px), 1180px"
              alt="OPS ROOM Theme and airline packs page with the pack list"
              width={1600}
              height={1000}
              loading="lazy"
              decoding="async"
            />
          </figure>
        </div>
      </section>

      <section className="pk-close" aria-labelledby="pk-close-title">
        <div className="container pk-close-inner">
          <h2 id="pk-close-title">Hear them in the cockpit.</h2>
          <div className="btn-row">
            <Link to="/download" className="btn btn-primary">Download for Windows</Link>
            <Link to="/pro" className="text-link">See what Pro adds</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
