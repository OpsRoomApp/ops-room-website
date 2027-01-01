import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import { AIRLINE_LOGOS } from '../data/airlines.js';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import HomeLivePanel from '../components/HomeLivePanel.jsx';
import FirstOfficerChat from '../components/FirstOfficerChat.jsx';
import CabinBoard from '../components/CabinBoard.jsx';
import ChecklistDemo from '../components/ChecklistDemo.jsx';
import CockpitRadio from '../components/CockpitRadio.jsx';
import AirlineSwitcher from '../components/AirlineSwitcher.jsx';
import CareerRanks from '../components/CareerRanks.jsx';
import './home.css';

const NOTIFY_HREF = 'mailto:support@opsroom.live?subject=Tell%20me%20when%20Ops%20Room%20Pro%20opens&body=Please%20tell%20me%20when%20Ops%20Room%20Pro%20opens.';

function Shot({ file, alt, className = '' }) {
  return (
    <figure className={`hp-shot ${className}`}>
      <img
        src={shotWebp(file, 800)}
        srcSet={shotWebpSet(file)}
        sizes="(max-width: 1280px) calc(100vw - 40px), 1120px"
        alt={alt}
        width={1600}
        height={1000}
        loading="lazy"
        decoding="async"
      />
    </figure>
  );
}

function DirectShot({ src, alt, hero = false, className = '' }) {
  return (
    <figure className={`hp-shot ${className}`}>
      <img
        src={src}
        alt={alt}
        width={1440}
        height={900}
        loading={hero ? 'eager' : 'lazy'}
        fetchPriority={hero ? 'high' : undefined}
        decoding="async"
      />
    </figure>
  );
}

function SectionHead({ tag, pro = false, title, line, id }) {
  return (
    <div className="hp-head">
      <p className="hp-tag">{tag}{pro && <span>Pro</span>}</p>
      <h2 id={id}>{title}</h2>
      <p>{line}</p>
    </div>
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

      <section className="hp-hero" aria-labelledby="home-title">
        <div className="container">
          <div className="hp-hero-copy">
            <h1 id="home-title">Fly the whole flight.</h1>
            <p className="hp-lead">An EFB, a talking first officer and a cabin crew for MSFS 2020, MSFS 2024 and X-Plane 12.</p>
            <div className="hp-actions">
              <Link to="/download" className="btn btn-primary">Download free</Link>
              <Link to="/pro" className="text-link">See Pro</Link>
            </div>
            <p className="hp-note">Free on Windows 10 and 11. No account needed.</p>
          </div>
          <DirectShot
            hero
            src="/screenshots/no-airline-status-board.webp"
            alt="OPS ROOM Status Board in its default graphite theme"
            className="hp-hero-shot"
          />
        </div>
      </section>

      <section className="hp-logo-strip" aria-label="Airline liveries in OPS ROOM">
        <div className="container">
          <p className="hp-strip-label">Airline liveries in the app</p>
          <div className="hp-logo-row">
            {AIRLINE_LOGOS.map((airline) => (
              <span className="hp-logo" key={airline.code} title={airline.name}>
                <img src={`/logos/airlines/${airline.code}.png`} alt={`${airline.name} logo`} loading="lazy" decoding="async" />
              </span>
            ))}
          </div>
        </div>
      </section>

      <section className="hp-section" id="first-officer" aria-labelledby="fo-title">
        <div className="container">
          <SectionHead
            id="fo-title"
            tag="Talking first officer on board"
            pro
            title="Ask. Your first officer answers."
            line="Iris, Miles, Sana and Rex answer on push to talk and remember your flights. Type a question and try the chat."
          />
          <DirectShot
            src="/screenshots/lufthansa-crew.webp"
            alt="OPS ROOM Crew page with Iris, Miles, Sana and Rex and the crew settings panel"
          />
          <div className="hp-moment">
            <FirstOfficerChat />
          </div>
        </div>
      </section>

      <section className="hp-section hp-alt" id="cabin" aria-labelledby="cabin-title">
        <div className="container">
          <SectionHead
            id="cabin-title"
            tag="A cabin that moves with you"
            pro
            title="The cabin boards, serves and lands with you."
            line="Passengers fill the seats while cabin crew work the aisle. Tap a seat or board the cabin to watch the stage move."
          />
          <DirectShot
            src="/screenshots/lufthansa-cabin.webp"
            alt="OPS ROOM cabin deck with the A320 seat plan, exits, cabin crew and boarding stage"
          />
          <div className="hp-moment">
            <CabinBoard />
          </div>
        </div>
      </section>

      <section className="hp-section" id="radio" aria-labelledby="radio-title">
        <div className="container">
          <SectionHead
            id="radio-title"
            tag="Cockpit radio and cabin audio"
            title="Real voices from the flight deck."
            line="Play a real departure call from the app, then hear a real airline cabin announcement."
          />
          <Shot
            file="announcer-099.png"
            alt="OPS ROOM Announcer page with cabin crew, passengers and cabin service controls"
          />
          <div className="hp-moment">
            <CockpitRadio />
            <div className="hp-audio">
              <AnnouncementPlayer />
            </div>
          </div>
        </div>
      </section>

      <section className="hp-section hp-alt" id="airline-theme" aria-labelledby="theme-title">
        <div className="container">
          <SectionHead
            id="theme-title"
            tag="Airline themes and liveries"
            title="One app, four liveries."
            line="Switch from Lufthansa to easyJet or Austrian and watch the accent, background and logo repaint the app. Pick a look and a screen to see the real capture change."
          />
          <AirlineSwitcher />
        </div>
      </section>

      <section className="hp-section" id="checklist" aria-labelledby="checklist-title">
        <div className="container">
          <SectionHead
            id="checklist-title"
            tag="Checklists, flows and procedures"
            title="Checks that tick with the flight."
            line="Tick each item yourself or run the flow. The next step stays ready for departure."
          />
          <Shot
            file="briefing-098.png"
            alt="OPS ROOM Briefing page with weather, NOTAMs, fuel and operational briefing sections"
          />
          <div className="hp-moment">
            <ChecklistDemo />
          </div>
        </div>
      </section>

      <section className="hp-section hp-alt" id="career" aria-labelledby="career-title">
        <div className="container">
          <SectionHead
            id="career-title"
            tag="Career, ranks and pay"
            pro
            title="A career that follows every sector."
            line="Seven ranks, eight profiles and pay that grows with every landing. Move the hours slider to see the next gate."
          />
          <DirectShot
            src="/screenshots/lufthansa-career.webp"
            alt="OPS ROOM Career page with rank progress, pay totals and passenger experience"
          />
          <div className="hp-moment">
            <CareerRanks />
          </div>
        </div>
      </section>

      <section className="hp-section" id="live-panel" aria-labelledby="live-title">
        <div className="container">
          <SectionHead
            id="live-title"
            tag="Live board and FIDS"
            title="The board is live."
            line="Search any airport for live VATSIM departures and arrivals. The FIDS and live map are free forever."
          />
          <HomeLivePanel />
        </div>
      </section>

      <section className="hp-section hp-alt hp-pro" id="pro" aria-labelledby="pro-title">
        <div className="container">
          <div className="hp-pro-top">
            <div className="hp-head">
              <p className="hp-tag">Ops Room Pro licence</p>
              <h2 id="pro-title">Free is the full EFB. Pro adds the crew.</h2>
              <p>Four first officers, a working cabin, a career and 140 more airline packs. One licence, including VAT, paid once.</p>
            </div>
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
          </div>
          <Shot
            file="packs-099.png"
            alt="OPS ROOM Theme and airline packs page with theme packs, licence panel and airline background library"
          />
        </div>
      </section>

      <section className="hp-maker" aria-labelledby="maker-title">
        <div className="container hp-maker-inner">
          <img src="/opsroom-mark-256.png?v=2" alt="" width="64" height="64" loading="lazy" />
          <div>
            <p className="hp-tag">From the maker</p>
            <h2 id="maker-title">Built by Exzonom.</h2>
            <p>I built OPS ROOM for the flights I wanted to fly. Tell me what breaks or what you want next on Discord.</p>
            <div className="hp-actions">
              <Link to="/discord" className="text-link">Join the Discord</Link>
            </div>
          </div>
        </div>
      </section>

      <section className="hp-close" aria-labelledby="close-title">
        <div className="container hp-close-inner">
          <img src="/opsroom-mark-256.png?v=2" alt="" width="96" height="96" loading="lazy" />
          <div>
            <h2 id="close-title">Start with the free app.</h2>
            <p>Install on Windows 10 or 11 and load a SimBrief flight. MSFS 2020, MSFS 2024 and X-Plane 12 are supported.</p>
            <div className="hp-actions">
              <Link to="/download" className="btn btn-primary">Download for Windows</Link>
              <Link to="/getting-started" className="text-link">Setup guide</Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
