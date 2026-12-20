import { type FormEvent, useEffect, useRef, useState } from "react";
import { refresh } from "../lib/account";
import { ApiError, type Card, type Language, type TurnEvent, ask } from "../lib/api";
import { FactCard } from "./Cards";
import { type CallState, useCall } from "./useCall";

type Message =
  | { who: "you"; text: string }
  | { who: "max"; text: string; cards: Card[]; opener?: boolean }
  | { who: "problem"; text: string };

const daysAgo = (days: number) =>
  new Date(Date.now() - days * 86_400_000).toLocaleDateString("en-GB", { day: "numeric", month: "short" });

// Dates move with today, so each example keeps showing what it's there to show.
const EXAMPLES = [
  `Flipkart ka cashback nahi aaya, ${daysAgo(9)} ko order kiya tha`,
  "Myntra se ₹4,000 ke kapde le raha hoon, gift card ya cashback link?",
  `My Nykaa order from ${daysAgo(50)} isn't tracked`,
  "Ajio ke cashback rules kya hain?",
];

// In the site Max already knows the saved orders, so no store or date is needed.
const DOCK_EXAMPLES = [
  "Mera cashback kahan hai?",
  "Flipkart se ₹4,000 ke kapde, gift card ya cashback link?",
  "Flipkart ka ₹20,000 ka gift card, kaunsa card use karu?",
];

// A call listens in one language from start to end, so this is picked before it starts.
const LANGUAGES: { code: Language; name: string; examples?: string[] }[] = [
  { code: "hinglish", name: "हिन्दी / English" },
  {
    code: "ta",
    name: "தமிழ்",
    examples: [
      "என் Flipkart cashback இன்னும் வரல",
      "Flipkart-ல ₹4,000-க்கு துணி, gift card-ஆ cashback link-ஆ?",
      "நண்பரை refer பண்ணா என்ன கிடைக்கும்?",
    ],
  },
  {
    code: "te",
    name: "తెలుగు",
    examples: [
      "నా Flipkart cashback ఇంకా రాలేదు",
      "Flipkart లో ₹4,000 బట్టలు, gift card మంచిదా cashback link మంచిదా?",
      "ఫ్రెండ్ ని refer చేస్తే ఏం వస్తుంది?",
    ],
  },
  {
    code: "bn",
    name: "বাংলা",
    examples: [
      "আমার Flipkart cashback এখনও আসেনি",
      "Flipkart থেকে ₹4,000 টাকার জামাকাপড়, gift card না cashback link?",
      "বন্ধুকে refer করলে কী পাব?",
    ],
  },
  {
    code: "mr",
    name: "मराठी",
    examples: [
      "माझा Flipkart cashback अजून आला नाही",
      "Flipkart वरून ₹4,000 चे कपडे, gift card की cashback link?",
      "मित्राला refer केलं तर मला काय मिळेल?",
    ],
  },
];

const CALL_LABEL: Record<Exclude<CallState, "off">, string> = {
  connecting: "Calling Max…",
  listening: "Listening",
  thinking: "Checking…",
  speaking: "Max is speaking",
};

type Props = { dock?: { open: boolean; onClose: () => void } };

/** The conversation with Max: a page of its own, or docked in the corner of the site. */
export function Chat({ dock }: Props) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [waiting, setWaiting] = useState(false);
  const [draft, setDraft] = useState("");
  const [language, setLanguage] = useState<Language>("hinglish");
  // Sent only for a new chat: after that Max goes by what has been said.
  const picked = messages.length === 0 ? language : null;
  const conversation = useRef<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const add = (message: Message) => setMessages((all) => [...all, message]);

  const onEvent = (event: TurnEvent) => {
    if (event.type === "heard") {
      add({ who: "you", text: event.text });
      setWaiting(true);
    } else if (event.type === "thinking") {
      if (event.text) add({ who: "max", text: event.text, cards: [], opener: true });
    } else {
      setWaiting(false);
      if (event.type === "error") add({ who: "problem", text: `${event.detail}. Try again in a moment.` });
      else {
        if (event.conversation_id) conversation.current = event.conversation_id;
        add({ who: "max", text: event.reply, cards: event.cards });
        void refresh(); // he may have filed a claim
      }
    }
  };

  const call = useCall({ onEvent, onJoined: (pass) => (conversation.current = pass.conversation_id) });
  const onCall = call.state !== "off";

  useEffect(() => {
    const last = end.current?.previousElementSibling;
    const tall = last && last.clientHeight > (last.parentElement?.clientHeight ?? 0);
    // Follow the chat down, but never past the start of an answer that doesn't fit on the screen.
    if (tall) last.scrollIntoView({ block: "start" });
    else end.current?.scrollIntoView({ block: "end" });
  }, [messages, waiting]);
  const open = dock?.open ?? true;
  const endCall = call.end;
  useEffect(() => {
    if (open) input.current?.focus();
    else endCall(); // never a live microphone behind a closed panel
  }, [open, endCall]);
  useEffect(() => {
    if (!onCall) setWaiting(false);
  }, [onCall]);

  const send = async (text: string) => {
    const message = text.trim();
    if (!message || waiting || call.state === "connecting") return;
    setDraft("");
    if (onCall) {
      void call.type(message); // Max echoes it back as "heard" and answers aloud
      return;
    }
    add({ who: "you", text: message });
    setWaiting(true);
    try {
      await ask(message, conversation.current, picked, onEvent);
    } catch (error) {
      if (error instanceof ApiError && error.status === 404) {
        conversation.current = null; // the backend restarted and forgot this chat
        add({ who: "problem", text: "The server restarted, so this chat starts fresh. Please send that again." });
      } else {
        const limit = error instanceof ApiError && error.detail;
        add({ who: "problem", text: limit || "Can’t reach the server. Try again in a moment." });
      }
    } finally {
      setWaiting(false);
      input.current?.focus();
    }
  };

  const startOver = () => {
    call.end();
    conversation.current = null;
    setMessages([]);
    input.current?.focus();
  };

  return (
    <div className={dock ? "max-ui app docked" : "max-ui app"}>
      <header>
        <Mark />
        <div>
          <h1>Max</h1>
          <p>{dock ? "Your cashback assistant" : "Concept demo, sample data. Not a Maximize product."}</p>
        </div>
        {messages.length > 0 && (
          <button className="quiet" onClick={startOver} disabled={waiting && !onCall}>
            New chat
          </button>
        )}
        {dock && (
          <button className="quiet close" onClick={dock.onClose} aria-label="Close Max">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        )}
      </header>

      <main aria-live="polite">
        {messages.length === 0 && !onCall && (
          <div className="start">
            <h2>Cashback missing, or about to pay?</h2>
            <p>Type or talk, in your language. Max can file the claim too.</p>
            <div className="langs" role="group" aria-label="Language">
              {LANGUAGES.map(({ code, name }) => (
                <button
                  key={code}
                  lang={code === "hinglish" ? "hi" : code}
                  aria-pressed={code === language}
                  onClick={() => setLanguage(code)}
                >
                  {name}
                </button>
              ))}
            </div>
            <ul>
              {(LANGUAGES.find((l) => l.code === language)?.examples ?? (dock ? DOCK_EXAMPLES : EXAMPLES)).map(
                (example) => (
                  <li key={example}>
                    <button onClick={() => void send(example)}>{example}</button>
                  </li>
                ),
              )}
            </ul>
          </div>
        )}
        {messages.map((message, i) =>
          message.who === "max" ? (
            <article key={i} className={message.opener ? "max opener" : "max"}>
              <p>{keepTogether(message.text)}</p>
              {message.cards.map((card, n) => (
                <FactCard key={n} card={card} />
              ))}
            </article>
          ) : (
            <p key={i} className={message.who}>
              {message.text}
            </p>
          ),
        )}
        {waiting && (
          <p className="dots" role="status" aria-label="Max is checking">
            <i /> <i /> <i />
          </p>
        )}
        <div ref={end} className="end" />
      </main>

      <footer>
        {call.problem && (
          <p className="problem" role="alert">
            {call.problem}
          </p>
        )}
        {call.state !== "off" && (
          <div className={`call ${call.muted ? "muted" : call.state}`}>
            <span className="wave" aria-hidden="true">
              <i />
              <i />
              <i />
              <i />
            </span>
            <span role="status">{call.muted ? "Microphone off" : CALL_LABEL[call.state]}</span>
            <button className="quiet" onClick={() => void call.toggleMute()} disabled={call.state === "connecting"}>
              {call.muted ? "Unmute" : "Mute"}
            </button>
            <button className="hang" onClick={call.end}>
              End call
            </button>
          </div>
        )}
        <form
          onSubmit={(e: FormEvent) => {
            e.preventDefault();
            void send(draft);
          }}
        >
          <input
            ref={input}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Ask about an order or a payment"
            aria-label="Message Max"
            maxLength={2000}
          />
          {draft.trim() || onCall ? (
            <button className="go" aria-label="Send" disabled={!draft.trim() || waiting}>
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M12 19V5M6 11l6-6 6 6" />
              </svg>
            </button>
          ) : (
            <button
              type="button"
              className="go"
              aria-label="Talk to Max"
              title="Talk to Max"
              disabled={waiting}
              onClick={() => void call.start(conversation.current, picked)}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <rect x="9" y="3" width="6" height="11" rx="3" />
                <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
              </svg>
            </button>
          )}
        </form>
      </footer>
    </div>
  );
}

/** Stops a rule ID like R-087 from breaking across two lines. */
const keepTogether = (text: string) => text.replace(/\bR-(?=\d)/g, "R\u2011");

function Mark() {
  return (
    <svg className="mark" viewBox="0 0 32 32" aria-hidden="true">
      <rect width="32" height="32" rx="9" />
      <path d="M9 22V10l7 8 7-8v12" />
    </svg>
  );
}
