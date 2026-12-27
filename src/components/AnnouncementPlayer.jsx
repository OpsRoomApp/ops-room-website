import { useEffect, useMemo, useRef, useState } from 'react';
import ANNOUNCEMENTS from '../data/announcements.js';
import './announcement-player.css';

const BARS = 44;

function formatTime(sec) {
  const s = Math.max(0, Math.floor(sec || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function PlayIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M5.2 3.4 12.4 8l-7.2 4.6V3.4Z" fill="currentColor" />
    </svg>
  );
}

function PauseIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="4" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
      <rect x="9" y="3.2" width="3" height="9.6" rx="0.8" fill="currentColor" />
    </svg>
  );
}

function Waveform({ peaks, clipPath, id }) {
  const bars = useMemo(() => {
    const list = Array.isArray(peaks) && peaks.length ? peaks : [];
    return Array.from({ length: BARS }, (_, i) => {
      const v = list.length ? list[Math.round((i / (BARS - 1)) * (list.length - 1))] : 0.3;
      return Math.max(0.1, Math.min(1, Number(v) || 0.1));
    });
  }, [peaks]);
  const render = (keyPrefix) => (
    <span className={`ann-bars ${keyPrefix}`} aria-hidden="true">
      {bars.map((p, i) => (
        <i key={i} style={{ height: `${Math.round(p * 100)}%` }} />
      ))}
    </span>
  );
  return (
    <span className="ann-wave" aria-hidden="true" data-clip={id}>
      {render('ann-bars--base')}
      <span className="ann-bars-fill" style={{ clipPath }}>
        {render('ann-bars--fill')}
      </span>
    </span>
  );
}

export default function AnnouncementPlayer() {
  const audioRef = useRef(null);
  const [activeId, setActiveId] = useState(null); // clip loaded (playing or paused)
  const [playingId, setPlayingId] = useState(null); // clip currently playing
  const [progress, setProgress] = useState(0);
  const [current, setCurrent] = useState(0);
  const [error, setError] = useState('');
  const [announce, setAnnounce] = useState('');

  const clipById = (id) => ANNOUNCEMENTS.find((c) => c.id === id);

  useEffect(() => {
    const audio = new Audio();
    audio.preload = 'none';
    audioRef.current = audio;

    const onEnded = () => {
      setPlayingId(null);
      setActiveId(null);
      setProgress(0);
      setCurrent(0);
      setAnnounce('Finished.');
    };
    const onError = () => {
      if (!audio.getAttribute('src')) return;
      setError('This clip could not play. Try again.');
      setPlayingId(null);
      setActiveId(null);
      setProgress(0);
      setCurrent(0);
      setAnnounce('');
    };

    audio.addEventListener('ended', onEnded);
    audio.addEventListener('error', onError);
    return () => {
      audio.removeEventListener('ended', onEnded);
      audio.removeEventListener('error', onError);
      audio.pause();
      audio.removeAttribute('src');
      audio.load();
      audioRef.current = null;
    };
  }, []);

  // Advance the progress line while a clip plays (10 updates a second is smooth
  // enough for a 27-45 s clip and costs almost nothing). Idle = no timer.
  useEffect(() => {
    if (!playingId) return undefined;
    const tick = () => {
      const audio = audioRef.current;
      if (!audio) return;
      const clip = clipById(playingId);
      const d = Number.isFinite(audio.duration) && audio.duration > 0 ? audio.duration : (clip?.duration || 0);
      const t = audio.currentTime || 0;
      setCurrent(t);
      setProgress(d ? Math.min(1, t / d) : 0);
    };
    tick();
    const timer = setInterval(tick, 100);
    return () => clearInterval(timer);
  }, [playingId]);

  const fail = () => {
    setError('This clip could not play. Try again.');
    setPlayingId(null);
    setActiveId(null);
    setProgress(0);
    setCurrent(0);
    setAnnounce('');
  };

  const toggle = (clip) => {
    const audio = audioRef.current;
    if (!audio) return;
    setError('');

    // Same clip again: pause, keep the position.
    if (playingId === clip.id) {
      audio.pause();
      setPlayingId(null);
      setAnnounce('Paused.');
      return;
    }

    // Paused clip: resume from where it stopped.
    if (activeId === clip.id) {
      setPlayingId(clip.id);
      setAnnounce(`Playing ${clip.airline}: ${clip.title}.`);
      const p = audio.play();
      if (p && p.catch) {
        p.catch((err) => {
          if (err && err.name === 'AbortError') return;
          fail();
        });
      }
      return;
    }

    // Another clip (or nothing): start the new one from the top.
    audio.pause();
    audio.src = clip.src;
    audio.preload = 'auto';
    setActiveId(clip.id);
    setProgress(0);
    setCurrent(0);
    setPlayingId(clip.id);
    setAnnounce(`Playing ${clip.airline}: ${clip.title}.`);
    const p = audio.play();
    if (p && p.catch) {
      p.catch((err) => {
        if (err && err.name === 'AbortError') return;
        fail();
      });
    }
  };

  return (
    <div className="ann-player">
      <ul className="ann-list">
        {ANNOUNCEMENTS.map((clip) => {
          const isActive = activeId === clip.id;
          const isPlaying = playingId === clip.id;
          const pct = isActive ? Math.round(progress * 100) : 0;
          const time = isActive
            ? `${formatTime(current)} / ${clip.durationLabel}`
            : clip.durationLabel;
          return (
            <li key={clip.id} className="ann-item">
              <button
                type="button"
                className={`ann-row${isActive ? ' is-active' : ''}${isPlaying ? ' is-playing' : ''}`}
                onClick={() => toggle(clip)}
                aria-label={`${isPlaying ? 'Pause' : 'Play'} ${clip.airline} ${clip.title}`}
              >
                <span className="ann-icon" aria-hidden="true">
                  {isPlaying ? <PauseIcon /> : <PlayIcon />}
                </span>
                <span className="ann-info">
                  <span className="ann-name">
                    {clip.airline}
                    <span className="ann-code">{clip.code}</span>
                  </span>
                  <span className="ann-title">{clip.title}</span>
                </span>
                <Waveform
                  peaks={clip.peaks}
                  id={clip.id}
                  clipPath={`inset(0 ${100 - pct}% 0 0)`}
                />
                <span className="ann-time">{time}</span>
              </button>
            </li>
          );
        })}
      </ul>
      {error && (
        <p className="ann-error" role="status">
          {error}
        </p>
      )}
      <span className="sr-only" aria-live="polite">
        {announce}
      </span>
    </div>
  );
}
