import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import VatsimFIDS from '../components/VatsimFIDS.jsx';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './demo.css';
import './home.css';

const SHOTS = [
  { file: 'status-board-099.png', title: 'Status Board', line: 'The active flight, aircraft position and advisories on one screen.' },
  { file: 'live-map-099.png', title: 'Live Map', line: 'Ownship, VATSIM traffic, airports and airspace on one map.' },
  { file: 'logbook-099.png', title: 'Logbook', line: 'Every flight recorded with landings, times and totals.' },
];

export default function Demo() {
  return (
    <>
      <SEO
        title="Live demo: OPS ROOM"
        description="Try the real OPS ROOM VATSIM FIDS in your browser, then see three real screens from the app."
        path="/demo"
      />
      <section className="page demo-page">
        <div className="container">
          <div className="page-head">
            <h1>See Ops Room before you install.</h1>
            <p className="lead">Search any airport for live VATSIM departures and arrivals. The FIDS runs on the real feed.</p>
          </div>

          <div className="home-live demo-live" aria-label="Live VATSIM FIDS">
            <div className="home-live-head">
              <div className="home-live-brand">
                <span className="home-live-pulse" aria-hidden="true" />
                OPS ROOM <span>/</span> Live VATSIM FIDS
              </div>
              <span className="demo-live-tag">Real feed</span>
            </div>
            <div className="home-live-stage">
              <div className="home-live-fids">
                <VatsimFIDS defaultAirport="EGLL" maxRows={12} />
              </div>
            </div>
          </div>

          <div className="demo-gallery" aria-label="Screens from the app">
            {SHOTS.map((shot) => (
              <figure className="demo-shot" key={shot.file}>
                <img
                  src={shotWebp(shot.file, 800)}
                  srcSet={shotWebpSet(shot.file)}
                  sizes="(max-width: 900px) calc(100vw - 40px), 560px"
                  alt={`OPS ROOM ${shot.title}`}
                  width={1600}
                  height={1000}
                  loading="lazy"
                  decoding="async"
                />
                <figcaption>
                  <strong>{shot.title}</strong>
                  <span>{shot.line}</span>
                </figcaption>
              </figure>
            ))}
          </div>

          <div className="demo-foot">
            <Link to="/download" className="btn btn-primary">Download for Windows</Link>
            <Link to="/features" className="text-link">See inside the app</Link>
          </div>
        </div>
      </section>
    </>
  );
}
