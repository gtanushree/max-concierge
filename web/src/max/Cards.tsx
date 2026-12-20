import { useState } from "react";
import { submitClaim, useAccount } from "../lib/account";
import type { Card, ClaimFacts, PayOption, Reason, ReferralFacts, Rule } from "../lib/api";
import { ClaimKit } from "./ClaimKit";

export function FactCard({ card }: { card: Card }) {
  if (card.tool === "check_missing_cashback" || card.tool === "file_claim") return <ClaimCard facts={card.facts} />;
  if (card.tool === "compare_payment_options") {
    const { store, order_amount, best_first, why } = card.facts;
    return <PayCard title={`Ways to pay ${order_amount} at ${store}`} options={best_first} why={why} gain="saving" />;
  }
  if (card.tool === "choose_card") {
    const { store, gift_card_value, best_first, why } = card.facts;
    const title = `Cards for a ${gift_card_value} ${store} gift card`;
    return <PayCard title={title} options={best_first} why={why} gain="reward" />;
  }
  if (card.tool === "check_referrals") return <ReferralCard facts={card.facts} />;
  return (
    <section className="card">
      <h3>{card.facts.store} rules on file</h3>
      <Rules rules={card.facts.rules} />
    </section>
  );
}

function ReferralCard({ facts }: { facts: ReferralFacts }) {
  const asked = facts.asked_about?.toLowerCase();
  const one = facts.friends.filter((f) => f.name.toLowerCase() === asked);
  return (
    <section className="card">
      <h3>{one.length ? "Your referral" : `Referrals: ${facts.earned} earned, ${facts.on_the_way} on the way`}</h3>
      <ul className="why">
        {(one.length ? one : facts.friends).map((friend) => (
          <li key={friend.id}>
            <b>{friend.name}.</b> {friend.detail}
          </li>
        ))}
      </ul>
      <p className="aside">{facts.how_it_works}</p>
    </section>
  );
}

const VERDICT: Record<ClaimFacts["status"], string> = {
  tracked: "If it’s tracked, there’s nothing to claim",
  waiting: "Wait for now",
  file_now: "File the claim now",
  too_late: "Too late to claim",
  no_claims: "This store doesn’t accept claims",
  claimed: "Claim sent",
};

type Step = { label: string; day: string; kind: "past" | "now" | "next" | "end" };

function steps(f: ClaimFacts): Step[] {
  const ordered: Step = { label: "Ordered", day: f.ordered_on, kind: "past" };
  const today: Step = { label: "Today", day: f.today, kind: "now" };
  const last: Step = { label: "Last day to claim", day: f.last_day_to_claim ?? "", kind: "end" };
  switch (f.status) {
    case "tracked":
      return [ordered, today];
    case "claimed":
      return [ordered, { label: "Claim sent", day: f.claimed_on ?? "", kind: "past" }, today];
    case "too_late":
      return [ordered, { ...last, kind: "past" }, today];
    case "file_now":
      return [ordered, today, last];
    case "no_claims": {
      const tracking = f.tracking_can_take_until ?? "";
      return f.tracking_over
        ? [ordered, { label: "Tracking should have finished", day: tracking, kind: "past" }, today]
        : [ordered, today, { label: "Tracking can take until", day: tracking, kind: "next" }];
    }
    case "waiting":
      return [
        ordered,
        today,
        { label: "File if still not tracked", day: f.if_still_not_tracked_file_from ?? "", kind: "next" },
        last,
      ];
  }
}

function ClaimCard({ facts }: { facts: ClaimFacts }) {
  return (
    <section className={`card ${facts.status}`}>
      <h3>{VERDICT[facts.status]}</h3>
      {facts.assumption && <p className="aside">If the app doesn’t show it as tracked</p>}
      <ol className="line">
        {steps(facts).map((step) => (
          <li key={step.label} className={step.kind}>
            <b>{step.day}</b>
            <span>{step.label}</span>
          </li>
        ))}
      </ol>
      {facts.order && (
        <p className="aside">
          Order {facts.order.number}, {facts.order.amount}
        </p>
      )}
      {facts.order && facts.status === "file_now" && <SubmitClaim orderId={facts.order.id} />}
      {facts.claim_kit && !facts.order && (
        <ClaimKit
          kit={facts.claim_kit}
          store={facts.store}
          sendFrom={facts.status === "waiting" ? (facts.if_still_not_tracked_file_from ?? null) : null}
        />
      )}
      <Why reasons={facts.why} rules={facts.rules} />
    </section>
  );
}

function SubmitClaim({ orderId }: { orderId: string }) {
  const [state, setState] = useState<"ready" | "sending" | "sent" | string>("ready");
  // Max may have filed it since, after a "yes" in the chat or on the call.
  const filed = useAccount()?.orders.find((order) => order.id === orderId)?.status === "claimed";
  const send = () => {
    setState("sending");
    submitClaim(orderId).then(
      () => setState("sent"),
      (error: Error) => setState(error.message),
    );
  };
  if (filed || state === "sent") return <p className="sent">Claim submitted. You’ll see it in My Claims.</p>;
  return (
    <div className="copy">
      <button className="solid" onClick={send} disabled={state === "sending"}>
        Submit claim
      </button>
      <p role="status">
        {state === "ready" || state === "sending" ? "Already filled in from your saved order." : state}
      </p>
    </div>
  );
}

type PayProps = { title: string; options: PayOption[]; why: Reason[]; gain: "saving" | "reward" };

export function PayCard({ title, options, why, gain }: PayProps) {
  const rules = new Map(options.flatMap((option) => option.rules).map((rule) => [rule.id, rule]));
  const what = gain === "saving" ? "cashback" : "reward";
  return (
    <section className="card">
      <h3>
        {title} <span className="sample">{gain === "saving" ? "Sample offers" : "Sample cards"}</span>
      </h3>
      <ol className="pay">
        {options.map((option) => (
          <li key={option.label}>
            <div>
              <b>{option.label}</b>
              <span>
                {option.chance_it_arrives_percent === null
                  ? "Certain, off the price"
                  : `${option.saving_that_may_not_arrive} ${what}, ${option.chance_it_arrives_percent}% likely to arrive`}
              </span>
              {option.suggest_small_test_first && <span className="test">Try ₹100 first</span>}
            </div>
            <strong>
              {option.expected_saving}
              <span>expected {gain}</span>
            </strong>
          </li>
        ))}
      </ol>
      <Why reasons={why} rules={[...rules.values()]} />
    </section>
  );
}

function Why({ reasons, rules }: { reasons: Reason[]; rules: Rule[] }) {
  return (
    <details>
      <summary>Why this answer</summary>
      <ol className="why">
        {reasons.map((reason) => (
          <li key={reason.text}>
            {reason.text} {reason.rule && <code>{reason.rule}</code>}
          </li>
        ))}
      </ol>
      {rules.length > 0 && (
        <>
          <h4>Rules used, and where we read them</h4>
          <Rules rules={rules} />
        </>
      )}
    </details>
  );
}

function Rules({ rules }: { rules: Rule[] }) {
  return (
    <ul className="rules">
      {rules.map((rule) => (
        <li key={rule.id}>
          <code>{rule.id}</code>
          <div>
            {rule.statement}
            {rule.url ? (
              <a href={rule.url} target="_blank" rel="noreferrer">
                {rule.source}, read {rule.checked_on}
              </a>
            ) : (
              <small>
                {rule.source}, approved {rule.checked_on}
              </small>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
