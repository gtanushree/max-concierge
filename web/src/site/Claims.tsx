import { useState } from "react";
import { type Account, type Order, act, deleteOrder, noOrder, submitClaim } from "../lib/account";
import { Icon } from "./Icon";
import { ShareProof } from "./ShareProof";

const RANK: Record<Order["status"], number> = {
  file_now: 0,
  waiting: 1,
  claimed: 2,
  no_claims: 3,
  tracked: 4,
  too_late: 5,
};

export function Claims({ account, onInvite }: { account: Account | null; onInvite: () => void }) {
  const [sharing, setSharing] = useState<boolean | { id: string; brand: string }>(false);
  if (!account) return <p className="gone">Loading your claims…</p>;
  const orders = [...account.orders].sort((a, b) => RANK[a.status] - RANK[b.status]);
  const actions = orders.filter((o) => o.status === "file_now").length + account.visits_without_order.length;
  return (
    <div className="claims-page">
      <h1>My Claims</h1>
      <p className="lead">Every cashback we’re following for you, and anything that needs you.</p>
      <dl className="stats">
        <div className="box">
          <dt>Waiting to confirm</dt>
          <dd>{account.waiting_to_confirm}</dd>
        </div>
        <div className="box">
          <dt>Needs you</dt>
          <dd className={actions ? "amber" : undefined}>{actions}</dd>
        </div>
        <div className="box">
          <dt>Claims sent</dt>
          <dd>{orders.filter((o) => o.status === "claimed").length}</dd>
        </div>
      </dl>

      {account.visits_without_order.map((visit) => (
        <section key={visit.id} className="box ask note" data-note="Works on any phone">
          <div>
            <h2>Did you buy something at {visit.store}?</h2>
            <p>You went there from Maximize on {visit.opened_on}, but we haven’t seen an order.</p>
          </div>
          <button className="btn big ghost" onClick={() => act(noOrder(visit.id))}>
            No, I didn’t
          </button>
          <button className="btn big fill" onClick={() => setSharing(visit)}>
            Yes, add a screenshot
          </button>
        </section>
      ))}
      {sharing && <ShareProof visit={sharing === true ? undefined : sharing} onDone={() => setSharing(false)} />}

      <div className="cases">
        {orders.map((order) => (
          <Case key={order.id} order={order} onInvite={onInvite} />
        ))}
      </div>
      {!sharing && (
        <p className="lead">
          Ordered in the store’s own app?{" "}
          <button className="text" onClick={() => setSharing(true)}>
            Add a screenshot of the order
          </button>
        </p>
      )}
    </div>
  );
}

const TAG: Record<Order["status"], string> = {
  file_now: "Not tracked",
  waiting: "Not tracked yet",
  claimed: "Claim sent",
  no_claims: "No claims accepted",
  tracked: "Tracked",
  too_late: "Too late to claim",
};

type Event = { title: string; detail?: string; state: "done" | "now" | "next" };

function timeline(o: Order): Event[] {
  const events: Event[] = [];
  if (o.opened_at) events.push({ title: `Opened ${o.store} from Maximize`, detail: o.opened_at, state: "done" });
  events.push({ title: "Order placed", detail: `${o.ordered_on}. ${o.proof}`, state: "done" });
  switch (o.status) {
    case "tracked":
      return [...events, { title: "Tracked, being validated", detail: "Validation takes 45–90 days", state: "now" }];
    case "waiting":
      return [
        ...events,
        { title: "Waiting for it to track", detail: `Can take until ${o.tracking_until}`, state: "now" },
        {
          title: `We check again on ${o.file_from}`,
          detail: "If it’s still missing, your claim is ready",
          state: "next",
        },
      ];
    case "file_now":
      return [
        ...events,
        {
          title: "Still not tracked, so your claim is ready",
          detail: o.deadline_before_tracking_ends
            ? `Tracking can take until ${o.tracking_until}, but claims close on ${o.last_day}. So we don’t wait.`
            : `Claims close on ${o.last_day}`,
          state: "now",
        },
      ];
    case "claimed":
      return [
        ...events,
        { title: "Claim sent", detail: o.claimed_on ?? "", state: "done" },
        { title: "Waiting for the store’s answer", state: "now" },
      ];
    case "no_claims":
      return [
        ...events,
        {
          title: `${o.store} doesn’t accept claims`,
          detail: `Tracking can take until ${o.tracking_until}`,
          state: "now",
        },
      ];
    case "too_late":
      return [...events, { title: `The last day to claim was ${o.last_day}`, state: "now" }];
  }
}

export function Timeline({ order }: { order: Order }) {
  return (
    <ol className="events">
      {timeline(order).map((event) => (
        <li key={event.title} className={event.state}>
          {event.title}
          {event.detail && <small>{event.detail}</small>}
        </li>
      ))}
    </ol>
  );
}

function Case({ order, onInvite }: { order: Order; onInvite: () => void }) {
  const [problem, setProblem] = useState<string | null>(null);
  const ready = order.status === "file_now";
  return (
    <article
      className={`box case ${ready ? "ready note" : ""}`}
      data-note={ready ? "Filled in from saved proof" : undefined}
    >
      <header>
        <div>
          <h2>
            {order.store}
            {order.cashback && `, up to ${order.cashback}`}
          </h2>
          <p>
            Order {order.number}, {order.amount}, {order.ordered_on}
          </p>
        </div>
        <p>
          <span className={`tag ${order.status === "tracked" || order.status === "claimed" ? "good" : "warn"}`}>
            {TAG[order.status]}
          </span>
          {(ready || order.status === "waiting") && <small>Last day to claim: {order.last_day}</small>}
        </p>
      </header>
      <div className={order.message && order.status !== "waiting" ? "split" : undefined}>
        <Timeline order={order} />
        {order.message && order.status !== "waiting" && (
          <div className="letter">
            <h3>{ready ? "Your claim" : "What was sent"}</h3>
            <pre>{order.message}</pre>
          </div>
        )}
      </div>
      {(ready || order.status === "waiting") && (
        <footer>
          {ready && (
            <button
              className="btn big fill"
              onClick={() => void submitClaim(order.id).catch((e: Error) => setProblem(e.message))}
            >
              Submit claim
            </button>
          )}
          <button className="text" onClick={() => act(deleteOrder(order.id))}>
            Delete this order’s proof
          </button>
          {ready && <small>In this demo nothing is sent to Maximize or the store.</small>}
        </footer>
      )}
      {problem && <p role="alert">{problem}</p>}
      {order.status === "tracked" && (
        <p className="after-win">
          Know someone who would want this too?{" "}
          <button className="text" onClick={onInvite}>
            Invite them, and you both earn
          </button>
        </p>
      )}
      {order.status === "claimed" && (
        <p className="done">
          <Icon name="tick" size={18} /> Sent {order.claimed_on}. Max will tell you when there’s an answer.
        </p>
      )}
    </article>
  );
}
