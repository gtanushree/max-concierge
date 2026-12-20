import { useEffect, useRef, useState } from "react";
import { type Account, act, addSampleOrder, getPay, openStore, protect } from "../lib/account";
import type { PayFacts } from "../lib/api";
import { PayCard } from "../max/Cards";
import { Icon } from "./Icon";

const BRAND = "flipkart";
// The made-up store: its own server here, a folder of the same address on a shared link.
const STORE_URL = import.meta.env.DEV ? "http://localhost:5181/" : "/store/";

async function leaveForStore() {
  const visit = await openStore(BRAND);
  location.assign(`${STORE_URL}?mx=${visit.id}`);
}

type PageProps = { account: Account | null; today: boolean; onRefer: () => void };

export function BrandPage({ account, today, onRefer }: PageProps) {
  const [asking, setAsking] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const isOn = account?.protected.includes(BRAND) ?? false;
  const leave = () => void leaveForStore().catch((e: Error) => setProblem(e.message));

  return (
    <div className="cols">
      <div>
        <div className="box logo-box">
          <img src="https://savemax.s3.ap-south-1.amazonaws.com/WebP/brand-affiliate/flipkart.webp" alt="Flipkart" />
        </div>
        <section className="box how">
          <h3>Cashback Tracking &amp; How It Works</h3>
          <ol className="steps">
            <li>
              <b>STEP 1</b>Apply and complete your purchase or application via Maximize
            </li>
            <li>
              <b>STEP 2</b>Your order is tracked within 30 days. Not tracked? Raise a missing cashback request before
              the 10th of the following month.
            </li>
            <li>
              <b>STEP 3</b>Cashback validation takes 45–90 days as per programme terms.
            </li>
            <li>
              <b>STEP 4</b>Assured cashback credited to your account within 90-120 days of attribution.
            </li>
          </ol>
        </section>
      </div>
      <div>
        <section className="box offer">
          <h1>Upto 6.7% Cashback</h1>
          <div className="ctas">
            <button className="btn big fill" onClick={() => (today || isOn ? leave() : setAsking(true))}>
              Take me to Flipkart <Icon name="arrow" size={20} />
            </button>
            <button className="btn big outline" disabled={today} onClick={onRefer}>
              Refer &amp; Earn
            </button>
          </div>
          {problem && <p role="alert">{problem}</p>}
          {!today && (
            <div className="proof note" data-note="Order protection">
              <Icon name="shield" />
              <p>
                <b>{isOn ? "Your order is protected" : "Protect your order"}</b>
                {isOn
                  ? "We save the order number and amount when Flipkart confirms it."
                  : "If the cashback goes missing, your claim is already filled in."}
              </p>
              <button className="text" onClick={() => (isOn ? act(protect(BRAND, false)) : setAsking(true))}>
                {isOn ? "Turn off" : "How it works"}
              </button>
            </div>
          )}
        </section>

        {!today && import.meta.env.PROD && <GetExtension account={account} />}
        {!today && <WaysToPay />}

        <section className="box before">
          <h3>Before you shop</h3>
          <ul className="tips">
            <Tip icon="cart" title="Empty Your Cart First">
              Remove existing cart items before adding new ones.
            </Tip>
            <Tip icon="tabs" title="Don't Switch Tabs or Browsers">
              Complete your purchase in this session.
            </Tip>
            {today ? (
              <Tip icon="record" title="Screenrecord Your Order Confirmation">
                Record your order journey as proof, in case tracking fails.
              </Tip>
            ) : (
              <Tip icon="record" title="Proof of order" note="Replaces a manual step">
                Saved for you when the order is confirmed. No screen recording.
              </Tip>
            )}
            <Tip icon="badge" title="Brand Has the Final Say">
              Returns, cancellations, and gift card payments may not qualify.
            </Tip>
          </ul>
        </section>
      </div>
      {asking && (
        <Consent
          onClose={() => setAsking(false)}
          onChoose={(on) => {
            setAsking(false);
            if (on) void protect(BRAND, true).then(leave, (e: Error) => setProblem(e.message));
            else leave();
          }}
        />
      )}
    </div>
  );
}

type TipProps = { icon: "cart" | "tabs" | "record" | "badge"; title: string; note?: string; children: string };

function Tip({ icon, title, note, children }: TipProps) {
  return (
    <li className={note ? "note" : undefined} data-note={note}>
      <Icon name={icon} />
      <p>
        <b>{title}</b>
        {children}
      </p>
    </li>
  );
}

/** Only on a shared link, where the visitor doesn't have the extension yet. */
function GetExtension({ account }: { account: Account | null }) {
  const [problem, setProblem] = useState<string | null>(null);
  const added = account?.orders.some((o) => o.brand === BRAND) ?? false;
  const add = () => {
    setProblem(null);
    addSampleOrder().catch((e: Error) => setProblem(e.message));
  };
  return (
    <section className="box offer get">
      <h3>Try the order story</h3>
      <p>
        <b>With the extension.</b> <a href="/max-extension.zip">Download it</a> and unzip it. In Chrome on a computer,
        open <code>chrome://extensions</code>, turn on Developer mode, choose “Load unpacked” and pick the folder. Then
        press “Take me to Flipkart” and buy the shoes.
      </p>
      <p>
        <b>Without it.</b> Add the order it would have saved, then press “Jump to” at the top of the page.
      </p>
      <button className="btn ghost" onClick={add} disabled={added}>
        {added ? "Added to My Claims" : "Add a sample order"}
      </button>
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}

function WaysToPay() {
  const [amount, setAmount] = useState("4000");
  const [facts, setFacts] = useState<PayFacts | null>(null);
  useEffect(() => {
    let wanted = true;
    if (Number(amount) > 0)
      getPay(BRAND, amount, "fashion").then(
        (f) => wanted && setFacts(f),
        () => undefined,
      );
    return () => void (wanted = false);
  }, [amount]);
  return (
    <section className="box choose note" data-note="Best way to pay">
      <h3>Cashback or gift card?</h3>
      <label>
        For clothes worth ₹
        <input
          value={amount}
          inputMode="numeric"
          maxLength={6}
          size={6}
          aria-label="Order amount in rupees"
          onChange={(e) => setAmount(e.target.value.replace(/\D/g, ""))}
        />
      </label>
      {facts && (
        <div className="max-ui">
          <PayCard title="Best first" options={facts.best_first} why={facts.why} gain="saving" />
        </div>
      )}
    </section>
  );
}

const KEPT = [
  "Order number, amount and date",
  "Only from the order confirmation page",
  "Only if you came from Maximize",
];

export function ConsentText() {
  return (
    <>
      <h2>Protect this cashback?</h2>
      <p>If Flipkart doesn’t track your order, your claim will already be filled in. To do that we save:</p>
      <ul className="kept">
        {KEPT.map((line) => (
          <li key={line}>
            <Icon name="tick" size={18} /> {line}
          </li>
        ))}
        <li className="never">
          <Icon name="cross" size={18} /> Never payment, OTP or bank pages
        </li>
      </ul>
      <p>Turn it off any time. That also deletes what it saved, apart from claims you’ve sent.</p>
    </>
  );
}

function Consent({ onClose, onChoose }: { onClose: () => void; onChoose: (on: boolean) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);
  return (
    <dialog ref={dialog} className="consent" onClose={onClose}>
      <ConsentText />
      <div className="ctas">
        <button className="btn big ghost" onClick={() => onChoose(false)}>
          Not now
        </button>
        <button className="btn big fill" onClick={() => onChoose(true)}>
          Turn on and continue
        </button>
      </div>
    </dialog>
  );
}
