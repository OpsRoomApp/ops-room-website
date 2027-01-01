import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import FirstOfficerChat from '../components/FirstOfficerChat.jsx';
import ChecklistDemo from '../components/ChecklistDemo.jsx';
import CockpitRadio from '../components/CockpitRadio.jsx';
import AirlineSwitcher from '../components/AirlineSwitcher.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import HomeLivePanel from '../components/HomeLivePanel.jsx';
import Reveal from '../components/Reveal.jsx';
import './home.css';
import './features.css';

const INDEX = [
  { id: 'fx-first-officer', n: '01', label: 'Talking first officer' },
  { id: 'fx-cabin', n: '02', label: 'Cabin simulation' },
  { id: 'fx-status', n: '03', label: 'Live status board' },
  { id: 'fx-airline', n: '04', label: 'Airline themes' },
  { id: 'fx-tools', n: '05', label: 'The rest of the EFB' },
  { id: 'fx-try', n: '06', label: 'Try it here' },
  { id: 'fx-live', n: '07', label: 'Live feeds' },
];

const SPEC_ROWS = [
  {
    name: 'Checklists and flows',
    line: 'Challenge and response items that follow the aircraft profile and flight phase.',
    tier: 'Free',
  },
  {
    name: 'Briefing',
    line: 'Weather, NOTAMs, fuel and operational notes on one page.',
    tier: 'Free',
  },
  {
    name: 'Dispatch',
    line: 'Loadsheet and NOTOC documents built from the flight plan.',
    tier: 'Free',
  },
  {
    name: 'Logbook',
    line: 'Flight records, landing rate, debrief and export files.',
    tier: 'Free, cloud sync on Pro',
  },
  {
    name: 'Career',
    line: 'Seven ranks, contracts, type ratings and pay that follows each landing.',
    tier: 'Pro',
  },
  {
    name: 'Flight Watch',
    line: 'Phase, altitude, speed and fuel as the flight moves.',
    tier: 'Free',
  },
  {
    name: 'Live FIDS and map',
    line: 'VATSIM departures, arrivals and traffic for any airport.',
    tier: 'Free',
  },
];

function Shot({ src, alt, className = '' }) {
  return (
    <figure className={`fx-shot ${className}`.trim()}>
      <img
        src={src}
        alt={alt}
        width={1600}
        height={1000}
        loading="lazy"
        decoding="async"
      />
    </figure>
  );
}

function Head({ n, tag, pro = false, id, title, line }) {
  return (
    <div className="fx-head">
      <p className="fx-kicker">
        <span className="fx-num">{n}</span>
        <span>{tag}</span>
        {pro ? <span className="fx-pro">Pro</span> : null}
      </p>
      <h2 id={id}>{title}</h2>
      {line ? <p className="fx-line">{line}</p> : null}
    </div>
  );
}

export default function Features() {
  return (
    <div className="fx-page">
      <SEO
        title={PAGE_TITLES.features}
        description="See how OPS ROOM works: the first officer answers with real voice, the real cabin screen, the live status board, four airline themes, checklists, briefing and live VATSIM feeds."
        path="/features"
      />

      <section className="fx-hero">
        <div className="container fx-hero-grid">
          <div className="fx-hero-copy">
            <p className="fx-eyebrow">OPS ROOM / features</p>
            <h1>Inside each <span className="tone-acc">system.</span></h1>
            <p className="fx-lead">
              Real screens from the current app. The first officer, cabin, status board
              and airline themes come first. The rest of the EFB follows.
            </p>
            <div className="fx-hero-actions">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/pro" className="text-link">See what Pro adds</Link>
            </div>
          </div>

          <nav className="fx-index" aria-label="Feature index">
            <p className="fx-index-title">On this page</p>
            <ol>
              {INDEX.map((item) => (
                <li key={item.id}>
                  <a href={`#${item.id}`}>
                    <span>{item.n}</span>
                    {item.label}
                  </a>
                </li>
              ))}
            </ol>
          </nav>
        </div>
      </section>

      <section className="fx-block fx-band" id="fx-first-officer" aria-labelledby="fx-fo-title">
        <div className="container">
          <Reveal>
            <Head
              n="01"
              id="fx-fo-title"
              tag="Talking first officer"
              pro
              title={<>Your first officer <span className="tone-acc">talks back.</span></>}
              line="Iris, Miles, Sana and Rex answer on push to talk, run callouts and remember your flights. Pick a question below to read the real reply and hear the real voice clip."
            />
          </Reveal>

          <div className="fx-fo-grid">
            <Reveal delay={80}>
              <FirstOfficerChat />
            </Reveal>
            <Reveal delay={140} className="fx-fo-side">
              <Shot
                src="/screenshots/r22-crew.webp"
                alt="OPS ROOM Crew page with Iris, Miles, Sana and Rex and the crew settings panel"
                className="fx-shot--crop"
              />
              <dl className="fx-mini-spec">
                <div><dt>Voices</dt><dd>Iris, Miles, Sana and Rex, each with their own lines</dd></div>
                <div><dt>Push to talk</dt><dd>Answer calls, checklists and casual questions</dd></div>
                <div><dt>Memory</dt><dd>Past flights stay in the replies</dd></div>
                <div><dt>Chemistry</dt><dd>Grows with hours and landings, and opens more lines</dd></div>
              </dl>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="fx-block fx-cabin" id="fx-cabin" aria-labelledby="fx-cabin-title">
        <div className="container">
          <Reveal>
            <Head
              n="02"
              id="fx-cabin-title"
              tag="Cabin simulation"
              pro
              title={<>The cabin moves <span className="tone-acc">with the flight.</span></>}
              line="This is the real Cabin screen. The seat plan, exits and cabin crew sit beside the passenger panel and the current cabin state."
            />
          </Reveal>

          <Reveal delay={100}>
            <Shot
              src="/screenshots/r22-cabin.webp"
              alt="OPS ROOM Cabin screen with the A320 seat plan, doors, cabin crew list and passenger panel"
              className="fx-shot--wide"
            />
          </Reveal>

          <Reveal delay={140}>
            <dl className="fx-cabin-spec">
              <div>
                <dt>Seat plan</dt>
                <dd>The aircraft layout with rows, seats and exits on one deck.</dd>
              </div>
              <div>
                <dt>Passenger panel</dt>
                <dd>Each passenger has a state, from boarding to seated and served.</dd>
              </div>
              <div>
                <dt>Cabin crew</dt>
                <dd>Crew positions and counts in the same view as the cabin.</dd>
              </div>
              <div>
                <dt>Cabin states</dt>
                <dd>Boarding, seated, service and landing follow the flight phase.</dd>
              </div>
            </dl>
          </Reveal>
        </div>
      </section>

      <section className="fx-block fx-band fx-board" id="fx-status" aria-labelledby="fx-status-title">
        <div className="container fx-board-grid">
          <Reveal className="fx-board-copy">
            <Head
              n="03"
              id="fx-status-title"
              tag="Live status board"
              title={<>The board is <span className="tone-acc">live.</span></>}
              line="One board for the flight plan, flight phase and live telemetry. It sits in the app and on the live panel, so the state of the flight stays in view."
            />
            <dl className="fx-mini-spec">
              <div><dt>Flight plan</dt><dd>Callsign, route, aircraft and scheduled times</dd></div>
              <div><dt>Telemetry</dt><dd>Altitude, speed, heading, fuel and vertical speed</dd></div>
              <div><dt>Phase</dt><dd>Taxi, climb, cruise, descent and approach</dd></div>
              <div><dt>Network</dt><dd>VATSIM traffic on the map and FIDS views</dd></div>
            </dl>
          </Reveal>
          <Reveal delay={120}>
            <Shot
              src="/screenshots/r22-status-board.webp"
              alt="OPS ROOM Status Board in the default graphite look"
              className="fx-shot--frame-r"
            />
          </Reveal>
        </div>
      </section>

      <section className="fx-block fx-livery" id="fx-airline" aria-labelledby="fx-airline-title">
        <div className="container">
          <Reveal>
            <Head
              n="04"
              id="fx-airline-title"
              tag="Airline themes"
              title={<>Four liveries, <span className="tone-acc">one app.</span></>}
              line="Type an airline ICAO on the Announcer page to override the airline in the flight plan. The accent, background and logo repaint across the app."
            />
          </Reveal>
          <Reveal delay={100}>
            <AirlineSwitcher />
          </Reveal>
          <Reveal delay={140}>
            <p className="fx-note">
              The four captures show the same board in the default look, Lufthansa, easyJet and
              Austrian. Airline packs in the library add more looks.
            </p>
          </Reveal>
        </div>
      </section>

      <section className="fx-block fx-tools" id="fx-tools" aria-labelledby="fx-tools-title">
        <div className="container">
          <Reveal>
            <Head
              n="05"
              id="fx-tools-title"
              tag="The rest of the EFB"
              title={<>The everyday <span className="tone-acc">tools.</span></>}
              line="Checklists, briefing, dispatch, logbook, career and flight watch are part of the same app and the same flight."
            />
          </Reveal>

          <div className="fx-tools-grid">
            <Reveal delay={80}>
              <div className="fx-table-wrap">
                <table className="fx-table">
                  <caption>Modules and what each one does</caption>
                  <thead>
                    <tr>
                      <th scope="col">Module</th>
                      <th scope="col">What it does</th>
                      <th scope="col">Tier</th>
                    </tr>
                  </thead>
                  <tbody>
                    {SPEC_ROWS.map((row) => (
                      <tr key={row.name}>
                        <th scope="row">{row.name}</th>
                        <td data-label="What it does">{row.line}</td>
                        <td data-label="Tier">{row.tier}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Reveal>

            <Reveal delay={140} className="fx-tools-figs">
              <Shot
                src="/screenshots/r22-briefing.webp"
                alt="OPS ROOM Briefing page with weather, NOTAMs, fuel and operational notes"
                className="fx-shot--small"
              />
              <Shot
                src="/screenshots/r22-career.webp"
                alt="OPS ROOM Career page with rank progress, contract details and pay totals"
                className="fx-shot--small fx-shot--offset"
              />
            </Reveal>
          </div>
        </div>
      </section>

      <section className="fx-block fx-band fx-try" id="fx-try" aria-labelledby="fx-try-title">
        <div className="container">
          <Reveal>
            <Head
              n="06"
              id="fx-try-title"
              tag="Try it in the browser"
              title={<>Two real pieces you can <span className="tone-acc">operate here.</span></>}
              line="Tick a real checklist profile, then play a real radio call and a cabin announcement from the app."
            />
          </Reveal>

          <div className="fx-try-grid">
            <Reveal delay={80}>
              <ChecklistDemo />
            </Reveal>
            <Reveal delay={140}>
              <CockpitRadio />
              <div className="fx-try-audio">
                <AnnouncementPlayer />
              </div>
            </Reveal>
          </div>
        </div>
      </section>

      <section className="fx-block fx-live" id="fx-live" aria-labelledby="fx-live-title">
        <div className="container fx-live-grid">
          <Reveal>
            <Head
              n="07"
              id="fx-live-title"
              tag="Live feeds"
              title={<>Live boards <span className="tone-acc">and traffic.</span></>}
              line="Search any airport for live VATSIM departures and arrivals. Open the map for traffic, airport surface and ground route. Both stay free."
            />
            <ul className="fx-list">
              <li><strong>VATSIM FIDS.</strong> Live departures and arrivals for any airport.</li>
              <li><strong>Live Map.</strong> Traffic, airport surface and ground route.</li>
              <li><strong>Status Board.</strong> Flight plan, phase and telemetry on one board.</li>
            </ul>
          </Reveal>
          <Reveal delay={120}>
            <HomeLivePanel />
          </Reveal>
        </div>
      </section>

      <section className="fx-close" aria-labelledby="fx-close-title">
        <div className="container fx-close-inner">
          <Reveal>
            <p className="fx-kicker"><span className="fx-num">08</span><span>Get the app</span></p>
            <h2 id="fx-close-title">Try it <span className="tone-acc">in the app.</span></h2>
            <p className="fx-close-line">
              Install the free app on Windows 10 or 11 and load a SimBrief flight.
              MSFS 2020, MSFS 2024 and X-Plane 12 are supported.
            </p>
            <div className="btn-row">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/pro" className="text-link">See what Pro adds</Link>
            </div>
          </Reveal>
        </div>
      </section>
    </div>
  );
}
