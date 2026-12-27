import { Link } from 'react-router-dom';
import SEO from '../components/SEO.jsx';
import { PAGE_TITLES } from '../config/seo.js';
import './secondary-b.css';

const ROWS = [
  {
    name: 'OPS ROOM',
    best: 'All-in-one cockpit ops console',
    price: 'Free (beta)',
    efb2024: 'Native app',
    platform: 'PC, tablet, any browser',
  },
  {
    name: 'Navigraph',
    best: 'Charts and navigation data',
    price: 'Subscription',
    efb2024: 'Charts in EFB',
    platform: 'PC and tablet',
  },
  {
    name: 'Sky4Sim',
    best: 'Standalone tablet EFB',
    price: 'Paid',
    efb2024: 'Native app',
    platform: 'PC',
  },
  {
    name: 'FlightNexus',
    best: 'Simple mobile companion',
    price: 'Free',
    efb2024: 'No',
    platform: 'Phone and tablet',
  },
  {
    name: 'VFRNAV',
    best: 'Enroute chart reader',
    price: 'Free',
    efb2024: 'Native app',
    platform: 'PC',
  },
  {
    name: 'iFly Schedules',
    best: 'Airline schedule management',
    price: 'Paid',
    efb2024: 'Native app',
    platform: 'PC and iPad',
  },
];

export default function EfbApps() {
  return (
    <>
      <SEO
        title={PAGE_TITLES.efbApps}
        description="Best MSFS 2024 EFB apps in 2026, free and paid: Navigraph, Sky4Sim, FlightNexus, VFRNAV and OPS ROOM, the free all-in-one cockpit ops console."
        path="/efb-apps"
      />

      <section className="page">
        <div className="container">
          <div className="page-head">
            <h1>Best MSFS 2024 EFB apps in 2026.</h1>
            <p className="lead">
              Apps that run in the MSFS 2024 EFB, compared. OPS ROOM is on the list too.
            </p>
          </div>

          <div className="efb-table-wrap">
            <table className="efb-table">
              <thead>
                <tr>
                  <th>App</th>
                  <th>Best for</th>
                  <th>Price</th>
                  <th>MSFS 2024 EFB</th>
                  <th>Platform</th>
                </tr>
              </thead>
              <tbody>
                {ROWS.map((r) => (
                  <tr key={r.name}>
                    <td className="efb-name" data-label="App">
                      {r.name === 'OPS ROOM' ? <Link to="/download">{r.name}</Link> : r.name}
                    </td>
                    <td data-label="Best for">{r.best}</td>
                    <td data-label="Price">{r.price}</td>
                    <td data-label="MSFS 2024 EFB">{r.efb2024}</td>
                    <td data-label="Platform">{r.platform}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <Link to="/download" className="btn btn-primary">Download OPS ROOM</Link>
        </div>
      </section>
    </>
  );
}
