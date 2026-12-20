// The only part that talks to Maximize's side. Pages never see the visit or the account.
const API = "http://localhost:8000/account";

async function call(path, method = "GET", body) {
  const response = await fetch(API + path, {
    method,
    credentials: "include", // on a shared link, the visitor's sign-in
    headers: body ? { "Content-Type": "application/json" } : {},
    body: body && JSON.stringify(body),
  }).catch(() => {
    throw new Error("Please try again.");
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong");
  return data;
}

const visitKey = (tabId) => `visit:${tabId}`;

async function visitIn(tabId) {
  const key = visitKey(tabId);
  return (await chrome.storage.session.get(key))[key] ?? null;
}

const badge = (tabId, text) =>
  Promise.all([
    chrome.action.setBadgeText({ tabId, text }),
    chrome.action.setBadgeBackgroundColor({ tabId, color: "#1F8E5A" }),
  ]);

/** A red count on the icon when an order hasn't tracked and its claim is ready to send. */
async function checkClaims() {
  const { orders } = await call("");
  const ready = orders.filter((order) => order.status === "file_now").length;
  await chrome.action.setBadgeBackgroundColor({ color: "#C2361F" });
  await chrome.action.setBadgeTextColor({ color: "#FFFFFF" });
  await chrome.action.setBadgeText({ text: ready ? String(ready) : "" });
}

const quietCheck = () => checkClaims().catch((error) => console.info("Max:", error.message));
chrome.alarms.create("claims", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(quietCheck);
quietCheck();

const HANDLERS = {
  /** The store was opened from Maximize. The server must know the visit; a made-up id is refused. */
  async arrived({ id }, tabId) {
    const visit = await call(`/visits/${encodeURIComponent(id)}`);
    await chrome.storage.session.set({ [visitKey(tabId)]: visit });
    if (visit.protected) await badge(tabId, "ON");
    return visit;
  },
  async visit(_, tabId) {
    const known = await visitIn(tabId);
    if (!known) return null;
    // Asked again each time: protection can be turned on or off after arriving.
    const visit = await call(`/visits/${encodeURIComponent(known.id)}`);
    await chrome.storage.session.set({ [visitKey(tabId)]: visit });
    await badge(tabId, visit.protected ? "ON" : "");
    return visit;
  },
  async confirmed({ order }, tabId) {
    const visit = await visitIn(tabId);
    if (!visit?.protected) return null; // not from Maximize, or the user hasn't turned it on
    const saved = await call("/orders", "POST", {
      ...order,
      brand: visit.brand,
      visit_id: visit.id,
      source: "extension",
    });
    await badge(tabId, "✓");
    return saved;
  },
  async remove({ id }, tabId) {
    await call(`/orders/${id}`, "DELETE");
    await chrome.storage.session.remove(visitKey(tabId));
    await badge(tabId, "");
  },
  account: () => call(""),
  /** For the popup: the account, and whether Max is running on the page the user is looking at. */
  async overview() {
    const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
    const here = await chrome.tabs.sendMessage(tab.id, { type: "are-you-here" }).catch(() => false);
    return { account: await call(""), visit: await visitIn(tab.id), here };
  },
  protect: ({ brand, on }) => call(`/protection/${encodeURIComponent(brand)}`, "PUT", { on }),
};

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  const handler = HANDLERS[message.type];
  if (!handler) return false;
  handler(message, sender.tab?.id).then(
    (data) => reply({ data }),
    (error) => reply({ error: error.message }),
  );
  return true; // the reply comes later
});

chrome.tabs.onRemoved.addListener((tabId) => void chrome.storage.session.remove(visitKey(tabId)));
