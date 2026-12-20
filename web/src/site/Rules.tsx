import { useEffect, useState } from "react";
import { type Account, getCards, getRules, setSignals } from "../lib/account";
import type { CardFacts, RulesRow } from "../lib/api";
import { NewStore } from "./NewStore";
import { Score } from "./Score";

const VALUE = "20000";
const longDate = (iso: string) =>
  new Date(`${iso}T00:00`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });

export function Rules({ account }: { account: Account | null }) {
  const [added, setAdded] = useState({ brand: "flipkart", times: 0 });
  return (
    <>
      <h1>Why Max can be trusted</h1>
      <p className="lead">
        Max never works out a date or an amount himself. The rules engine does, from rules with a source, and from what
        happened to other users recently.
      </p>
      <Score />
      <NewStore onApproved={(brand) => setAdded(({ times }) => ({ brand, times: times + 1 }))} />
      {account && <Lab account={account} />}
      <RulesTable key={added.brand} first={added.brand} version={added.times} />
    </>
  );
}

/** The adaptive part: the advice changes by itself when rewards stop arriving. */
function Lab({ account }: { account: Account }) {
  const [facts, setFacts] = useState<CardFacts | null>(null);
  const { category_changed: changed, failed_today: failed } = account;
  useEffect(() => {
    let wanted = true;
    getCards("flipkart", VALUE).then(
      (f) => wanted && setFacts(f),
      () => undefined,
    );
    return () => void (wanted = false);
  }, [account.today, changed, failed]);
  const simulate = (nowChanged: boolean, nowFailed: number) =>
    setSignals(nowChanged, nowFailed, () => void getCards("flipkart", VALUE).then(setFacts, () => undefined));
  const best = facts?.best_first[0];
  if (!facts || !best) return null;

  const options = [...facts.best_first].sort((a, b) => a.label.localeCompare(b.label));
  const name = (label: string) => label.split(" (")[0];
  const switched = name(best.label) !== "Card A";
  return (
    <section className="box lab note" data-note="Advice that adapts by itself">
      <div className="controls">
        <h2>What if a card quietly stops paying?</h2>
        <p>
          A card’s reward depends on how the payment is categorised, and that can change without notice. Simulate it
          here.
        </p>
        <label className="switch">
          <input type="checkbox" checked={changed} onChange={(e) => simulate(e.target.checked, failed)} />
          <span>
            <b>Card A’s payments now count as a gift shop</b>
            The category code moved from 5399 to 5947, which some cards don’t reward.
          </span>
        </label>
        <label className="slider">
          <b>
            {failed} {failed === 1 ? "person" : "people"} got no reward on Card A today
          </b>
          <input
            type="range"
            min={0}
            max={24}
            value={failed}
            onChange={(e) => simulate(changed, Number(e.target.value))}
          />
        </label>
      </div>
      <div className="advice" aria-live="polite">
        <h3>For a {facts.gift_card_value} Flipkart gift card, Max now says</h3>
        <p className={`pick ${switched ? "switched" : ""}`}>
          Pay with {name(best.label)}
          {best.suggest_small_test_first && <span>Try ₹100 first</span>}
        </p>
        {options.map((option) => (
          <div key={option.label} className="meter">
            <p>
              <span>{option.label}</span>
              <b>{option.chance_it_arrives_percent}% likely to arrive</b>
            </p>
            <i>
              <i
                style={{ width: `${option.chance_it_arrives_percent}%` }}
                className={option === best ? "best" : undefined}
              />
            </i>
            <small>
              {option.saving_that_may_not_arrive} reward, so we count {option.expected_saving}
            </small>
          </div>
        ))}
        <small>Sample cards and reports. Ask Max the same question and he gives this answer too.</small>
      </div>
    </section>
  );
}

function RulesTable({ first, version }: { first: string; version: number }) {
  const [rules, setRules] = useState<RulesRow[]>([]);
  const [brand, setBrand] = useState(first);
  useEffect(() => void getRules().then(setRules, () => undefined), [version]);
  const brands = [...new Set(rules.map((r) => r.brand))];
  const rows = rules.filter((r) => r.brand === brand);
  return (
    <section className="box registry note" data-note="Every rule has a source">
      <header>
        <h2>The rulebook</h2>
        <div className="chips" role="group" aria-label="Store">
          {brands.map((b) => (
            <button key={b} aria-pressed={b === brand} onClick={() => setBrand(b)}>
              {storeName(rules.find((r) => r.brand === b)) ?? b}
            </button>
          ))}
        </div>
      </header>
      <div className="table">
        <table>
          <thead>
            <tr>
              <th>Rule</th>
              <th>What it says</th>
              <th>Where we read it</th>
              <th>Checked</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((rule) => (
              <tr key={rule.id}>
                <td>{rule.id}</td>
                <td>{rule.statement}</td>
                <td>
                  {rule.quote ? (
                    <>“{rule.quote}”</>
                  ) : (
                    <a href={rule.source.url} target="_blank" rel="noreferrer">
                      {rule.source.label}
                    </a>
                  )}
                </td>
                <td>{longDate(rule.verified_on)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const storeName = (rule?: RulesRow) =>
  rule?.quote ? rule.source.label.split(" · ")[0] : rule?.source.label.match(/· (.+?) (?:page|terms)/)?.[1];
