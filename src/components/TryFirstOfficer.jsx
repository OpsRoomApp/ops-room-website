import { useEffect, useRef, useState } from 'react';
import './crew-studio.css';

/*
 * Try the first officer: one short line, spoken by the public relay endpoint
 * POST /api/voice/try. The endpoint holds every key server side and caps the
 * text at 120 characters, the per-visitor rate and a daily character budget.
 * When the endpoint is capped, busy or down, the saved clip from
 * /audio/crew plays instead and the status line says so.
 */
const PERSONAS = [
  { id: 'iris', name: 'Iris', meta: 'Spanish', voice: 'Gigi' },
  { id: 'rex', name: 'Rex', meta: 'American', voice: 'Frank' },
  { id: 'sana', name: 'Sana', meta: 'Indian', voice: 'Alisha' },
  { id: 'miles', name: 'Miles', meta: 'British', voice: 'Grant' },
];

const EXAMPLES = ['Positive rate. Gear up.', 'Seat belts on. Cabin secure.'];
const MAX_CHARS = 120;
const TIMEOUT_MS = 12000;
const CLIP_VERSION = '2026-12-30b'; // cache key only; see HearTheCrew.jsx
const SAVED_IDS = new Set(PERSONAS.map((p) => p.id));

function savedClip(id) {
  const safe = SAVED_IDS.has(id) ? id : 'iris';
  return `/audio/crew/${safe}-intro.mp3?v=${CLIP_VERSION}`;
}

export default function TryFirstOfficer() {
  const audioRef = useRef(null);
  const inputRef = useRef(null);
  const abortRef = useRef(null);
  const blobUrlRef = useRef(null);
  const seqRef = useRef(0);

  const [personaId, setPersonaId] = useState('iris');
  const [text, setText] = useState('');
  const [phase, setPhase] = useState('idle'); // idle | loading (fetch or waiting for audio)
  const [status, setStatus] = useState('');
  const [statusKind, setStatusKind] = useState(''); // '' | warn

  const releaseBlob = () => {
    if (blobUrlRef.current) {
      URL.revokeObjectURL(blobUrlRef.current);
      blobUrlRef.current = null;
    }
  };

  const stopAudio = () => {
    const audio = audioRef.current;
    if (audio) {
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    }
    releaseBlob();
  };

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return undefined;
    const onPlaying = () => {
      setPhase((p) => (p === 'loading' ? 'idle' : p));
    };
    const onEnded = () => {
      setPhase('idle');
    };
    audio.addEventListener('playing', onPlaying);
    audio.addEventListener('ended', onEnded);
    return () => {
      audio.removeEventListener('playing', onPlaying);
      audio.removeEventListener('ended', onEnded);
      seqRef.current += 1;
      if (abortRef.current) abortRef.current.abort();
      if (blobUrlRef.current) URL.revokeObjectURL(blobUrlRef.current);
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
    };
  }, []);

  const playSource = (src, seq, onFail) => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.src = src;
    const started = audio.play();
    if (started && typeof started.catch === 'function') {
      started.catch((err) => {
        if (err && err.name === 'AbortError') return;
        if (seq !== seqRef.current) return;
        if (onFail) onFail();
      });
    }
  };

  const playSaved = (seq, persona, fallbackPath, code) => {
    const message = code === 'daily_cap'
      ? 'Daily demo limit reached. Playing a saved sample.'
      : code === 'rate_limited'
      ? 'Too many tries just now. Playing a saved sample.'
      : code === 'clip_failed'
      ? 'Clip did not play. Playing a saved sample.'
      : 'Voice relay is not answering. Playing a saved sample.';

    releaseBlob();
    setStatus(message);
    setStatusKind('warn');
    const fallbackId = typeof fallbackPath === 'string'
      ? (fallbackPath.match(/\/audio\/crew\/([a-z]+)(?:-intro|-sample)?\.mp3/) || [])[1]
      : '';
    const src = fallbackId && SAVED_IDS.has(fallbackId) ? savedClip(fallbackId) : savedClip(persona.id);
    playSource(src, seq, () => {
      setPhase('idle');
      setStatus('Audio did not play. Try again.');
      setStatusKind('warn');
    });
  };

  const choosePersona = (id) => {
    if (id === personaId) return;
    seqRef.current += 1; // any request in flight belongs to the old voice
    if (abortRef.current) abortRef.current.abort();
    abortRef.current = null;
    stopAudio();
    setPersonaId(id);
    setPhase('idle');
    setStatus('');
    setStatusKind('');
  };

  const fillExample = (example) => {
    setText(example);
    if (inputRef.current) inputRef.current.focus();
  };

  const onSubmit = async (event) => {
    event.preventDefault();
    const clean = text.replace(/\s+/g, ' ').trim().slice(0, MAX_CHARS);
    const persona = PERSONAS.find((p) => p.id === personaId) || PERSONAS[0];
    if (!clean || phase === 'loading') return;

    if (abortRef.current) abortRef.current.abort();
    seqRef.current += 1;
    const seq = seqRef.current;
    const controller = new AbortController();
    abortRef.current = controller;
    const timer = window.setTimeout(() => controller.abort(), TIMEOUT_MS);

    stopAudio();
    setPhase('loading');
    setStatus('');
    setStatusKind('');

    try {
      const res = await fetch('/api/voice/try', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'audio/wav, application/json' },
        body: JSON.stringify({ persona: persona.id, text: clean }),
        signal: controller.signal,
      });
      if (seq !== seqRef.current) return;

      const type = (res.headers.get('content-type') || '').toLowerCase();
      if (res.status === 200 && type.includes('audio')) {
        const blob = await res.blob();
        if (seq !== seqRef.current) return;
        releaseBlob();
        const url = URL.createObjectURL(blob);
        blobUrlRef.current = url;
        const hit = (res.headers.get('x-voice-cache') || '').toLowerCase() === 'hit';
        setStatus(hit
          ? `Saved from cache. Playing in ${persona.name} (ElevenLabs ${persona.voice}).`
          : `Playing in ${persona.name} (ElevenLabs ${persona.voice}).`);
        setStatusKind('');
        playSource(url, seq, () => {
          if (seq !== seqRef.current) return;
          playSaved(seq, persona, null, 'clip_failed');
        });
        return;
      }

      if (res.status === 400) {
        setPhase('idle');
        setStatus('Enter 1 to 120 characters.');
        setStatusKind('warn');
        return;
      }

      let data = {};
      try {
        data = await res.json();
      } catch {
        data = {};
      }
      if (seq !== seqRef.current) return;
      const code = data && typeof data.error === 'string' ? data.error : '';
      const fallback = data && typeof data.fallback === 'string' ? data.fallback : '';
      playSaved(seq, persona, fallback, code);
    } catch {
      if (seq !== seqRef.current) return;
      // Network error or the 12 second timeout: play the saved clip.
      playSaved(seq, persona, null, 'unavailable');
    } finally {
      window.clearTimeout(timer);
      if (abortRef.current === controller) abortRef.current = null;
      if (seq === seqRef.current) {
        setPhase((p) => (p === 'loading' && !audioRef.current?.getAttribute('src') ? 'idle' : p));
      }
    }
  };

  const busy = phase === 'loading';
  const trimmed = text.trim();
  const disabled = busy || trimmed.length === 0;

  return (
    <div className="crew-studio crew-studio--try home-proof-col">
      <h3 id="try-the-first-officer-title">Type a line and hear it</h3>
      <p className="home-proof-sub">Pick a voice and type up to 120 characters. The live relay speaks it; a saved clip plays if the relay is busy.</p>
      <div className="crew-panel crew-try" aria-labelledby="try-the-first-officer-title">
          <form className="crew-try-grid" onSubmit={onSubmit}>
            <div className="crew-voice-col">
              <span className="crew-field-label" id="try-fo-voice-label">Voice</span>
              <div className="crew-personas" role="group" aria-labelledby="try-fo-voice-label">
                {PERSONAS.map((p) => (
                  <button
                    key={p.id}
                    type="button"
                    className="crew-persona"
                    aria-pressed={personaId === p.id}
                    onClick={() => choosePersona(p.id)}
                  >
                    <span className="crew-persona-name">{p.name}</span>
                    <span className="crew-persona-meta">{p.meta} · {p.voice}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="crew-fields">
              <label className="crew-field-label" htmlFor="try-fo-text">Your line</label>
              <div className="crew-input-wrap">
                <input
                  id="try-fo-text"
                  ref={inputRef}
                  className="crew-input"
                  type="text"
                  value={text}
                  onChange={(e) => setText(e.target.value)}
                  maxLength={MAX_CHARS}
                  placeholder="Type a short line"
                  autoComplete="off"
                  spellCheck="true"
                  enterKeyHint="send"
                />
                <span className="crew-count" aria-hidden="true">{text.length}/{MAX_CHARS}</span>
              </div>

              <div className="crew-examples" role="group" aria-label="Example lines">
                <span className="crew-examples-label" aria-hidden="true">Examples</span>
                {EXAMPLES.map((example) => (
                  <button key={example} type="button" className="crew-chip" onClick={() => fillExample(example)}>
                    {example}
                  </button>
                ))}
              </div>

              <div className="crew-actions">
                <button type="submit" className="btn btn-primary crew-submit" disabled={disabled}>
                  {busy ? 'Speaking...' : 'Hear it'}
                </button>
              </div>

              <p className={`crew-status${statusKind ? ` is-${statusKind}` : ''}`} role="status" aria-live="polite">
                {status}
              </p>
            </div>
          </form>
          <audio ref={audioRef} preload="none" aria-hidden="true" />
      </div>
    </div>
  );
}
