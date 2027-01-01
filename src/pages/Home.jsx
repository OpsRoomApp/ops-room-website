import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import HearTheCrew from '../components/HearTheCrew.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import HomeLivePanel from '../components/HomeLivePanel.jsx';
import { PRICE_EUR, FREE_PACKS, PRO_PACK_COUNT } from '../data/proOffer.js';
import { PACK_COUNT } from '../data/packs.js';
import './home.css';

/* OPS ROOM home page, round 17 (2027-01-01).
   Warm near-black and cream, one amber accent, flat surfaces and one grid.
   Order: hero, first officer and chemistry, what it does, cabin, crew audio,
   career, airline packs, live panel, Pro, download. No mockups. */

const FEATURE_GROUPS = [
  {
    name: 'Flight deck',
    tag: 'Free',
    line: 'Status Board, Flight Watch, Performance, Runway Awareness, Network / Comms, Map, Datalink and Procedures.',
  },
  {
    name: 'Plan and review',
    tag: 'Free',
    line: 'Dispatch plans the route and fuel. Briefing holds the OFP, weather and charts. Scratchpad, Logbook and Black Box keep the rest.',
  },
  {
    name: 'Cabin and ground',
    tag: 'Free and Pro',
    line: 'Announcer plays local cabin PAs for free. Ground Control runs services and the turn. Cabin crew, passengers and the cabin score are Pro.',
  },
  {
    name: 'First officer',
    tag: 'Pro',
    line: 'Iris, Miles, Sana and Rex talk with you on push to talk, run checklists and callouts, and remember the hours you fly together.',
  },
  {
    name: 'Career and airline packs',
    tag: 'Pro',
    line: 'Seven ranks from Cadet to Check Captain, up to eight profiles, contracts, payslips and type ratings. 140 more airline packs.',
  },
  {
    name: 'VATSIM',
    tag: 'Free forever',
    line: 'FIDS, Network / Comms, Live Map, Datalink, Ground Control and Runway Awareness stay free. No account needed.',
  },
];

const CHEMISTRY_STAGES = [
  { name: 'Newcomer', when: 'Start', line: 'Formal. They are still learning how you fly.' },
  { name: 'Regular', when: '1 point', line: 'Friendlier. The cockpit feels less quiet.' },
  { name: 'Trusted', when: '5 points', line: 'Warm. They may use your call name.' },
  { name: 'Partner', when: '20 points', line: 'Casual. Iris or Sana can offer to set the landing lights.' },
];

/* Real fallback lines from data/first_officer_characters.json for the weather question. */
const FO_EXCHANGES = [
  { name: 'Iris', line: 'Weather is on the briefing page; I will call any change.' },
  { name: 'Miles', line: "Weather is on the briefing page. I'll call it if it matters." },
  { name: 'Sana', line: 'Weather is on the briefing page. I will call any change clearly.' },
  { name: 'Rex', line: 'Weather is on the briefing page. Changes will be called.' },
];

const PRO_POINTS = [
  'Four first officers with cloud voices, push to talk, callouts and chemistry',
  'Cabin crew, passengers, a service timeline and a PA score',
  '140 more airline packs',
  'Career with 8 profiles, 7 ranks, contracts, payslips and type ratings',
  'Cloud logbook and sync, fleet hangar, GSX automation and taxi guidance',
  'OBS overlays, live flight page and Black Box MP4 clips up to 5 minutes',
];

const NOTIFY_HREF = 'mailto:support@opsroom.live?subject=Tell%20me%20when%20Ops%20Room%20Pro%20opens&body=Please%20tell%20me%20when%20Ops%20Room%20Pro%20opens.';

function Shot({ file, alt, caption, hero = false, className = '' }) {
  return (
    <figure className={`home-shot ${className}`}>
      <img
        src={shotWebp(file, 800)}
        srcSet={shotWebpSet(file)}
        sizes={hero ? '(max-width: 960px) calc(100vw - 40px), 560px' : '(max-width: 960px) calc(100vw - 40px), 560px'}
        alt={alt}
        width={1600}
        height={1000}
        loading={hero ? 'eager' : 'lazy'}
        fetchPriority={hero ? 'high' : undefined}
        decoding="async"
      />
      {caption ? <figcaption>{caption}</figcaption> : null}
    </figure>
  );
}

export default function Home() {
  return (
    <div className="home">
      <SEO
        title={PAGE_TITLES.home}
        description="Ops Room is a free EFB, checklist and VATSIM cockpit app for MSFS 2020, MSFS 2024 and X-Plane 12. Pro adds four talking first officers, a working cabin and a flying career."
        path="/"
      />

      <section className="home-hero" aria-labelledby="home-title">
        <div className="container home-hero-grid">
          <div className="home-hero-copy">
            <p className="home-brand-line">Flight simulator EFB and crew for MSFS 2020, MSFS 2024 and X-Plane 12</p>
            <h1 id="home-title">Your EFB, first officer and cabin crew.</h1>
            <p className="home-hero-lead">
              Ops Room is a cockpit app that stays with you from the first checklist to shutdown. Run your flight, talk to your first officer, work the cabin and land with a full logbook.
            </p>
            <div className="home-actions">
              <Link to="/download" className="home-btn home-btn--primary">Download for Windows</Link>
              <a href="#pro" className="home-btn home-btn--secondary">See what Pro adds</a>
            </div>
            <p className="home-hero-note">Free on Windows 10 and 11. No account needed.</p>
          </div>
          <Shot
            hero
            file="status-board-099.png"
            alt="OPS ROOM Status Board with a Lufthansa A320 flight loaded from Frankfurt to Munich"
            caption="Status Board in OPS ROOM 0.99. Real app screen with a sample flight loaded."
          />
        </div>
      </section>

      <section className="home-section home-fo" id="first-officer" aria-labelledby="fo-title">
        <div className="container">
          <div className="home-fo-layout">
            <div className="home-fo-copy">
              <p className="home-label">First officer <span className="home-tag">Pro</span></p>
              <h2 id="fo-title">Talk to your first officer about anything.</h2>
              <p className="home-lead">
                A long cruise is quiet. Other addons sit silent. Ops Room puts a first officer beside you who answers on push to talk, runs the checklists and callouts, and remembers the hours you fly together.
              </p>
              <p>
                No other flight sim addon gives you a first officer who talks with you and keeps a memory of your flights. The free app includes a crew preview. Pro opens all four voices and push to talk.
              </p>

              <div className="home-fo-text">
                <h3>Ask anything.</h3>
                <p>
                  Ask about the flight, the weather, the fuel, your landing, or something with nothing to do with flying. They answer in their own voice, and they can run the aircraft while you fly.
                </p>
              </div>

              <div className="home-fo-text">
                <h3>Chemistry grows with every flight.</h3>
                <p>
                  Real time together, flights, landings, landing quality and time in the airline move chemistry up. Each stage changes how they speak to you and unlocks more roasts and personal lines.
                </p>
                <ol className="home-chem">
                  {CHEMISTRY_STAGES.map((stage) => (
                    <li key={stage.name}>
                      <span className="home-chem-name">{stage.name}</span>
                      <span className="home-chem-when">{stage.when}</span>
                      <span className="home-chem-line">{stage.line}</span>
                    </li>
                  ))}
                </ol>
                <p className="home-small">
                  Chemistry keeps real memories of past flights: your first flight, a rough landing, a go-around. Core callouts and checklists never depend on it.
                </p>
              </div>
            </div>

            <Shot
              file="crew-099.png"
              alt="OPS ROOM Crew page with Iris, Miles, Rex and Sana, their portraits and the Pro crew features"
              caption="Crew page in OPS ROOM 0.99. Free shows the preview. Pro opens the full roster."
            />
          </div>

          <div className="home-exchanges">
            <p className="home-exchanges-label">You ask about the weather. Four real replies from the app.</p>
            <ul className="home-exchange-list">
              {FO_EXCHANGES.map((item) => (
                <li key={item.name}>
                  <span className="home-exchange-name">{item.name}</span>
                  <p>&ldquo;{item.line}&rdquo;</p>
                </li>
              ))}
            </ul>
          </div>

          <div className="home-crew">
            <div className="home-crew-head">
              <h3>Meet Iris, Miles, Sana and Rex.</h3>
              <p>Two clips each, recorded in the app: an intro and a short radio call.</p>
            </div>
            <HearTheCrew />
          </div>
        </div>
      </section>

      <section className="home-section home-does" id="features" aria-labelledby="features-title">
        <div className="container">
          <div className="home-head">
            <div>
              <h2 id="features-title">What Ops Room does.</h2>
              <p>One app, one flight, from the first checklist to the logbook entry.</p>
            </div>
            <Link to="/features" className="home-text-link">Open the full module list</Link>
          </div>
          <ul className="home-groups">
            {FEATURE_GROUPS.map((group) => (
              <li key={group.name} className="home-group">
                <div className="home-group-name">
                  <h3>{group.name}</h3>
                  <span className="home-tag">{group.tag}</span>
                </div>
                <p>{group.line}</p>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="home-section home-cabin" id="cabin" aria-labelledby="cabin-title">
        <div className="container home-cabin-grid">
          <Shot
            file="cabin-sim.png"
            alt="OPS ROOM cabin deck with the A20N seat plan, exits, cabin crew and boarding stage during boarding"
            caption="Cabin deck in OPS ROOM 0.99. The cabin plan, crew and passenger stages follow the flight."
          />
          <div>
            <p className="home-label">Cabin <span className="home-tag">Pro</span></p>
            <h2 id="cabin-title">The cabin runs while you fly.</h2>
            <p className="home-lead">
              Cabin crew greet passengers, walk the aisle and run the service. Passengers board, find their seat and leave. The cabin moves with your flight instead of sitting still behind a menu.
            </p>
            <ul className="home-facts">
              <li>Seat map, cabin crew and passengers follow boarding and deboarding.</li>
              <li>Service timeline, PA score, seatbelt sign and special passengers.</li>
              <li>PA announcements, boarding music and airline packs play in the cabin.</li>
              <li>Ground services, fuel, catering and water run from Ground Control.</li>
            </ul>
            <p className="home-small">
              The local announcer is free. Cabin crew, passengers, the service timeline and the PA score are Pro. GSX automation and X-Plane turnaround are Pro.
            </p>
          </div>
        </div>
      </section>

      <section className="home-section home-career" id="career" aria-labelledby="career-title">
        <div className="container home-career-grid">
          <div>
            <p className="home-label">Career <span className="home-tag">Pro</span></p>
            <h2 id="career-title">A career that follows the sector.</h2>
            <p className="home-lead">
              Create a pilot, pick an airline and a rank, dispatch a route the airline really flies, then load it in SimBrief. Every sector goes into your logbook with landings, times and pay.
            </p>
            <p>
              Seven ranks from Cadet to Check Captain. Up to eight profiles, contracts, duty lines, payslips and type ratings. The fleet hangar tracks each airframe and its service costs.
            </p>
            <Link to="/features" className="home-text-link">See the career and modules</Link>
          </div>
          <Shot
            file="career-099.png"
            alt="OPS ROOM Career page with Cadet rank, airline contract, type ratings and payslip totals"
            caption="Career in OPS ROOM 0.99. Rank, contract, type ratings and pay on one page."
          />
        </div>
      </section>

      <section className="home-section home-packs" id="airline-packs" aria-labelledby="packs-title">
        <div className="container home-packs-grid">
          <div>
            <h2 id="packs-title">Airline packs.</h2>
            <p className="home-packs-count"><strong>{PACK_COUNT}</strong> packs in the library. <strong>{FREE_PACKS.length}</strong> are free. <strong>{PRO_PACK_COUNT}</strong> come with Pro.</p>
            <p className="home-lead">
              Airline callouts, cabin announcements and airline backgrounds. Pick an airline code and press a row to hear a real clip from the pack.
            </p>
            <p className="home-small">Free packs: {FREE_PACKS.join(', ')}.</p>
            <Link to="/airline-packs" className="home-text-link">See the pack library</Link>
          </div>
          <div className="home-packs-player">
            <AnnouncementPlayer />
          </div>
        </div>
      </section>

      <section className="home-section home-live-section" id="live-panel" aria-labelledby="live-title">
        <div className="container">
          <div className="home-head">
            <div>
              <h2 id="live-title">The board is live.</h2>
              <p>VATSIM FIDS, Status Board and Live Map. The FIDS and map use live feeds where available; sample flights are marked.</p>
            </div>
            <Link to="/demo" className="home-text-link">Open the live demo</Link>
          </div>
          <HomeLivePanel />
        </div>
      </section>

      <section className="home-section home-pro" id="pro" aria-labelledby="pro-title">
        <div className="container home-pro-grid">
          <div>
            <p className="home-label">Ops Room Pro</p>
            <h2 id="pro-title">Free is a full app. Pro is the full cockpit.</h2>
            <p className="home-lead">
              The free app covers the EFB, charts, briefings, procedures, checklists, Status Board, live map, VATSIM tools and a crew preview. Pro adds the voices, the working cabin and the career.
            </p>
            <ul className="home-pro-list">
              {PRO_POINTS.map((line) => <li key={line}>{line}</li>)}
            </ul>
          </div>
          <aside className="home-price" aria-label="Ops Room Pro price and availability">
            <p className="home-price-label">One-time licence</p>
            <p className="home-price-amount"><span>&euro;</span>{PRICE_EUR}</p>
            <p className="home-price-note">Including VAT. Paid once, not a subscription.</p>
            <p className="home-price-small">Up to 6 PCs. Works offline for 14 days.</p>
            <div className="home-price-state">
              <p className="home-soon">Coming soon</p>
              <p>Checkout is not open yet. Nothing is charged today.</p>
              <a href={NOTIFY_HREF} className="home-btn home-btn--secondary">Email me when Pro opens</a>
              <Link to="/pro" className="home-text-link">See what Pro adds</Link>
            </div>
          </aside>
        </div>
      </section>

      <section className="home-cta" aria-labelledby="cta-title">
        <div className="container home-cta-inner">
          <div>
            <h2 id="cta-title">Start with the free app.</h2>
            <p>Install it on Windows 10 or 11, load a SimBrief flight and fly. MSFS 2020, MSFS 2024 and X-Plane 12 are supported.</p>
          </div>
          <div className="home-cta-actions">
            <Link to="/download" className="home-btn home-btn--primary">Download for Windows</Link>
            <Link to="/getting-started" className="home-text-link">Setup guide</Link>
          </div>
        </div>
      </section>
    </div>
  );
}
