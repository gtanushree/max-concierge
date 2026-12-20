import { useEffect, useState } from "react";
import { type Scorecard, getScorecard } from "../lib/account";

/** The last saved run of the question set (backend/evals/scorecard.py). */
export function Score() {
  const [card, setCard] = useState<Scorecard | null>(null);
  useEffect(() => void getScorecard().then(setCard, () => undefined), []);
  if (!card) return null;
  const day = new Date(`${card.run_on}T00:00`).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return (
    <section className="box score note" data-note="Tested, with the results shown">
      <div>
        <h2>Does he answer correctly?</h2>
        <p className="big-number">
          {card.right} of {card.asked}
        </p>
        <p>
          The same {card.asked / card.languages.length} questions in each language, marked by code.
          {card.first_right < card.right &&
            ` The first run got ${card.first_right}. We fixed what it found and ran the same questions again.`}
        </p>
        <ul className="tally">
          {card.languages.map((l) => (
            <li key={l.name}>
              <span>{l.name}</span>
              <b>
                {l.right} of {l.asked}
              </b>
            </li>
          ))}
        </ul>
      </div>
      <div>
        <h2>What if the AI makes up a number?</h2>
        <p className="big-number">
          {card.caught} of {card.planted} caught
        </p>
        <p>
          We changed one date or amount at a time in Max’s real answers. Each reply is checked against the rules engine
          before anyone sees it, and that check stopped {card.caught === card.planted ? "every one" : `${card.caught}`}.
        </p>
        <small>
          A small test, run on {day} with sample orders. Max’s wording in the regional languages still needs a native
          speaker’s check.
        </small>
      </div>
      <details>
        <summary>See every question and answer</summary>
        <ul className="asked">
          {card.answers.map((a) => (
            <li key={a.question}>
              <span>{a.question}</span>
              <span>{a.reply}</span>
              <b className={a.right ? "" : "wrong"}>{a.right ? "Right" : "Wrong"}</b>
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
