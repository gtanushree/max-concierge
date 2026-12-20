import { type ChangeEvent, type FormEvent, useState } from "react";
import { type ReadOrder, readScreenshot, saveOrder } from "../lib/account";
import { Icon } from "./Icon";

// The order of this list matches the stores whose rules are on file.
const STORES = ["flipkart", "myntra", "ajio", "nykaa", "nykaa fashion", "tata cliq", "croma", "firstcry", "boat"];

/** For orders placed in a store's own app: read a screenshot, let the user check it, then save the order. */
export function ShareProof({ onDone, visit }: { onDone: () => void; visit?: { id: string; brand: string } }) {
  const [state, setState] = useState<"pick" | "reading" | "check">("pick");
  const [order, setOrder] = useState<ReadOrder | null>(null);
  const [amount, setAmount] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const pick = async (event: ChangeEvent<HTMLInputElement>) => {
    const picture = event.target.files?.[0];
    event.target.value = ""; // so choosing the same picture again counts
    if (!picture) return;
    setProblem(null);
    setState("reading");
    try {
      const read = await readScreenshot(picture);
      setOrder(read);
      setAmount(read.amount_paise === null ? "" : String(read.amount_paise / 100));
      setState("check");
    } catch (error) {
      setProblem((error as Error).message);
      setState("pick");
    }
  };

  const save = async (event: FormEvent) => {
    event.preventDefault();
    if (!order) return;
    try {
      // The visit it answers, unless the picture turned out to be from another store.
      const visitId = visit?.brand === order.brand ? visit?.id : undefined;
      await saveOrder({ ...order, amount_paise: Math.round(Number(amount) * 100) }, visitId);
      onDone();
    } catch (error) {
      setProblem((error as Error).message);
    }
  };

  return (
    <section className="share">
      {state !== "check" || !order ? (
        <label className="drop">
          <Icon name="picture" size={28} />
          <b>{state === "reading" ? "Reading your order…" : "Choose a screenshot"}</b>
          <span>We copy the order details and don’t keep the picture.</span>
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp"
            disabled={state === "reading"}
            onChange={(e) => void pick(e)}
          />
        </label>
      ) : (
        <form onSubmit={(e) => void save(e)}>
          <h3>Is this right?</h3>
          <label>
            Store
            <select required value={order.brand ?? ""} onChange={(e) => setOrder({ ...order, brand: e.target.value })}>
              <option value="" disabled>
                Choose
              </option>
              {STORES.map((store) => (
                <option key={store} value={store}>
                  {store.replace(/\b\w/g, (c) => c.toUpperCase())}
                </option>
              ))}
            </select>
          </label>
          <label>
            Order number
            <input
              required
              value={order.number ?? ""}
              onChange={(e) => setOrder({ ...order, number: e.target.value })}
            />
          </label>
          <label>
            Amount, ₹
            <input
              required
              inputMode="decimal"
              pattern="\d+(\.\d{1,2})?"
              title="Digits only, such as 1999.50"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
            />
          </label>
          <label>
            Order date
            <input
              required
              type="date"
              value={order.ordered_on ?? ""}
              onChange={(e) => setOrder({ ...order, ordered_on: e.target.value })}
            />
          </label>
          <button className="btn big fill">Save this order</button>
        </form>
      )}
      {problem && <p role="alert">{problem}</p>}
      <button className="text" onClick={onDone}>
        Cancel
      </button>
    </section>
  );
}
