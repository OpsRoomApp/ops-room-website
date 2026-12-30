import { useEffect, useRef, useState } from 'react';
import './crew-studio.css';

/*
 * Real first officer audio on the home page. Each first officer has two
 * recordings taken from the app sample folder: an introduction and a short
 * radio call. No synthetic lines and no invented transcripts. One shared
 * audio element with preload="none" means nothing loads until a play button
 * is pressed.
 */
const CLIP_VERSION = '2026-12-30e';

const CREW = [
  {
    id: 'iris',
    name: 'Iris',
    meta: 'Bubbly, cheerful and friendly, with the occasional cute roast.',
    clips: [
      { key: 'iris-intro', label: 'Introduction', src: `/audio/crew/iris-intro.mp3?v=${CLIP_VERSION}`, seconds: 13.9 },
      { key: 'iris-sample', label: 'Radio call', src: `/audio/crew/iris-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.4 },
    ],
  },
  {
    id: 'miles',
    name: 'Miles',
    meta: 'Relaxed veteran with a dry sense of humour who stays calm.',
    clips: [
      { key: 'miles-intro', label: 'Introduction', src: `/audio/crew/miles-intro.mp3?v=${CLIP_VERSION}`, seconds: 11.0 },
      { key: 'miles-sample', label: 'Radio call', src: `/audio/crew/miles-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.6 },
    ],
  },
  {
    id: 'sana',
    name: 'Sana',
    meta: 'Warm, calm and reassuring, precise with every callout.',
    clips: [
      { key: 'sana-intro', label: 'Introduction', src: `/audio/crew/sana-intro.mp3?v=${CLIP_VERSION}`, seconds: 12.9 },
      { key: 'sana-sample', label: 'Radio call', src: `/audio/crew/sana-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.5 },
    ],
  },
  {
    id: 'rex',
    name: 'Rex',
    meta: 'Stern, by-the-book and no-nonsense, short and direct.',
    clips: [
      { key: 'rex-intro', label: 'Introduction', src: `/audio/crew/rex-intro.mp3?v=${CLIP_VERSION}`, seconds: 13.1 },
      { key: 'rex-sample', label: 'Radio call', src: `/audio/crew/rex-sample.mp3?v=${CLIP_VERSION}`, seconds: 3.8 },
    ],
  },
];

function formatTime(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function PlayIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M5.2 3.4 12.4 8l-7.2 4.6V3.4Z" fill="currentColor" />
    </svg>
  );
}

function PauseIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="4" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
      <rect x="9" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
    </svg>
  );
}

export default function HearTheCrew() {
  const audioRef = useRef(null);
  const [activeKey, setActiveKey] = useState(null);
  const [playingKey, setPlayingKey] = useState(null);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(0);
  const [error, setError] = useState('');
  const [announce, setAnnounce] = useState('');

  const allClips = CREW.flatMap((c) => c.clips.map((clip) => ({ ...clip, name: c.name })));

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return undefined;
    const onTime = () => {
      const d = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
      setCurrent(audio.currentTime || 0);
      if (d) setDuration(d);
    };
    const onMeta = () => {
      const d = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : 0;
      if (d) setDuration(d);
    };
    const onEnded = () => {
      setPlayingKey(null);
      setActiveKey(null);
      setCurrent(0);
      setDuration(0);
      setAnnounce('Finished.');
    };
    const onError = () => {
      if (!audio.getAttribute('src')) return;
      setError('Audio did not load.');
      setPlayingKey(null);
      setActiveKey(null);
      setCurrent(0);
      setDuration(0);
      setAnnounce('');
    };
    audio.addEventListener('timeupdate', onTime);
    audio.addEventListener('loadedmetadata', onMeta);
    audio.addEventListener('ended', onEnded);
    audio.addEventListener('error', onError);
    return () => {
      audio.removeEventListener('timeupdate', onTime);
      audio.removeEventListener('loadedmetadata', onMeta);
      audio.removeEventListener('ended', onEnded);
      audio.removeEventListener('error', onError);
    };
  }, []);

  const fail = () => {
    setError('Audio did not load.');
    setPlayingKey(null);
    setActiveKey(null);
    setCurrent(0);
    setDuration(0);
    setAnnounce('');
  };

  const toggle = (clip) => {
    const audio = audioRef.current;
    if (!audio) return;
    setError('');
    if (playingKey === clip.key) {
      audio.pause();
      setPlayingKey(null);
      setAnnounce(`Paused ${clip.name}.`);
      return;
    }
    if (activeKey === clip.key && audio.getAttribute('src')) {
      setPlayingKey(clip.key);
      setAnnounce(`Playing ${clip.name}.`);
      const resumed = audio.play();
      if (resumed && typeof resumed.catch === 'function') {
        resumed.catch((err) => { if (!err || err.name !== 'AbortError') fail(); });
      }
      return;
    }
    audio.pause();
    audio.src = clip.src;
    setActiveKey(clip.key);
    setPlayingKey(clip.key);
    setCurrent(0);
    setDuration(0);
    audio.load();
    setAnnounce(`Playing ${clip.name}, ${clip.label}.`);
    const started = audio.play();
    if (started && typeof started.catch === 'function') {
      started.catch((err) => { if (!err || err.name !== 'AbortError') fail(); });
    }
  };

  return (
    <div className="crew-studio">
      <ul className="crew-list" aria-label="First officers and their audio clips">
        {CREW.map((person) => (
          <li key={person.id} className="crew-item">
            <div className="crew-person">
              <span className="crew-name">{person.name}</span>
              <span className="crew-meta">{person.meta}</span>
            </div>
            <div className="crew-clips">
              {person.clips.map((clip) => {
                const isActive = activeKey === clip.key;
                const isPlaying = playingKey === clip.key;
                const total = isActive && duration > 0 ? duration : clip.seconds;
                const shownTime = isActive ? current : 0;
                const pct = isActive && total > 0 ? Math.min(100, Math.max(0, (shownTime / total) * 100)) : 0;
                const timeText = isActive ? `${formatTime(current)} / ${formatTime(Math.round(total))}` : formatTime(Math.round(total));
                return (
                  <button
                    key={clip.key}
                    type="button"
                    className={`crew-clip${isActive ? ' is-active' : ''}${isPlaying ? ' is-playing' : ''}`}
                    onClick={() => toggle({ ...clip, name: person.name })}
                    aria-label={`${isPlaying ? 'Pause' : 'Play'} ${person.name} ${clip.label.toLowerCase()}`}
                  >
                    <span className="crew-clip-icon" aria-hidden="true">
                      {isPlaying ? <PauseIcon /> : <PlayIcon />}
                    </span>
                    <span className="crew-clip-label">{clip.label}</span>
                    <span className="crew-clip-time" aria-hidden="true">{timeText}</span>
                    <span className="crew-progress" aria-hidden="true">
                      <span className="crew-progress-fill" style={{ width: `${pct}%` }} />
                    </span>
                  </button>
                );
              })}
            </div>
          </li>
        ))}
      </ul>
      {error && <p className="crew-error" role="status">{error}</p>}
      <audio ref={audioRef} preload="none" aria-hidden="true" />
      <span className="sr-only" aria-live="polite">{announce}</span>
      <span className="sr-only">{allClips.length} clips available.</span>
    </div>
  );
}
