import { useEffect, useRef, useState } from 'react';
import { FO_CHARACTER, FO_PRESETS } from '../data/foPresets.js';
import './feature-moments.css';

function fmt(seconds) {
  const s = Math.max(0, Math.floor(Number(seconds) || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

function PlayIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <path d="M5.2 3.2 12.6 8l-7.4 4.8V3.2Z" />
    </svg>
  );
}

function PauseIcon() {
  return (
    <svg width="13" height="13" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
      <rect x="4" y="3" width="3" height="10" rx="0.8" />
      <rect x="9" y="3" width="3" height="10" rx="0.8" />
    </svg>
  );
}

/*
 * Five real first officer exchanges. Each preset shows Iris's real reply from
 * the app and plays the real voice clip. No free text input, no canned loop.
 */
export default function FirstOfficerChat() {
  const [activeId, setActiveId] = useState(null);
  const [playingId, setPlayingId] = useState(null);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState('');
  const [announce, setAnnounce] = useState('');
  const audioRef = useRef(null);

  const preset = FO_PRESETS.find((item) => item.id === activeId) || null;

  useEffect(() => {
    const audio = new Audio();
    audio.preload = 'none';
    audioRef.current = audio;

    const onEnded = () => {
      setPlayingId(null);
      setProgress(0);
      setAnnounce('Answer finished.');
    };
    const onError = () => {
      if (!audio.getAttribute('src')) return;
      setError('This voice clip could not play. Try again.');
      setPlayingId(null);
      setProgress(0);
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

  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !playingId) return undefined;
    const tick = () => {
      const clip = FO_PRESETS.find((item) => item.id === playingId);
      const total = Number.isFinite(audio.duration) && audio.duration > 0
        ? audio.duration
        : (clip?.seconds || 0);
      setProgress(total ? Math.min(1, (audio.currentTime || 0) / total) : 0);
    };
    tick();
    const timer = window.setInterval(tick, 120);
    return () => window.clearInterval(timer);
  }, [playingId]);

  const stopClip = () => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.pause();
    audio.removeAttribute('src');
    audio.load();
    setPlayingId(null);
    setProgress(0);
  };

  const choose = (item) => {
    if (item.id === activeId) return;
    stopClip();
    setError('');
    setActiveId(item.id);
    setAnnounce(`Question: ${item.question} Answer: ${item.answer}`);
  };

  const toggle = () => {
    const audio = audioRef.current;
    if (!audio || !preset) return;
    setError('');
    if (playingId === preset.id) {
      audio.pause();
      setPlayingId(null);
      setAnnounce('Paused.');
      return;
    }
    if (audio.getAttribute('src') !== preset.audio) {
      audio.pause();
      audio.src = preset.audio;
      audio.preload = 'auto';
      setProgress(0);
    } else if (audio.ended) {
      audio.currentTime = 0;
    }
    setPlayingId(preset.id);
    setAnnounce(`Playing Iris: ${preset.answer}`);
    const started = audio.play();
    if (started && typeof started.catch === 'function') {
      started.catch((err) => {
        if (err && err.name === 'AbortError') return;
        setError('This voice clip could not play. Try again.');
        setPlayingId(null);
        setProgress(0);
      });
    }
  };

  const playing = !!preset && playingId === preset.id;
  const pct = Math.round(progress * 100);

  return (
    <div className="fm-card fm-chat" aria-label="First officer preset questions">
      <div className="fm-chat-head">
        <img className="fm-chat-avatar" src={FO_CHARACTER.img} alt="" width="44" height="44" loading="lazy" decoding="async" />
        <div className="fm-chat-who">
          <p className="fm-chat-name">
            {FO_CHARACTER.name}
            <span className="fm-chat-role">{FO_CHARACTER.role}</span>
            <img className="fm-flag" src={`/flags/${FO_CHARACTER.flag}.svg`} alt="" width="20" height="14" loading="lazy" />
          </p>
          <p className="fm-chat-sub">Pick one of the five questions. Iris answers in text and in her own voice.</p>
        </div>
      </div>

      <div className="fm-chat-log" aria-live="polite">
        {preset ? (
          <>
            <div className="fm-bubble fm-bubble--you">
              <span>{preset.question}</span>
            </div>
            <div className="fm-bubble fm-bubble--fo">
              <img className="fm-bubble-avatar" src={FO_CHARACTER.img} alt="" width="28" height="28" loading="lazy" />
              <span>{preset.answer}</span>
            </div>
          </>
        ) : (
          <div className="fm-bubble fm-bubble--fo">
            <img className="fm-bubble-avatar" src={FO_CHARACTER.img} alt="" width="28" height="28" loading="lazy" />
            <span>{FO_CHARACTER.greeting}</span>
          </div>
        )}
      </div>

      {preset ? (
        <div className="fm-chat-audio">
          <button
            type="button"
            className="fm-audio-btn"
            onClick={toggle}
            aria-label={playing ? 'Pause Iris answer' : 'Play Iris answer'}
          >
            {playing ? <PauseIcon /> : <PlayIcon />}
            <span>{playing ? 'Pause' : 'Play answer'}</span>
          </button>
          <div className="fm-audio-track" aria-hidden="true">
            <span className="fm-audio-fill" style={{ width: `${pct}%` }} />
          </div>
          <span className="fm-audio-time">{playing || pct > 0 ? `${fmt((preset.seconds || 0) * progress)} / ${fmt(preset.seconds)}` : fmt(preset.seconds)}</span>
        </div>
      ) : null}

      {error ? <p className="fm-hint" role="status">{error}</p> : null}

      <div className="fm-prompt-row" role="group" aria-label="Preset questions">
        {FO_PRESETS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`fm-chip${item.id === activeId ? ' is-active' : ''}`}
            aria-pressed={item.id === activeId}
            onClick={() => choose(item)}
          >
            <span className="fm-chip-kind">{item.kind}</span>
            {item.question}
          </button>
        ))}
      </div>

      <span className="sr-only" aria-live="polite">{announce}</span>
    </div>
  );
}
