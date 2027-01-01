import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import './flight-story.css';

const PHASES = [
  {
    n: 1,
    label: 'Plan',
    title: 'The flight starts on the Status Board.',
    line: 'Load a SimBrief plan and the route, fuel and aircraft are ready for the flight.',
    file: '/screenshots/r22-status-board.webp',
    alt: 'OPS ROOM Status Board in the default graphite look',
  },
  {
    n: 2,
    label: 'Board',
    title: 'The cabin fills before pushback.',
    line: 'Passengers board, crew work the aisle and the service follows the flight stage.',
    file: '/screenshots/r22-cabin.webp',
    alt: 'OPS ROOM Cabin screen with the A320 seat plan, passenger panel and cabin crew',
  },
  {
    n: 3,
    label: 'Fly',
    title: 'The map and the board keep pace.',
    line: 'Live Map shows ownship, traffic and the airport. Status Board keeps the active flight in view.',
    file: '/screenshots/r22-live-map.webp',
    alt: 'OPS ROOM Live Map with VATSIM layers and the ground route panel',
  },
  {
    n: 4,
    label: 'Talk',
    title: 'Your first officer is on the radio.',
    line: 'Ask about the weather or the fuel. They answer on push to talk and remember the flight.',
    file: '/screenshots/r22-crew.webp',
    alt: 'OPS ROOM Crew page with Iris, Miles, Rex and Sana',
  },
  {
    n: 5,
    label: 'Land',
    title: 'Every landing goes into the recorder.',
    line: 'Black Box records the flight data and keeps it ready to scrub and export.',
    file: '/screenshots/r22-black-box.webp',
    alt: 'OPS ROOM Black Box flight data recorder page',
  },
  {
    n: 6,
    label: 'Log',
    title: 'The flight closes itself out.',
    line: 'The logbook gets the route, aircraft, times, landings and totals for the next sector.',
    file: '/screenshots/r22-logbook.webp',
    alt: 'OPS ROOM Logbook page with flight records and totals',
  },
];

export default function FlightStory() {
  return (
    <div className="fs">
      <SEO
        title="One flight, from first plan to landing | OPS ROOM"
        description="Follow one flight through OPS ROOM, from the plan to the logbook, with real screens from the current build."
        path="/flight"
      />

      <section className="page fs-page">
        <div className="container">
          <div className="page-head">
            <h1>One flight, start to finish.</h1>
            <p className="lead">Six real screens from the current build.</p>
          </div>

          <div className="fs-list">
            {PHASES.map((phase, index) => (
              <article className={`fs-phase${index % 2 === 1 ? ' fs-phase--flip' : ''}`} key={phase.n} id={`phase-${phase.n}`}>
                <div className="fs-copy">
                  <p className="fs-num">{String(phase.n).padStart(2, '0')} <span>{phase.label}</span></p>
                  <h2>{phase.title}</h2>
                  <p>{phase.line}</p>
                </div>
                <figure className="fs-shot">
                  <img
                    src={phase.file}
                    sizes="(max-width: 900px) calc(100vw - 40px), 560px"
                    alt={phase.alt}
                    width={1600}
                    height={1000}
                    loading={phase.n === 1 ? 'eager' : 'lazy'}
                    decoding="async"
                  />
                </figure>
              </article>
            ))}
          </div>

          <div className="fs-next">
            <h2>Fly it yourself.</h2>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/features" className="text-link">Inside the app</Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
