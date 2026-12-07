import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { api } from "../api/client";
import type { HouseholdProfile, Location } from "../api/types";
import styles from "./ChatPanel.module.css";
import { Icon } from "./ui/Icon";
import { Spinner, TypingDots } from "./ui/Loaders";

interface Props {
  location: Location;
  profile: HouseholdProfile;
  language: string;
}

interface Message {
  role: "user" | "assistant";
  text: string;
}

const SUGGESTIONS = [
  "Is it safe for my kids to play outside this evening?",
  "When should I open the windows today?",
  "What's the cheapest way to clean the air in our bedroom?",
  "How much would switching to metro help?",
];

/** Minimal, XSS-safe rendering of **bold** and bullet lines (no HTML injection). */
function renderText(text: string): ReactNode[] {
  return text.split("\n").map((line, i) => {
    const bullet = /^\s*[-*•]\s+/.test(line);
    const content = line.replace(/^\s*[-*•]\s+/, "");
    const parts = content.split(/(\*\*[^*]+\*\*)/g).map((seg, j) =>
      seg.startsWith("**") && seg.endsWith("**") ? <strong key={j}>{seg.slice(2, -2)}</strong> : seg,
    );
    return (
      <p key={i} className={bullet ? styles.bullet : undefined}>
        {parts}
      </p>
    );
  });
}

export function ChatPanel({ location, profile, language }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sessionId = useRef<string | null>(null);
  const logRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    logRef.current?.scrollTo?.({ top: logRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, busy]);

  const send = async (text: string) => {
    const q = text.trim();
    if (!q || busy) return;
    setMessages((m) => [...m, { role: "user", text: q }]);
    setInput("");
    setBusy(true);
    setError(null);
    try {
      const res = await api.chat(q, sessionId.current, location, profile, language);
      sessionId.current = res.session_id;
      setMessages((m) => [...m, { role: "assistant", text: res.reply }]);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void send(input);
  };

  return (
    <section className={`card ${styles.wrap}`} aria-labelledby="chat-title">
      <div className={styles.head}>
        <span className={styles.bot} aria-hidden="true">
          <Icon name="sparkles" size={18} />
        </span>
        <div>
          <h2 id="chat-title">Ask SmogSense</h2>
          <p className="muted">Answers use live air data and your household's model</p>
        </div>
      </div>
      <div ref={logRef} className={styles.log} role="log" aria-live="polite" aria-busy={busy}>
        {messages.length === 0 && (
          <div className={styles.suggestions}>
            <p className="muted">Try asking:</p>
            {SUGGESTIONS.map((s) => (
              <button key={s} type="button" className={styles.chip} onClick={() => void send(s)}>
                {s}
              </button>
            ))}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`${m.role === "user" ? styles.user : styles.assistant} fade-up`}>
            <span className="visually-hidden">{m.role === "user" ? "You said:" : "SmogSense said:"}</span>
            {m.role === "assistant" ? renderText(m.text) : <p>{m.text}</p>}
          </div>
        ))}
        {busy && (
          <div className={`${styles.assistant} ${styles.typing}`}>
            <TypingDots label="SmogSense is checking live air data" />
          </div>
        )}
      </div>
      {error && <p className="error-text" role="alert">{error}</p>}
      <form className={styles.form} onSubmit={onSubmit}>
        <label htmlFor="chat-input" className="visually-hidden">
          Your question
        </label>
        <input
          id="chat-input"
          className="input"
          value={input}
          maxLength={2000}
          placeholder="Ask about today's air, your home, your commute…"
          onChange={(e) => setInput(e.target.value)}
        />
        <button className={`btn ${styles.send}`} type="submit" disabled={busy || !input.trim()} aria-label="Send">
          {busy ? <Spinner size={18} /> : <Icon name="send" size={18} />}
        </button>
      </form>
    </section>
  );
}
