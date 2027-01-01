import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import { shotWebp, shotWebpSet } from '../config/shots.js';
import HearTheCrew from '../components/HearTheCrew.jsx';
import AnnouncementPlayer from '../components/AnnouncementPlayer.jsx';
import HomeLivePanel from '../components/HomeLivePanel.jsx';
import './home.css';

const NOTIFY_HREF = 'mailto:support@opsroom.live?subject=Tell%20me%20when%20Ops%20Room%20Pro%20opens&body=Please%20tell%20me%20when%20Ops%20Room%20Pro%20opens.';

function Shot({ file, alt, hero = false, className = '' }) {
  return (
    <figure className={`hp-shot ${className}`}>
      <img
        src={shotWebp(file, hero ? 1600 : 800)}
        srcSet={shotWebpSet(file)}
        sizes="(max-width: 1280px) calc(100vw - 40px), 1180px"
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
          <Shot
            hero
            file="status-board-099.png"
            alt="OPS ROOM Status Board with a Lufthansa A320 flight loaded from Frankfurt to Munich"
          />
        </div>
      </section>

      <section className="hp-section" id="first-officer" aria-labelledby="fo-title">
        <div className="container">
          <div className="hp-head">
            <p className="hp-tag">Talking first officer <span>Pro</span></p>
            <h2 id="fo-title">Your first officer talks back.</h2>
            <p>Ask about the weather, the fuel or your landing. Iris, Miles, Sana and Rex answer on push to talk and remember your flights.</p>
          </div>
          <Shot
            file="crew-099.png"
            alt="OPS ROOM Crew page with Iris, Miles, Rex and Sana, their portraits and the Pro crew features"
          />
          <div className="hp-audio">
            <HearTheCrew />
          </div>
        </div>
      </section>

      <section className="hp-section hp-alt" id="cabin" aria-labelledby="cabin-title">
        <div className="container">
          <div className="hp-head">
            <p className="hp-tag">Cabin that moves <span>Pro</span></p>
            <h2 id="cabin-title">The cabin moves while you fly.</h2>
            <p>Passengers board and leave while crew work the aisle. The cabin follows the flight from cold and dark to shutdown.</p>
          </div>
          <Shot
            file="cabin-sim.png"
            alt="OPS ROOM cabin deck with the A20N seat plan, exits, cabin crew and boarding stage during boarding"
          />
        </div>
      </section>

      <section className="hp-section" id="career" aria-labelledby="career-title">
        <div className="container">
          <div className="hp-head">
            <p className="hp-tag">Career that follows <span>Pro</span></p>
            <h2 id="career-title">A career that follows the sector.</h2>
            <p>Pick an airline and a rank, then fly its routes. Pay, contracts and type ratings update after every landing.</p>
          </div>
          <Shot
            file="career-099.png"
            alt="OPS ROOM Career page with Cadet rank, airline contract, type ratings and payslip totals"
          />
        </div>
      </section>

      <section className="hp-section hp-alt" id="live-panel" aria-labelledby="live-title">
        <div className="container">
          <div className="hp-head">
            <p className="hp-tag">Live board and FIDS</p>
            <h2 id="live-title">The board is live.</h2>
            <p>Search any airport for VATSIM departures and arrivals. The FIDS, live map and VATSIM tools are free forever.</p>
          </div>
          <HomeLivePanel />
        </div>
      </section>

      <section className="hp-section" id="airline-packs" aria-labelledby="packs-title">
        <div className="container">
          <div className="hp-head">
            <p className="hp-tag">Airline cabin announcement packs</p>
            <h2 id="packs-title">Every airline has its own voice.</h2>
            <p>Pick an airline code and hear a real cabin announcement. Six packs are free and 140 more come with Pro.</p>
          </div>
          <Shot
            file="packs-099.png"
            alt="OPS ROOM Theme and airline packs page with the theme pack list and licence box"
          />
          <div className="hp-audio hp-audio--packs">
            <AnnouncementPlayer />
          </div>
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
            file="announcer-099.png"
            alt="OPS ROOM Announcer page with Cabin crew and passengers, Cabin service timeline and announcement controls"
          />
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
