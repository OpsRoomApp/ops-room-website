import { useEffect, useState } from 'react';
import { ProPageContext } from '../hooks/useProPage.js';

/*
 * Runtime switch for the Pro page. One file on the host,
 * /opt/opsroom-releases/pro-page.json, served as /api/pro-page.json:
 *   {"enabled": true}  -> /pro renders and the Pro links appear
 *   anything else      -> /pro renders NotFound and no public link points to it
 * The switch is read once per visit. It never flips sales: the Buy button on
 * /pro still comes from /api/stripe/status (PRO_CHECKOUT_ENABLED on the host).
 */
export function ProPageProvider({ children }) {
  const [state, setState] = useState({ enabled: false, loading: true });

  useEffect(() => {
    let alive = true;
    fetch('/api/pro-page.json', { cache: 'no-store' })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (alive) setState({ enabled: Boolean(data && data.enabled === true), loading: false });
      })
      .catch(() => {
        if (alive) setState({ enabled: false, loading: false });
      });
    return () => { alive = false; };
  }, []);

  return <ProPageContext.Provider value={state}>{children}</ProPageContext.Provider>;
}
