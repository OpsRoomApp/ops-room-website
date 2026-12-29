import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import './App.css';

// When a session expires while a page is open, the API answers 401. Send the
// user back to the login page instead of leaving failed panels on screen.
const nativeFetch = window.fetch.bind(window);
window.fetch = (input, init) => {
  const url = typeof input === 'string' ? input : input?.url || '';
  return nativeFetch(input, init).then((resp) => {
    if (
      resp.status === 401 &&
      url.startsWith('/api/') &&
      !url.startsWith('/api/auth/') &&
      window.location.pathname !== '/login'
    ) {
      window.location.assign('/login');
    }
    return resp;
  });
};

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <App />
  </StrictMode>
);
