// Runs on the store's pages, but never on the payment page: the manifest leaves that out, so this code isn't
// even loaded there. It reads an order only on the confirmation page, and only four details of it.
const ask = async (message) => {
  const { data, error } = await chrome.runtime.sendMessage(message);
  if (error) throw new Error(error);
  return data;
};

const CATEGORIES = { shoes: "fashion", clothing: "fashion", beauty: "beauty", electronics: "electronics" };

function readOrder() {
  for (const script of document.querySelectorAll('script[type="application/ld+json"]')) {
    let data;
    try {
      data = JSON.parse(script.textContent);
    } catch {
      continue;
    }
    const paise = Math.round(Number(data?.price) * 100);
    if (data?.["@type"] !== "Order" || data.priceCurrency !== "INR" || !data.orderNumber || !(paise > 0)) continue;
    return {
      number: String(data.orderNumber),
      amount_paise: paise,
      ordered_on: String(data.orderDate).slice(0, 10),
      item: CATEGORIES[String(data.orderedItem?.category).toLowerCase()] ?? null,
    };
  }
  return null;
}

const STYLE = `
  :host { all: initial; }
  section { position: fixed; z-index: 2147483647; top: 16px; right: 16px; width: 340px; box-sizing: border-box; padding: 20px;
    border-radius: 18px; background: #fff; color: #293142; font: 15px/1.45 "Google Sans", system-ui, sans-serif;
    box-shadow: 0 2px 8px rgb(16 24 40 / .12), 0 26px 60px -10px rgb(16 24 40 / .4); animation: in .35s ease-out; }
  section.small { width: auto; padding: 12px 18px 12px 14px; display: flex; align-items: center; gap: 10px; border-radius: 14px; }
  h2 { display: flex; align-items: center; gap: 10px; margin: 0; font-size: 18px; font-weight: 620; }
  i { flex: none; display: grid; place-items: center; width: 28px; height: 28px; border-radius: 50%; background: #1f8e5a; }
  svg { width: 18px; fill: none; stroke: #fff; stroke-width: 2.6; stroke-linecap: round; stroke-linejoin: round; }
  p { margin: 6px 0 0; color: #5a6272; font-size: 14px; }
  .small p { margin: 0; color: #293142; font-weight: 600; }
  dl { display: grid; grid-template-columns: auto 1fr; gap: 8px 16px; margin: 16px 0; padding: 14px; border-radius: 12px; background: #f4f5f7; font-size: 14.5px; }
  dt { color: #5a6272; } dd { margin: 0; text-align: right; font-weight: 600; }
  div { display: flex; justify-content: space-between; margin-top: 14px; }
  button { padding: 8px 0; border: 0; background: none; font: inherit; font-size: 14px; font-weight: 600; color: #17704a; cursor: pointer; }
  button:hover { text-decoration: underline; }
  @keyframes in { from { opacity: 0; transform: translateY(-12px); } }
  @media (prefers-reduced-motion: reduce) { section { animation: none; } }`;

let host;
/** Shows a small card on the page, kept apart from the store's own styles and scripts. */
function show(className, ...children) {
  host?.remove();
  host = document.createElement("max-order-protection");
  const root = host.attachShadow({ mode: "closed" });
  root.append(element("style", STYLE), element("section", ...children));
  root.lastChild.className = className;
  root.lastChild.setAttribute("role", "status");
  document.documentElement.append(host);
}

function element(tag, ...children) {
  const node = document.createElement(tag);
  node.append(...children); // strings are added as text, never as HTML
  return node;
}

function tick() {
  const mark = element("i");
  mark.innerHTML = '<svg viewBox="0 0 24 24"><path d="M6 12.5l4 4 8-9"/></svg>';
  return mark;
}

function button(label, onClick) {
  const node = element("button", label);
  node.addEventListener("click", onClick);
  return node;
}

function showSaved(order, visit) {
  const rows = [
    ["Store", visit.store],
    ["Order", order.number],
    ["Amount", order.amount],
    ["Cashback", order.cashback ? `up to ${order.cashback}` : "to be confirmed"],
  ];
  const details = element("dl", ...rows.flatMap(([name, value]) => [element("dt", name), element("dd", value)]));
  const actions = element(
    "div",
    button("Delete", async () => {
      const done = await ask({ type: "remove", id: order.id }).then(
        () => true,
        () => false,
      );
      if (done) show("small", element("p", "Deleted. Nothing from this order is kept."));
      else details.after(element("p", "Not deleted. Please try again."));
    }),
    button("Close", () => host.remove()),
  );
  show(
    "",
    element("h2", tick(), "Proof saved"),
    element("p", `You came from Maximize on ${visit.opened_at}.`),
    details,
    element("p", "Only these details are saved, not the page. If the cashback goes missing, your claim is ready."),
    actions,
  );
}

async function main() {
  const arrivedFrom = new URLSearchParams(location.search).get("mx");
  const visit = await ask(arrivedFrom ? { type: "arrived", id: arrivedFrom } : { type: "visit" });
  if (!visit?.protected) return;

  if (location.pathname.includes("/order-confirmed")) {
    const order = readOrder();
    const saved = order && (await ask({ type: "confirmed", order }));
    if (saved) showSaved(saved, visit);
  } else if (arrivedFrom) {
    show("small", tick(), element("p", "Your cashback is protected"));
    setTimeout(() => host.remove(), 5000);
  }
}

chrome.runtime.onMessage.addListener((message, _, reply) => {
  if (message.type === "are-you-here") reply(true);
});

main().catch((error) => console.info("Max:", error.message));
