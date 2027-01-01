import { useEffect, useRef, useState } from 'react';
import './feature-moments.css';

const CREW = [
  { id: 'iris', name: 'Iris', role: 'Spanish first officer', flag: 'es', img: '/crew/iris.jpg' },
  { id: 'miles', name: 'Miles', role: 'British first officer', flag: 'gb', img: '/crew/miles.jpg' },
  { id: 'sana', name: 'Sana', role: 'Indian first officer', flag: 'in', img: '/crew/sana.jpg' },
  { id: 'rex', name: 'Rex', role: 'American first officer', flag: 'us', img: '/crew/rex.jpg' },
];

const OPENERS = {
  iris: 'Ready when you are. Ask about weather, fuel or the landing.',
  miles: 'Standing by. Give me a topic and I will keep it short.',
  sana: 'I am here. Ask about the weather, fuel or the approach.',
  rex: 'Go ahead. Ask a question and I will answer straight.',
};

const PROMPTS = ['Check the weather at Munich', 'How is the fuel today', 'Review the landing briefly'];

const RULES = [
  { match: /weather|metar|wind|rain|visibility/i, reply: 'Weather is clear. Wind 260 at 12 knots. Runway 26L is active.' },
  { match: /fuel|burn|reserve|tank/i, reply: 'Fuel is 12 minutes above reserve. We have enough for the alternate.' },
  { match: /landing|approach|runway|flap/i, reply: 'Runway in sight. Flaps full. Autobrake medium is set.' },
  { match: /checklist|brief|departure|takeoff/i, reply: 'Checklist is ready. Departure brief is loaded and confirmed.' },
  { match: /passenger|cabin|seat/i, reply: 'Cabin is secure. Seat belt sign is on and crew are seated.' },
];

function answerFor(text) {
  const hit = RULES.find((rule) => rule.match.test(text));
  return hit ? hit.reply : 'Understood. I have it noted and I will call out any change.';
}

export default function FirstOfficerChat() {
  const [crewId, setCrewId] = useState('iris');
  const [messages, setMessages] = useState([{ from: 'fo', text: OPENERS.iris }]);
  const [text, setText] = useState('');
  const [thinking, setThinking] = useState(false);
  const timerRef = useRef(null);
  const listRef = useRef(null);

  const crew = CREW.find((item) => item.id === crewId) || CREW[0];

  useEffect(() => () => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
  }, []);

  useEffect(() => {
    if (listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight;
  }, [messages, thinking]);

  const pickCrew = (id) => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
    setThinking(false);
    setCrewId(id);
    setMessages([{ from: 'fo', text: OPENERS[id] }]);
    setText('');
  };

  const send = (value) => {
    const clean = String(value || '').replace(/\s+/g, ' ').trim().slice(0, 180);
    if (!clean || thinking) return;
    setMessages((prev) => [...prev, { from: 'you', text: clean }]);
    setText('');
    setThinking(true);
    timerRef.current = window.setTimeout(() => {
      setMessages((prev) => [...prev, { from: 'fo', text: answerFor(clean) }]);
      setThinking(false);
    }, 480);
  };

  return (
    <div className="fm-card fm-chat" aria-label="First officer chat demo">
      <div className="fm-crew-row" role="group" aria-label="Choose a first officer">
        {CREW.map((item) => (
          <button
            key={item.id}
            type="button"
            className={`fm-person${item.id === crewId ? ' is-active' : ''}`}
            aria-pressed={item.id === crewId}
            onClick={() => pickCrew(item.id)}
          >
            <img src={item.img} alt="" width="40" height="40" loading="lazy" decoding="async" />
            <span>
              <b>{item.name},</b>
              <small>{item.role}</small>
            </span>
            <img className="fm-flag" src={`/flags/${item.flag}.svg`} alt="" width="20" height="14" loading="lazy" />
          </button>
        ))}
      </div>

      <div className="fm-chat-log" ref={listRef} aria-live="polite">
        {messages.map((message, index) => (
          <div key={`${message.from}-${index}`} className={`fm-bubble fm-bubble--${message.from}`}>
            {message.from === 'fo' && (
              <img className="fm-bubble-avatar" src={crew.img} alt="" width="28" height="28" loading="lazy" />
            )}
            <span>{message.text}</span>
          </div>
        ))}
        {thinking && (
          <div className="fm-bubble fm-bubble--fo fm-bubble--typing" aria-label={`${crew.name} is replying`}>
            <img className="fm-bubble-avatar" src={crew.img} alt="" width="28" height="28" />
            <span className="fm-dots" aria-hidden="true"><i /><i /><i /></span>
          </div>
        )}
      </div>

      <div className="fm-prompt-row" role="group" aria-label="Suggested questions">
        {PROMPTS.map((prompt) => (
          <button key={prompt} type="button" className="fm-chip" onClick={() => send(prompt)}>{prompt}</button>
        ))}
      </div>

      <form
        className="fm-chat-form"
        onSubmit={(event) => {
          event.preventDefault();
          send(text);
        }}
      >
        <label className="sr-only" htmlFor="fm-chat-input">Message your first officer</label>
        <input
          id="fm-chat-input"
          type="text"
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={`Message ${crew.name}`}
          maxLength={180}
          autoComplete="off"
        />
        <button type="submit" className="btn btn-primary btn-sm" disabled={thinking || !text.trim()}>Send</button>
      </form>
    </div>
  );
}
