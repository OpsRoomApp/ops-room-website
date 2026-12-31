import { COMPARE_ROWS } from '../data/proOffer.js';
import './free-pro-table.css';

/*
 * Short Free vs Pro comparison (max 8 rows, data in src/data/proOffer.js).
 * A real table on desktop; on phones each row stacks into a small block with
 * Free / Pro tags so the two values stay readable without scrolling sideways.
 */
export default function FreeProTable({ rows = COMPARE_ROWS, ariaLabel = 'Free and Pro comparison' }) {
  return (
    <div className="fpt-wrap">
      <table className="fpt" aria-label={ariaLabel}>
        <thead>
          <tr>
            <th scope="col">Feature</th>
            <th scope="col">Free, forever</th>
            <th scope="col" className="fpt-pro-col">Pro adds</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="fpt-rowhead">{row.label}</th>
              <td className="fpt-cell fpt-cell--free" data-col="Free">
                <em className="fpt-tag" aria-hidden="true">Free</em>
                <span className={row.free === 'Not included' ? 'fpt-none' : ''}>{row.free}</span>
              </td>
              <td className="fpt-cell fpt-cell--pro" data-col="Pro">
                <em className="fpt-tag" aria-hidden="true">Pro</em>
                <span className={row.pro === 'Not included' ? 'fpt-none' : ''}>{row.pro}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
