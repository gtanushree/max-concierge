import { type ReactNode, useState } from "react";
import { type Account, act, protect, submitClaim } from "../lib/account";
import { ConsentText } from "./BrandPage";
import { Timeline } from "./Claims";
import { ShareProof } from "./ShareProof";
import { Spark } from "./Site";

/** The same account inside the app. These three screens are live: they change as the demo does. */
export function Phone({ account }: { account: Account | null }) {
  const [sharing, setSharing] = useState(false);
  if (!account) return null;
  const ready = account.orders.find((o) => o.status === "file_now");
  const order = ready ?? account.orders.find((o) => o.status !== "tracked");
  const asked = account.visits_without_order[0];
  const isOn = account.protected.includes("flipkart");
  return (
    <>
      <h1>In the app</h1>
      <p className="lead">
        The same account on iPhone and Android. An iPhone app can’t see inside another app, so there the user shares a
        screenshot. On Android it can be saved automatically.
      </p>
      <div className="phones">
        <Frame title="Permission" note="Asked once, in plain words">
          <div className="sheet">
            <ConsentText />
            <button className="btn big fill" onClick={() => act(protect("flipkart", !isOn))}>
              {isOn ? "Turn off" : "Turn on"}
            </button>
          </div>
        </Frame>
        <Frame title="Home" note="Max speaks first">
          {ready ? (
            <section className="alert">
              <b>{ready.store} cashback not tracked</b>
              <p>
                {ready.cashback && `Up to ${ready.cashback}. `}Your claim is ready. Last day: {ready.last_day}.
              </p>
            </section>
          ) : asked ? (
            <section className="alert">
              <b>Did you buy at {asked.store}?</b>
              <p>You opened it on {asked.opened_on}, but we haven’t seen an order.</p>
            </section>
          ) : order?.status === "waiting" ? (
            <section className="alert calm">
              <b>Your {order.store} order is saved</b>
              <p>If the cashback hasn’t tracked by {order.file_from}, your claim will be ready.</p>
            </section>
          ) : (
            <p className="quiet-note">Nothing needs you right now.</p>
          )}
          {sharing ? (
            <ShareProof visit={asked} onDone={() => setSharing(false)} />
          ) : (
            <button className="btn big ghost" onClick={() => setSharing(true)}>
              Share an order screenshot
            </button>
          )}
          <div className="tiles" aria-hidden="true">
            {["Flipkart", "Myntra", "Ajio", "Nykaa"].map((name) => (
              <span key={name}>{name}</span>
            ))}
          </div>
        </Frame>
        <Frame title="Claim" note="Already filled in">
          {order ? (
            <>
              <h3>{order.store}</h3>
              <dl>
                <dt>Order</dt>
                <dd>{order.number}</dd>
                <dt>Amount</dt>
                <dd>{order.amount}</dd>
                <dt>Last day to claim</dt>
                <dd>{order.last_day ?? "None"}</dd>
              </dl>
              <Timeline order={order} />
              {order.status === "file_now" && (
                <button className="btn big fill" onClick={() => act(submitClaim(order.id))}>
                  Submit claim
                </button>
              )}
            </>
          ) : (
            <p className="quiet-note">When an order is saved, it shows up here.</p>
          )}
        </Frame>
      </div>
    </>
  );
}

function Frame({ title, note, children }: { title: string; note: string; children: ReactNode }) {
  return (
    <figure>
      <figcaption>
        <b>{title}</b> {note}
      </figcaption>
      <div className="phone">
        <div className="screen">
          <header>
            <span>{title}</span>
            <Spark />
          </header>
          <div className="scroll">{children}</div>
        </div>
      </div>
    </figure>
  );
}
