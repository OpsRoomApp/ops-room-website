import SEO from '../components/SEO.jsx';
import './secondary-a.css';

export default function Privacy() {
  return (
    <>
      <SEO title="Privacy Policy: OPS ROOM" description="OPS ROOM privacy policy - what the desktop app and website collect, store, and transmit, and the rights you have over your data." path="/privacy" />

      <section className="page">
        <div className="container container--narrow">
          <div className="page-head">
            <h1>Privacy Policy</h1>
                            <p className="lead">Last updated: December 2026</p>
          </div>

          <div className="prose privacy-body">

            <div className="privacy-section">
              <h2>1. Who we are</h2>
              <p>
                This policy explains how OPS ROOM ("we", "us", "our") collects, uses, stores and protects
                information when you use the OPS ROOM desktop application ("the app") or the public website
                at <code>opsroom.live</code> ("the website"). We are the data controller for the purposes of
                the UK GDPR and the EU General Data Protection Regulation.
              </p>
              <p>
                Contact: <code>support@opsroom.live</code>. We will respond to privacy requests within
                30 days.
              </p>
            </div>

            <div className="privacy-section">
              <h2>2. The short version</h2>
              <ul>
                <li>OPS ROOM is a <strong>local-first</strong> application. Your flight data, logbook,
                  recordings, and configuration live on your machine - not on our servers.</li>
                <li>We do not sell, rent or trade personal data. We do not run advertising.</li>
                <li>We collect only what is needed to run the service: bug reports you choose to send,
                  support messages you submit, and aggregated download statistics.</li>
                <li>Third-party integrations (VATSIM, SimBrief, Hoppie, and others) are all <strong>opt-in</strong>.</li>
              </ul>
            </div>

            <div className="privacy-section">
              <h2>3. The desktop application</h2>
              <p>
                The app runs entirely on your Windows machine and reads simulator data directly from
                FSUIPC and SimConnect. <strong>Flight data, telemetry, logbook entries, Black Box
                recordings, and settings are stored locally</strong> in the OPS ROOM application data
                directory and are never uploaded automatically.
              </p>
              <p>
                Removing the application data folder (or uninstalling with the "remove data" option)
                deletes this local data. We do not keep a copy.
              </p>
            </div>

            <div className="privacy-section">
              <h2>4. What the app transmits</h2>
              <h3 style={{ marginTop: '1rem' }}>4.1 Update checks</h3>
              <p>
                On startup, the app checks our update service for a new version.
                This is a standard HTTP request that may expose your IP address to us (or to our hosting
                provider) and, if our primary server is unreachable, to a hosted fallback. No identifying
                information beyond the request itself is sent. Update checks can be disabled in Settings.
              </p>
              <h3 style={{ marginTop: '1rem' }}>4.2 Bug reports</h3>
              <p>
                When you voluntarily use the in-app "Report a bug" flow, the app sends the report text
                you provide and - if you choose to attach it - a diagnostics archive to our secure
                server. The diagnostics archive may contain versions, module
                names, installed add-ons, and configuration excerpts needed to diagnose the issue. It is
                stored for the purpose of fixing bugs and is not used for any other purpose.
              </p>
              <h3 style={{ marginTop: '1rem' }}>4.3 Community flight feed</h3>
              <p>
                If you connect your Discord account and enable public flight sharing, limited live flight
                information (callsign, position, route, aircraft, phase) is published to the public
                community feed on the website. This is <strong>opt-in and off by default</strong>. You can
                set your visibility to private at any time, which stops new data from being published;
                previously published live data expires automatically when the flight ends.
              </p>
              <h3 style={{ marginTop: '1rem' }}>4.4 Integrations</h3>
              <p>
                Each integration below is opt-in and disabled until you configure it:
              </p>
              <ul>
                <li><strong>VATSIM</strong> - the app reads public VATSIM traffic data for the FIDS and
                  Live Map modules. When you fly on VATSIM, your simulator connects directly to the
                  VATSIM network; OPS ROOM does not transmit your position to VATSIM itself.</li>
                <li><strong>SimBrief</strong> - the app fetches your flight plan, weather, and NOTAMs
                  from SimBrief using the pilot ID or username you provide. Credentials are stored
                  locally, not on our servers.</li>
                <li><strong>Hoppie CPDLC</strong> - CPDLC messages are routed through the Hoppie ACARS
                  network using your logon code.</li>
                <li><strong>ChartFox / Navigraph</strong> - if connected, the app fetches charts from
                  these services using OAuth. Credentials are never stored by OPS ROOM.</li>
                <li><strong>GSX Pro, FSUIPC, SimConnect, MSFS</strong> - all local, no data leaves your
                  machine.</li>
              </ul>
              <h3 style={{ marginTop: '1rem' }}>4.5 Licences, Pro and payments</h3>
              <p>
                When you purchase Pro, Stripe handles the payment. We store your email address, your name
                if Stripe sends it, the Stripe order and payment identifiers, the amount and currency,
                your licence key, its licence ID and the dates. We use these to deliver your key,
                answer support requests, and handle refunds or chargebacks. We never see your full
                card number.
              </p>
              <p>
                When you activate a licence, we store the licence key, seat number, a salted hash of
                the device public key, and the last check time. We do not store your IP address for
                activation; rate limiting keeps it in memory only. This keeps each licence within
                its 6 PC limit.
              </p>
              <h3 style={{ marginTop: '1rem' }}>4.6 Discord link, VATSIM and cloud sync</h3>
              <p>
                If you link your licence to Discord, we store your Discord ID with the licence. We
                use it to show your Pro status and give you the Pro role in our Discord server. If
                you link your VATSIM CID in our Discord server, we store your Discord ID and VATSIM
                CID to post your takeoffs and landings. You can ask us to remove either link.
              </p>
              <p>
                If you turn on cloud logbook sync, your logbook, career and scratchpad records are
                stored on our server against your licence ID. We use the cloud copy only to sync
                your PCs. Turning sync off stops new uploads, and you can ask us to delete the cloud
                copy.
              </p>
            </div>

            <div className="privacy-section">
              <h2>5. The website</h2>
              <p>
                The public website at <code>opsroom.live</code> is a static site. It uses
                <strong> no tracking cookies, no advertising, and no analytics scripts</strong>.
                It loads the Google Fonts stylesheet and map tiles from third-party CDNs; those services
                may log standard request data (including your IP address) under their own privacy
                policies.
              </p>
              <h3 style={{ marginTop: '1rem' }}>5.1 Support form</h3>
              <p>
                The /support form collects your <strong>name, email address, subject and message</strong>.
                We use this only to respond to your enquiry. Messages are stored in a protected database,
                reviewed by our team, and retained while the enquiry is being handled (typically up to
                12 months after it is closed). We will never use your email for marketing unless you
                separately opt in.
              </p>
              <h3 style={{ marginTop: '1rem' }}>5.2 Download statistics</h3>
              <p>
                We collect aggregate download counts to understand which versions are in use. IP
                addresses are hashed with a server-side secret before storage and are never published
                or used to identify individuals.
              </p>
              <h3 style={{ marginTop: '1rem' }}>5.3 Who we share data with</h3>
              <p>
                We use these providers to run the service:
              </p>
              <ul>
                <li><strong>Stripe</strong> processes Pro payments and receives the email address,
                  name and payment details you enter at checkout.</li>
                <li><strong>Oracle Cloud</strong> hosts our servers and databases and processes
                  request data, including IP addresses, to run them.</li>
                <li><strong>Cloudflare</strong> provides website delivery and security and processes
                  request data, including IP addresses, under its own privacy policy.</li>
                <li><strong>Google Fonts and map tile providers</strong> load website assets and may
                  log standard request data as described above.</li>
              </ul>
              <p>
                We do not sell or rent personal data. We share it only where needed to run the
                service, or where the law requires it. Some providers process data outside the
                EU/EEA, including in the UK and the US, under appropriate safeguards in their
                contracts.
              </p>
            </div>

            <div className="privacy-section">
              <h2>6. Cookies</h2>
              <p>
                The public website sets <strong>no cookies</strong>. The admin panel (a separate,
                access-controlled area) uses a session cookie after
                you sign in with GitHub or Discord OAuth; it is strictly necessary for authentication
                and is limited to that subdomain.
              </p>
            </div>

            <div className="privacy-section">
              <h2>7. Legal bases</h2>
              <p>We process personal data under the following lawful bases:</p>
              <ul>
                <li><strong>Contract / service provision</strong> - operating the services you use
                  (update checks, bug reports, support, community feed).</li>
                <li><strong>Legitimate interest</strong> - security, abuse prevention, and keeping
                  service statistics. We balance these against your rights and minimise what we keep.</li>
                <li><strong>Consent</strong> - for anything that is not strictly necessary, such as
                  public flight sharing.</li>
              </ul>
            </div>

            <div className="privacy-section">
              <h2>8. Data retention</h2>
              <ul>
                <li>Bug reports and support messages: retained while being worked on, then for up to
                  12 months after closure.</li>
                <li>Community feed data: live only; expires when the flight ends.</li>
                <li>Download analytics: aggregated and retained for 90 days.</li>
                <li>Licence, order, gift and Discord link records: kept while the licence is active
                  and for up to 24 months after it ends or is revoked, then deleted or anonymised.
                  Invoice and payment records may be kept longer where tax law requires it.</li>
                <li>Activation records: kept while the seat is active, or until you deactivate that
                  PC.</li>
                <li>Cloud logbook sync data: kept while sync is on. You can ask us to delete it at
                  any time.</li>
                <li>Local app data: retained on your machine until you delete it.</li>
              </ul>
            </div>

            <div className="privacy-section">
              <h2>9. Your rights</h2>
              <p>You have the right to:</p>
              <ul>
                <li><strong>Access</strong> - ask for a copy of the personal data we hold about you.</li>
                <li><strong>Rectification</strong> - correct inaccurate data.</li>
                <li><strong>Erasure</strong> - ask us to delete your data, subject to legal or
                  security retention requirements.</li>
                <li><strong>Restrict or object</strong> - limit how we process your data.</li>
                <li><strong>Portability</strong> - receive your data in a machine-readable form.</li>
                <li><strong>Withdraw consent</strong> - at any time, for consent-based processing such
                  as public flight sharing.</li>
              </ul>
              <p>
                To exercise any of these rights, email <code>support@opsroom.live</code> with the
                subject line "Privacy request". We verify the requester's identity before acting and
                respond within 30 days. You may also lodge a complaint with your local data protection
                authority, for example your Data Protection Authority in the EU/EEA or, in the UK,
                the Information Commissioner's Office.
              </p>
              <p>
                For licence, order, Discord link or cloud sync data, tell us in the same email. We
                will find the records from your email address, Discord ID or licence key. Deleting
                your data does not cancel a payment or refund it.
              </p>
            </div>

            <div className="privacy-section">
              <h2>10. Security</h2>
              <p>
                Server-side data (bug reports, support messages) is stored on protected infrastructure,
                access-controlled to the operations team, and transmitted only over TLS. We apply
                rate limiting and abuse protections to public endpoints. No system is completely
                secure, but we follow reasonable industry practices.
              </p>
            </div>

            <div className="privacy-section">
              <h2>11. Changes to this policy</h2>
              <p>
                We may update this policy as the service evolves. Material changes will be noted on
                this page with an updated date, and where required, surfaced in the app.
              </p>
            </div>

            <div className="privacy-section">
              <h2>12. Contact</h2>
              <p>
                Questions about this policy: <code>support@opsroom.live</code>, subject line
                "Privacy request".
              </p>
            </div>

          </div>
        </div>
      </section>
    </>
  );
}
