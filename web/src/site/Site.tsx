import { type MouseEvent, type ReactNode, useEffect, useState } from "react";
import { Chat } from "../max/Chat";
import {
  type Account,
  act,
  clearProblem,
  moveClock,
  resetDemo,
  setUpStory,
  useAccount,
  useProblem,
} from "../lib/account";
import { BrandPage } from "./BrandPage";
import { Claims } from "./Claims";
import { Icon } from "./Icon";
import { Phone } from "./Phone";
import { Refer } from "./Refer";
import { Rules } from "./Rules";

const BRAND = "/earn-max/brands/flipkart";
const CLAIMS = "/claims";
const RULES = "/rules";
const PHONE = "/phone";
const REFER = "/refer";
const TALK = "/talk"; // sets up the order story and opens Max; opening it again starts afresh

function usePath(): [string, (path: string) => void] {
  const [path, setPath] = useState(location.pathname);
  useEffect(() => {
    const onPop = () => setPath(location.pathname);
    addEventListener("popstate", onPop);
    return () => removeEventListener("popstate", onPop);
  }, []);
  return [
    path,
    (to) => {
      history.pushState(null, "", to);
      setPath(to);
      scrollTo(0, 0);
    },
  ];
}

export function Site() {
  const account = useAccount();
  const [path, go] = usePath();
  const [today, setToday] = useState(false); // "Maximize today": hides everything we'd add
  const [notes, setNotes] = useState(true);
  const [chatOpen, setChatOpen] = useState(false);
  const [chats, setChats] = useState(0); // "Start over" also starts a new chat
  const problem = useProblem();

  useEffect(() => {
    if (location.pathname === TALK) act(setUpStory().then(() => setChatOpen(true)));
  }, []);

  const page = [CLAIMS, RULES, PHONE, REFER].includes(path) ? path : BRAND;

  const docked = !today && page !== PHONE;

  const link = (to: string, label: ReactNode, className = "") => (
    <a
      href={to}
      className={`${className} ${page === to ? "on" : ""}`}
      aria-current={page === to ? "page" : undefined}
      onClick={(e: MouseEvent) => {
        e.preventDefault();
        go(to);
      }}
    >
      {label}
    </a>
  );

  return (
    <div className={`site ${today ? "today" : ""} ${notes && !today ? "notes" : ""}`}>
      <DemoBar
        account={account}
        today={today}
        setToday={setToday}
        notes={notes}
        setNotes={setNotes}
        onStartOver={() => setChats(chats + 1)}
      />
      <nav className="mx-nav">
        <button className="logo" onClick={() => go(BRAND)} aria-label="Maximize-style site, home">
          <img
            src="https://savemax.s3.ap-south-1.amazonaws.com/website/whute-ui/Homepage/Maximize+logo.png"
            alt="Maximize"
          />
        </button>
        <div className="search" aria-hidden="true">
          <span>Search Flipkart</span>
          <i>
            <Icon name="search" size={18} />
          </i>
        </div>
        <div className="links">
          <span>Gift Cards</span>
          <span>Coupons</span>
          {link(BRAND, "Cashback")}
          <span>Travel</span>
          <span>MaxCoins</span>
          {!today && link(CLAIMS, <ClaimsLabel account={account} />, "fresh")}
          {!today && link(RULES, "Rules", "fresh")}
          {!today && link(PHONE, "Phone", "fresh")}
          {!today && link(REFER, "Refer", "fresh")}
        </div>
        <b className="avatar" aria-label="Riya, sample user">
          R
        </b>
      </nav>

      <main className="page">
        {today && page !== BRAND ? (
          <p className="gone">
            {page === REFER
              ? "Maximize already has Refer & Earn. Switch to “With Max” to see how we would build it."
              : "This page doesn’t exist on Maximize today. Missing cashback goes through WhatsApp or email support."}
          </p>
        ) : page === CLAIMS ? (
          <Claims account={account} onInvite={() => go(REFER)} />
        ) : page === RULES ? (
          <Rules key={chats} account={account} />
        ) : page === PHONE ? (
          <Phone account={account} />
        ) : page === REFER ? (
          <Refer account={account} />
        ) : (
          <BrandPage account={account} today={today} onRefer={() => go(REFER)} />
        )}
      </main>

      {problem && (
        <p className="toast" role="alert">
          {problem}
          <button onClick={clearProblem}>Close</button>
        </p>
      )}

      <div className="dock" hidden={!docked}>
        {/* Hidden, not removed, when closed: the conversation is still there when Max is opened again. */}
        <section className="dock-panel" aria-label="Max" hidden={!chatOpen}>
          <Chat key={chats} dock={{ open: docked && chatOpen, onClose: () => setChatOpen(false) }} />
        </section>
        {docked && !chatOpen && (
          <>
            {page !== CLAIMS && page !== RULES && <Nudge account={account} onReview={() => go(CLAIMS)} />}
            <button className="fab" onClick={() => setChatOpen(true)}>
              <Spark /> Ask Max
            </button>
          </>
        )}
      </div>
    </div>
  );
}

const needsAction = (account: Account | null) => account?.orders.filter((o) => o.status === "file_now") ?? [];

function ClaimsLabel({ account }: { account: Account | null }) {
  const count = needsAction(account).length;
  return <>My Claims {count > 0 && <b className="count">{count}</b>}</>;
}

/** Max speaks first: the user hasn't noticed the missing cashback yet. */
function Nudge({ account, onReview }: { account: Account | null; onReview: () => void }) {
  const order = needsAction(account)[0];
  if (!order) return null;
  return (
    <section className="nudge note" data-note="Max noticed first" role="status">
      <b>Your {order.store} cashback hasn’t tracked</b>
      <p>
        {order.cashback && `Up to ${order.cashback}. `}The claim is filled in. Last day: {order.last_day}.
      </p>
      <button className="btn fill" onClick={onReview}>
        Review claim
      </button>
    </section>
  );
}

export function Spark() {
  return (
    <svg className="spark" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z" />
    </svg>
  );
}

type BarProps = {
  account: Account | null;
  today: boolean;
  setToday: (today: boolean) => void;
  notes: boolean;
  setNotes: (notes: boolean) => void;
  onStartOver: () => void;
};

function DemoBar({ account, today, setToday, notes, setNotes, onStartOver }: BarProps) {
  return (
    <div className="demo-bar">
      <p>
        <b>Concept demo</b> Orders, cards and people are sample data. Not a Maximize product.
      </p>
      {account && (
        <div className="clock">
          Demo date: <b>{account.today}</b>
          {account.jump_to && (
            <button onClick={() => act(moveClock(account.jump_to))}>Jump to {account.jump_to_label}</button>
          )}
          <button onClick={() => act(resetDemo().then(onStartOver))}>Start over</button>
        </div>
      )}
      <div className="seg" role="group" aria-label="Version">
        <button aria-pressed={today} onClick={() => setToday(true)}>
          Maximize today
        </button>
        <button aria-pressed={!today} onClick={() => setToday(false)}>
          With Max
        </button>
      </div>
      <label>
        <input type="checkbox" checked={notes} disabled={today} onChange={(e) => setNotes(e.target.checked)} />
        Mark what’s new
      </label>
    </div>
  );
}
