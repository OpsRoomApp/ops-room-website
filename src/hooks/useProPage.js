import { createContext, useContext } from 'react';

/* Shared state for the one Pro page switch, /api/pro-page.json. */
export const ProPageContext = createContext({ enabled: false, loading: true });

export function useProPage() {
  return useContext(ProPageContext);
}
