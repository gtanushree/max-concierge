const BRAND = "flipkart";
const STATUS = {
  waiting: (order) => `Waiting for it to track. Next check: ${order.file_from}`,
  file_now: (order) => `Not tracked. Last day to claim: ${order.last_day}`,
  claimed: (order) => `Claim sent ${order.claimed_on}`,
};
const byId = (id) => document.getElementById(id);

const ask = async (message) => {
  const { data, error } = await chrome.runtime.sendMessage(message);
  if (error) throw new Error(error);
  return data;
};

/** The first thing to say: a claim that is ready, then what Max is doing on this page. */
function headline({ visit, here }, isOn, ready) {
  if (ready) return ["alert", `Your ${ready.store} cashback hasn’t tracked`, "Your claim is already filled in."];
  if (!isOn) return ["", "Protection is off", "Nothing is saved from any store."];
  if (!visit) return ["", "Protection is on", "It starts when you open a store from Maximize."];
  if (here) return ["on", `Protecting your ${visit.store} order`, `You came from Maximize on ${visit.opened_at}.`];
  return ["", "Max isn’t running on this page", "He never runs on payment pages."];
}

async function load() {
  const overview = await ask({ type: "overview" });
  const { account } = overview;
  const isOn = account.protected.includes(BRAND);
  const saved = account.orders.filter((order) => order.brand === BRAND);
  const ready = saved.find((order) => order.status === "file_now");

  const [look, title, detail] = headline(overview, isOn, ready);
  byId("page").className = look;
  byId("page").replaceChildren(element("b", title), detail);
  byId("on").checked = isOn;
  byId("orders").hidden = saved.length === 0;
  byId("orders").replaceChildren(
    element("h2", "Saved order"),
    ...saved.flatMap((order) => [
      element("div", element("b", order.number), element("b", order.amount)),
      element("p", STATUS[order.status]?.(order) ?? ""),
    ]),
  );
  byId("claims").textContent = ready ? "Review claim" : "Open My Claims";
}

function element(tag, ...children) {
  const node = document.createElement(tag);
  node.append(...children);
  return node;
}

const start = () =>
  load().catch((error) => byId("page").replaceChildren(element("b", "Can’t reach Maximize right now"), error.message));

byId("on").addEventListener("change", (event) =>
  ask({ type: "protect", brand: BRAND, on: event.target.checked }).then(start, start),
);
void start();
