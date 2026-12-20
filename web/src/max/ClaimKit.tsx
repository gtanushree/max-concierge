import { useState } from "react";
import type { ClaimKitFacts } from "../lib/api";

const PROOF = ["Order confirmation", "Screen recording of the order"] as const;

type Props = { kit: ClaimKitFacts; store: string; sendFrom: string | null };

/**
 * Gets a missing-cashback claim ready to send. What's typed here stays on this page: it goes neither to Max nor
 * to our server, and nothing is sent for the user. The message only says what they filled in or ticked.
 */
export function ClaimKit({ kit, store, sendFrom }: Props) {
  const [orderId, setOrderId] = useState("");
  const [amount, setAmount] = useState("");
  const [viaMaximize, setViaMaximize] = useState(false);
  const [proof, setProof] = useState<string[]>([]);
  const [copied, setCopied] = useState<"yes" | "failed" | null>(null);

  const message = [
    `Subject: Missing cashback, ${store} order of ${kit.ordered_on}`,
    "",
    "Hello,",
    `The cashback for my ${store} order isn't showing as tracked in the Maximize app.`,
    "",
    `Order ID: ${orderId.trim() || "[add]"}`,
    `Order date: ${kit.ordered_on}`,
    `Order amount: ${amount.trim() ? `₹${amount.trim()}` : "[add]"}`,
    "Registered mobile number: [add before sending]",
    ...(viaMaximize ? ["", `I opened ${store} through Maximize before ordering.`] : []),
    ...(proof.length ? ["", `Attached: ${proof.join(", ").toLowerCase()}.`] : []),
    "",
    "Please check this and tell me the result.",
  ].join("\n");
  const ready = orderId.trim() !== "" && amount.trim() !== "";

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(message);
      setCopied("yes");
    } catch {
      setCopied("failed");
    }
  };
  const tick = (item: string) =>
    setProof((all) =>
      all.includes(item) ? all.filter((p) => p !== item) : PROOF.filter((p) => p === item || all.includes(p)),
    );

  return (
    <details className="kit" open={sendFrom === null} onChange={() => setCopied(null)}>
      <summary>{sendFrom ? `Get the claim ready to send on ${sendFrom}` : "Your claim message"}</summary>
      <div className="fields">
        <label>
          Order ID
          <input value={orderId} onChange={(e) => setOrderId(e.target.value)} maxLength={60} autoComplete="off" />
        </label>
        <label>
          Order amount, ₹
          <input
            value={amount}
            onChange={(e) => setAmount(e.target.value.replace(/[^\d.,]/g, ""))}
            inputMode="decimal"
            maxLength={12}
            autoComplete="off"
          />
        </label>
      </div>
      <fieldset>
        <legend>Tick what’s true. Only that goes in the message.</legend>
        <label>
          <input type="checkbox" checked={viaMaximize} onChange={(e) => setViaMaximize(e.target.checked)} />I opened{" "}
          {store} through Maximize
        </label>
        {PROOF.map((item) => (
          <label key={item}>
            <input type="checkbox" checked={proof.includes(item)} onChange={() => tick(item)} />I have:{" "}
            {item.toLowerCase()}
          </label>
        ))}
      </fieldset>
      <pre>{message}</pre>
      <div className="copy">
        <button className="solid" onClick={() => void copy()} disabled={!ready}>
          {copied === "yes" ? "Copied" : "Copy message"}
        </button>
        <p role="status">
          {copied === "failed"
            ? "Copying was blocked. Select the text above instead."
            : ready
              ? `You send it yourself, to ${kit.send_to}.`
              : "Add the order ID and amount first."}
        </p>
      </div>
      <p className="aside">
        {kit.one_claim_only && "You can send only one claim, so attach all your proof. "}
        Never share an OTP or card number.
      </p>
    </details>
  );
}
