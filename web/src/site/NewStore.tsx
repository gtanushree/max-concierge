import { type FormEvent, useEffect, useState } from "react";
import { type Desk, type Draft, decideDraft, getDesk, readTerms } from "../lib/account";

/** The team's side: Claude drafts rules from a store's terms, and a person approves each one. */
export function NewStore({ onApproved }: { onApproved: (brand: string) => void }) {
  const [desk, setDesk] = useState<Desk | null>(null);
  const [store, setStore] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<"reading" | "deciding" | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [pointed, setPointed] = useState<string | null>(null);

  useEffect(() => {
    getDesk().then(
      (d) => {
        setDesk(d);
        setStore(d.sample_store);
        setText(d.sample_terms);
      },
      () => undefined,
    );
  }, []);
  if (!desk) return null;

  const run = async (kind: "reading" | "deciding", work: () => Promise<void>) => {
    setBusy(kind);
    setProblem(null);
    await work().catch((error: Error) => setProblem(error.message));
    setBusy(null);
  };
  const read = (e: FormEvent) => {
    e.preventDefault();
    void run("reading", async () => setDesk(await readTerms(store, text)));
  };
  const decide = (drafts: Draft[], approve: boolean) =>
    run("deciding", async () => {
      for (const draft of drafts) setDesk(await decideDraft(draft.id, approve));
      if (approve && desk.store) onApproved(desk.store.toLowerCase());
    });

  const ready = desk.drafts.filter((d) => d.state === "waiting" && !d.problem);
  const approved = desk.drafts.filter((d) => d.state === "approved").length;
  return (
    <section className="box new-store note" data-note="AI for Maximize’s team">
      <h2>Add a store in a minute</h2>
      <p>
        Paste a store’s cashback terms. Claude drafts the rules and quotes the line behind each one. Code checks the
        quote and the numbers, and nothing reaches Max until a person approves it.
      </p>
      {desk.store === null ? (
        <form onSubmit={read}>
          <label>
            Store
            <input value={store} onChange={(e) => setStore(e.target.value)} maxLength={40} required />
          </label>
          <label>
            Terms
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={11}
              minLength={40}
              maxLength={12000}
              required
            />
          </label>
          <button className="btn big fill" disabled={busy !== null}>
            {busy ? "Claude is reading the terms…" : "Draft the rules"}
          </button>
          <small>Kapda Junction is a made-up store, and so are these terms.</small>
        </form>
      ) : (
        <>
          <div className="work">
            <div className="source" tabIndex={0} role="region" aria-label={`${desk.store} terms`}>
              {marked(desk.text, desk.drafts, pointed)}
            </div>
            <ul className="drafts" tabIndex={0} aria-label="Drafted rules">
              {desk.drafts.map((draft) => (
                <li
                  key={draft.id}
                  className={draft.state}
                  onMouseEnter={() => setPointed(draft.id)}
                  onMouseLeave={() => setPointed(null)}
                >
                  <div>
                    {draft.statement}
                    <q>{draft.quote}</q>
                  </div>
                  <div className="bar">
                    {draft.state !== "waiting" ? (
                      <b>{draft.state === "approved" ? "Approved" : "Rejected"}</b>
                    ) : (
                      <>
                        {!draft.problem && (
                          <button
                            className="btn fill"
                            disabled={busy !== null}
                            onClick={() => void decide([draft], true)}
                          >
                            Approve
                          </button>
                        )}
                        <button
                          className="btn ghost"
                          disabled={busy !== null}
                          onClick={() => void decide([draft], false)}
                        >
                          Reject
                        </button>
                      </>
                    )}
                  </div>
                  {draft.problem && <p className="cant">Can’t be used. {draft.problem}</p>}
                </li>
              ))}
            </ul>
          </div>
          <div className="bar">
            {ready.length > 1 && (
              <button className="btn big fill" disabled={busy !== null} onClick={() => void decide(ready, true)}>
                Approve the {ready.length} that are left
              </button>
            )}
            <button
              className="btn big ghost"
              disabled={busy !== null}
              onClick={() => setDesk({ ...desk, store: null })}
            >
              Read other terms
            </button>
          </div>
          {approved > 0 && ready.length === 0 && (
            <p role="status">
              Max can now answer about {desk.store}. Ask him: “{desk.store} ka cashback nahi aaya”.
            </p>
          )}
        </>
      )}
      {problem && <p role="alert">{problem}</p>}
    </section>
  );
}

/** The terms with each drafted rule's line marked. */
function marked(text: string, drafts: Draft[], pointed: string | null) {
  const spots = drafts
    .flatMap((draft) => {
      const words = draft.quote
        .trim()
        .split(/\s+/)
        .map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
      const found = new RegExp(words.join("\\s+"), "i").exec(text);
      return found ? [{ id: draft.id, from: found.index, to: found.index + found[0].length }] : [];
    })
    .sort((a, b) => a.from - b.from);
  const parts = [];
  let at = 0;
  for (const { id, from, to } of spots) {
    if (from < at) continue; // two rules from one line: mark it once
    parts.push(
      text.slice(at, from),
      <mark key={id} className={id === pointed ? "on" : undefined}>
        {text.slice(from, to)}
      </mark>,
    );
    at = to;
  }
  return [...parts, text.slice(at)];
}
