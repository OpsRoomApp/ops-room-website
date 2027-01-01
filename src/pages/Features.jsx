import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import './features.css';

const SCREENS = [
  {
    file: 'status-board-099.png',
    name: 'Status Board',
    line: 'The active flight, aircraft position and advisories in one place.',
    alt: 'OPS ROOM Status Board with a Lufthansa A320 flight from Frankfurt to Munich',
  },
  {
    file: 'live-map-099.png',
    name: 'Live Map',
    line: 'Ownship, VATSIM traffic, airports and airspace on one map.',
    alt: 'OPS ROOM Live Map with VATSIM layers and the ground route panel',
  },
  {
    file: 'crew-099.png',
    name: 'First officer',
    line: 'Four voices for push to talk, checklists and callouts.',
    alt: 'OPS ROOM Crew page with Iris, Miles, Rex and Sana',
    pro: true,
  },
  {
    file: 'cabin-sim.png',
    name: 'Cabin',
    line: 'Cabin crew and passengers follow the flight stage by stage.',
    alt: 'OPS ROOM cabin deck with the A20N seat plan and boarding stage',
    pro: true,
  },
  {
    file: 'career-099.png',
    name: 'Career',
    line: 'Ranks, contracts, type ratings and pay on one page.',
    alt: 'OPS ROOM Career page with rank, contract, type ratings and pay',
    pro: true,
  },
  {
    file: 'packs-099.png',
    name: 'Airline packs',
    line: 'Airline callouts, cabin announcements and backgrounds.',
    alt: 'OPS ROOM Theme and airline packs page',
  },
  {
    file: 'logbook-099.png',
    name: 'Logbook',
    line: 'Every flight recorded with landings, times and totals.',
    alt: 'OPS ROOM Logbook page with flight records and totals',
  },
  {
    file: 'black-box-099.png',
    name: 'Black Box',
    line: 'Record, scrub and export the flight data after every sector.',
    alt: 'OPS ROOM Black Box flight data recorder page',
  },
];

export default function Features() {
  return (
    <>
      <SEO
        title={PAGE_TITLES.features}
        description="Real OPS ROOM 0.99 screens: Status Board, Live Map, first officer, cabin, career, airline packs, logbook and Black Box."
        path="/features"
      />

      <section className="page mx-page">
        <div className="container">
          <div className="page-head">
            <h1>Inside the app.</h1>
            <p className="lead">Every screen is a real capture from OPS ROOM 0.99.</p>
          </div>

          <div className="mx-grid">
            {SCREENS.map((screen) => (
              <article className="mx-card" key={screen.file}>
                <figure className="mx-figure">
                  <img
                    src={shotWebp(screen.file, 800)}
                    srcSet={shotWebpSet(screen.file)}
                    sizes="(max-width: 900px) calc(100vw - 40px), 590px"
                    alt={screen.alt}
                    width={1600}
                    height={1000}
                    loading="lazy"
                    decoding="async"
                  />
                </figure>
                <div className="mx-card-body">
                  <h2>{screen.name}{screen.pro && <span>Pro</span>}</h2>
                  <p>{screen.line}</p>
                </div>
              </article>
            ))}
          </div>

          <div className="mx-close">
            <h2>Every VATSIM module is free.</h2>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/pro" className="text-link">See what Pro adds</Link>
            </div>
          </div>
        </div>
      </section>
    </>
  );
}
