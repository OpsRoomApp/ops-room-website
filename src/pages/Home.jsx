import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { COMPARE_ROWS } from '../data/proOffer.js';
import FirstOfficerChat from '../components/FirstOfficerChat.jsx';
import AirlineSwitcher from '../components/AirlineSwitcher.jsx';
import HomeLivePanel from '../components/HomeLivePanel.jsx';
import Reveal from '../components/Reveal.jsx';
import './home.css';

const NOTIFY_HREF = 'mailto:support@opsroom.live?subject=Tell%20me%20when%20Ops%20Room%20Pro%20opens&body=Please%20tell%20me%20when%20Ops%20Room%20Pro%20opens.';

const COMPARE_PICK = ['First officer', 'Cabin', 'Pilot career', 'Airline packs', 'VATSIM features'];

function Shot({ src, alt, className = '', hero = false }) {
  return (
    <figure className={`hp-shot ${className}`.trim()}>
      <img
        src={src}
        alt={alt}
        width={1600}
        height={1000}
        loading={hero ? 'eager' : 'lazy'}
        fetchPriority={hero ? 'high' : undefined}
        decoding="async"
      />
    </figure>
  );
}

function Head({ id, tag, pro = false, title, line }) {
  return (
    <div className="hp-head">
      <p className="hp-tag">{tag}{pro && <span>Pro</span>}</p>
      <h2 id={id}>{title}</h2>
      {line ? <p>{line}</p> : null}
    </div>
  );
}

export default function Home() {
  return (
    <div className="home">
      <SEO
        title={PAGE_TITLES.home}
        description="Ops Room is a free EFB, checklist and VATSIM cockpit app for MSFS 2020, MSFS 2024 and X-Plane 12. Pro adds four talking first officers, a working cabin and a career."
        path="/"
      />

      <section className="hp-hero" aria-labelledby="home-title">
        <div className="container hp-hero-grid">
          <div className="hp-hero-copy">
            <p className="hp-eyebrow">OPS ROOM for MSFS and X-Plane 12</p>
            <h1 id="home-title">Fly the <span className="tone-acc">whole flight.</span></h1>
            <p className="hp-lead">An EFB, a talking first officer and a cabin crew for MSFS 2020, MSFS 2024 and X-Plane 12.</p>
            <div className="hp-actions">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              <Link to="/pro" className="text-link">See Pro</Link>
            </div>
            <p className="hp-note">Free on Windows 10 and 11. No account needed.</p>
          </div>
          <Reveal className="hp-hero-figure" delay={120}>
            <Shot
              hero
              src="/screenshots/r22-home.webp"
              alt="OPS ROOM Home screen with the module grid in the app"
              className="hp-shot--hero"
            />
          </Reveal>
        </div>
      </section>

      <section className="hp-section hp-call" id="first-officer" aria-labelledby="fo-title">
        <div className="container">
          <Reveal>
            <Head
              id="fo-title"
              tag="Talking first officer"
              pro
              title={<>Ask. Your first officer <span className="tone-acc">answers.</span></>}
              line="Iris, Miles, Sana and Rex work the radios, answer on push to talk and remember your flights. Five questions below play the real replies from the app."
            />
          </Reveal>
          <div className="hp-call-grid">
            <Reveal delay={80}>
              <Shot
                src="/screenshots/r22-crew.webp"
                alt="OPS ROOM Crew page with Iris, Miles, Sana and Rex and the crew settings panel"
                className="hp-shot--side"
              />
            </Reveal>
            <Reveal delay={160}>
              <FirstOfficerChat />
            </Reveal>
          </div>
          <Reveal className="hp-facts" delay={80}>
            <div><b>4</b><span>first officers, each with a voice and lines</span></div>
            <div><b>7</b><span>aircraft systems on push to talk</span></div>
            <div><b>Memory</b><span>real past flights in the replies</span></div>
            <div><b>Hush</b><span>quiets the FO on the ground or on request</span></div>
          </Reveal>
        </div>
      </section>

      <section className="hp-section hp-cabin" id="cabin" aria-labelledby="cabin-title">
        <div className="container hp-cabin-grid">
          <div className="hp-cabin-copy">
            <Reveal>
              <Head
                id="cabin-title"
                tag="Cabin simulation"
                pro
                title={<>The cabin boards, serves <span className="tone-acc">and lands with you.</span></>}
                line="The Cabin screen is part of the app, not a web toy. The seat plan, exits and cabin crew sit beside the passenger panel and the current cabin state."
              />
            </Reveal>
            <Reveal delay={80}>
              <ul className="hp-list">
                <li><strong>Seat plan and exits.</strong> The real aircraft layout with doors and cabin crew positions.</li>
                <li><strong>Passenger panel.</strong> Each seat has a passenger state, from boarding to seated and served.</li>
                <li><strong>Cabin states.</strong> Boarding, seated, service and landing move as the flight moves.</li>
                <li><strong>Cabin audio.</strong> The Announcer page plays the real cabin crew and PA calls.</li>
              </ul>
            </Reveal>
            <Reveal delay={140}>
              <p className="hp-inline-link"><Link to="/features#fx-cabin" className="text-link">See the cabin on the features page</Link></p>
            </Reveal>
          </div>
          <Reveal delay={120} className="hp-cabin-figure">
            <Shot
              src="/screenshots/r22-cabin.webp"
              alt="OPS ROOM Cabin screen with the real seat plan, exits, cabin crew and passenger panel"
              className="hp-shot--bleed"
            />
          </Reveal>
        </div>
      </section>

      <section className="hp-section hp-alt hp-livery" id="airline-theme" aria-labelledby="theme-title">
        <div className="container">
          <Reveal>
            <Head
              id="theme-title"
              tag="Airline themes"
              title={<>One app, <span className="tone-acc">four real looks.</span></>}
              line="The app repaints its accent, background and logo to match the airline. Type an ICAO on the Announcer page to override the airline in the flight plan."
            />
          </Reveal>
          <Reveal delay={100}>
            <AirlineSwitcher />
          </Reveal>
          <Reveal delay={160}>
            <dl className="hp-spec">
              <div><dt>Applies from</dt><dd>The airline in the flight plan, or an ICAO typed on the Announcer page</dd></div>
              <div><dt>What changes</dt><dd>Accent colour, background and airline logo across the app</dd></div>
              <div><dt>Packs</dt><dd>146 airline packs in the library. 6 are free, 140 come with Pro</dd></div>
            </dl>
          </Reveal>
        </div>
      </section>

      <section className="hp-section hp-live-section" id="live-panel" aria-labelledby="live-title">
        <div className="container hp-live-grid">
          <div>
            <Reveal>
              <Head
                id="live-title"
                tag="Live ATC and FIDS"
                title={<>The board is <span className="tone-acc">live.</span></>}
                line="Search any airport for live VATSIM departures and arrivals. The FIDS, live map and network view stay free."
              />
            </Reveal>
            <Reveal delay={80}>
              <ul className="hp-list hp-list--tight">
                <li><strong>VATSIM FIDS.</strong> Live departures and arrivals for any airport.</li>
                <li><strong>Live Map.</strong> Traffic, airport surface and ground route.</li>
                <li><strong>Status Board.</strong> Flight plan, telemetry and phase on one board.</li>
              </ul>
            </Reveal>
          </div>
          <Reveal delay={120}>
            <HomeLivePanel />
          </Reveal>
        </div>
      </section>

      <section className="hp-section hp-rest" id="efb" aria-labelledby="efb-title">
        <div className="container">
          <Reveal>
            <Head
              id="efb-title"
              tag="The rest of the EFB"
              title={<>Everything else on board <span className="tone-acc">stays free.</span></>}
              line="Checklists, briefing, dispatch, logbook and the flight watch are part of the free app. No account is needed."
            />
          </Reveal>
          <div className="hp-rest-grid">
            <Reveal delay={80}>
              <dl className="hp-spec hp-spec--rows">
                <div><dt>Checklists and flows</dt><dd>Challenge and response items that follow the aircraft profile and phase.</dd></div>
                <div><dt>Briefing</dt><dd>Weather, NOTAMs, fuel and operational notes on one page.</dd></div>
                <div><dt>Dispatch</dt><dd>Loadsheet and NOTOC documents from the flight plan.</dd></div>
                <div><dt>Logbook</dt><dd>Flight records, landing rate, debrief and CSV, JSON and PDF export.</dd></div>
                <div><dt>Career</dt><dd>Seven ranks, contracts, type ratings and pay that follows each landing.</dd></div>
                <div><dt>Flight Watch</dt><dd>Phase, altitude, speed and fuel as the flight moves.</dd></div>
              </dl>
            </Reveal>
            <Reveal delay={140} className="hp-rest-figs">
              <Shot
                src="/screenshots/r22-briefing.webp"
                alt="OPS ROOM Briefing page with weather, NOTAMs, fuel and operational sections"
                className="hp-shot--stack"
              />
              <Shot
                src="/screenshots/r22-career.webp"
                alt="OPS ROOM Career page with rank progress, pay totals and type ratings"
                className="hp-shot--offset"
              />
            </Reveal>
          </div>
        </div>
      </section>

      <section className="hp-section hp-alt hp-pro" id="pro" aria-labelledby="pro-title">
        <div className="container">
          <div className="hp-pro-top">
            <Reveal>
              <div className="hp-head">
                <p className="hp-tag">Ops Room Pro licence</p>
                <h2 id="pro-title">Free is the full EFB. <span className="tone-acc">Pro adds the crew.</span></h2>
                <p>Four first officers, a working cabin, a career and 140 more airline packs. One licence, including VAT, paid once.</p>
              </div>
            </Reveal>
            <Reveal delay={100}>
              <aside className="hp-price" aria-label="Ops Room Pro price and availability">
                <p className="hp-price-label">One-time licence price</p>
                <p className="hp-price-amount"><span>€</span>24.99</p>
                <p className="hp-price-note">Including VAT, paid once.</p>
                <p className="hp-price-small">Coming soon. Up to 6 PCs, works offline for 14 days.</p>
                <div className="hp-price-actions">
                  <a href={NOTIFY_HREF} className="btn btn-primary">Email me when Pro opens</a>
                  <Link to="/pro" className="text-link">See what Pro adds</Link>
                </div>
              </aside>
            </Reveal>
          </div>
          <Reveal delay={120}>
            <div className="hp-compare-wrap">
              <table className="hp-compare">
                <caption>Free and Pro, side by side</caption>
                <thead>
                  <tr><th scope="col">Feature</th><th scope="col">Free</th><th scope="col">Pro</th></tr>
                </thead>
                <tbody>
                  {COMPARE_ROWS.filter((row) => COMPARE_PICK.includes(row.label)).map((row) => (
                    <tr key={row.label}>
                      <th scope="row">{row.label}</th>
                      <td data-label="Free">{row.free}</td>
                      <td data-label="Pro">{row.pro}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Reveal>
          <Reveal delay={140}>
            <Shot
              src="/screenshots/r22-packs.webp"
              alt="OPS ROOM Theme and airline packs page with theme packs and the airline background library"
              className="hp-shot--packs"
            />
          </Reveal>
        </div>
      </section>

      <section className="hp-maker" aria-labelledby="maker-title">
        <div className="container hp-maker-inner">
          <img src="/opsroom-mark-256.png?v=2" alt="" width="56" height="56" loading="lazy" />
          <Reveal>
            <p className="hp-tag">From the maker</p>
            <h2 id="maker-title">Built by <span className="tone-acc">exzonom.</span></h2>
            <p>I fly in MSFS and X-Plane. I built OPS ROOM for my own flights: one place for the status board, briefing, cabin and radios. Every build gets tested in the sim before it ships. If something breaks, tell me on Discord and I will fix it.</p>
            <div className="hp-actions">
              <Link to="/discord" className="text-link">Join the Discord</Link>
            </div>
          </Reveal>
        </div>
      </section>

      <section className="hp-close" aria-labelledby="close-title">
        <div className="container hp-close-inner">
          <img src="/opsroom-mark-256.png?v=2" alt="" width="84" height="84" loading="lazy" />
          <Reveal>
            <h2 id="close-title">Start with <span className="tone-acc">the free app.</span></h2>
            <p>Install on Windows 10 or 11 and load a SimBrief flight. MSFS 2020, MSFS 2024 and X-Plane 12 are supported.</p>
            <div className="hp-actions">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/getting-started" className="text-link">Setup guide</Link>
            </div>
          </Reveal>
        </div>
      </section>
    </div>
  );
}
