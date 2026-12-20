// Walks the whole story in a real browser with the extension installed. Needs the backend, the site and the
// mock store running. Costs nothing: no step here asks Claude.
import assert from "node:assert/strict";
import { SITE, STORE, api, open } from "./browser.mjs";

const shots = process.env.SHOTS; // a folder for screenshots, if wanted
const { context, page } = await open();
const problems = [];
page.on("pageerror", (e) => problems.push(e.message));
const shot = async (name) => shots && (await page.screenshot({ path: `${shots}/${name}.png` }));
const has = (selector) =>
  page
    .locator(selector)
    .count()
    .then((n) => n > 0);
const CARD = "max-order-protection";
const step = async (name, run) => {
  await run();
  console.log("ok  ", name);
};
const flipkart = async () => (await api("")).orders.filter((o) => o.brand === "flipkart");

try {
  await api("/reset", "POST");

  await step("without permission nothing is shown or saved", async () => {
    await page.goto(`${SITE}/earn-max/brands/flipkart`);
    await page.getByText("Best first").waitFor();
    await shot("1-brand");
    await page.getByRole("button", { name: "Take me to Flipkart" }).click();
    await page.getByRole("dialog").waitFor();
    await shot("2-consent");
    await page.getByRole("button", { name: "Not now" }).click();
    await page.getByRole("button", { name: "Buy now" }).click();
    await page.getByRole("button", { name: "Place order" }).click();
    await page.getByText("Order confirmed", { exact: true }).last().waitFor();
    await page.waitForTimeout(800);
    assert.equal(await has(CARD), false);
    assert.equal((await flipkart()).length, 0);
  });

  await step("a shop visit that didn't start from Maximize saves nothing", async () => {
    await api("/protection/flipkart", "PUT", { on: true });
    const other = await context.newPage();
    await other.goto(`${STORE}/order-confirmed.html`);
    await other.waitForTimeout(800);
    assert.equal(await other.locator(CARD).count(), 0);
    await other.goto(`${STORE}/?mx=made-up`);
    await other.goto(`${STORE}/order-confirmed.html`);
    await other.waitForTimeout(800);
    assert.equal(await other.locator(CARD).count(), 0);
    await other.close();
    assert.equal((await flipkart()).length, 0);
    await api("/reset", "POST");
  });

  await step("with permission the order is saved, and never read on the payment page", async () => {
    await page.goto(`${SITE}/earn-max/brands/flipkart`);
    await page.getByRole("button", { name: "Take me to Flipkart" }).click();
    await page.getByRole("button", { name: "Turn on and continue" }).click();
    await page.locator(CARD).waitFor({ state: "attached" });
    await page.waitForTimeout(500);
    await shot("3-store");
    await page.getByRole("button", { name: "Buy now" }).click();
    await page.getByRole("button", { name: "Place order" }).waitFor();
    await page.waitForTimeout(800);
    assert.equal(await has(CARD), false);
    await shot("4-payment");
    await page.getByRole("button", { name: "Place order" }).click();
    await page.locator(CARD).waitFor({ state: "attached" });
    await page.waitForTimeout(600);
    await shot("5-proof");
    const [order] = await flipkart();
    assert.equal(order.number, await page.locator("#number").textContent());
    assert.deepEqual([order.amount, order.cashback, order.status], ["₹3,998", "₹267", "waiting"]);
    await page.reload();
    await page.waitForTimeout(800);
    assert.equal((await flipkart()).length, 1);
  });

  await step("later, Max notices first and the claim is ready", async () => {
    await page.goto(`${SITE}/claims`);
    await page.getByText("Waiting for it to track").waitFor();
    await shot("6-waiting");
    await page.getByRole("button", { name: /^Jump to/ }).click();
    await page.getByText("your claim is ready").waitFor();
    await page.getByRole("link", { name: "Cashback" }).click();
    await page.getByText("cashback hasn’t tracked").waitFor();
    await page.waitForTimeout(500);
    await shot("7-nudge");
    await page.getByRole("button", { name: "Review claim" }).click();
    await shot("8-claim");
    await page.getByRole("link", { name: "Phone" }).click();
    await shot("9-phone");
    await page.getByRole("link", { name: /My Claims/ }).click();
    await page.getByRole("button", { name: "Submit claim" }).click();
    await page.getByText("Max will tell you").waitFor();
    await shot("10-sent");
    assert.equal((await flipkart())[0].status, "claimed");
  });

  await step("the card advice flips by itself", async () => {
    await page.getByRole("link", { name: "Rules" }).click();
    await page.getByText("Pay with Card A").waitFor();
    await shot("11-rules");
    await page.getByRole("checkbox", { name: /gift shop/ }).check();
    await page.getByText("Try ₹100 first").waitFor();
    await page.getByRole("slider").fill("5");
    await page.getByText("Pay with Card B").waitFor();
    await page.waitForTimeout(400);
    await shot("12-flipped");
  });

  await step("Maximize today hides everything new", async () => {
    await page.getByRole("button", { name: "Maximize today" }).click();
    await page.getByRole("link", { name: "Cashback" }).click();
    await page.waitForTimeout(300);
    await shot("13-today");
    for (const text of ["Ask Max", "Protect your order", "Cashback or gift card?", "My Claims"])
      assert.equal(await page.getByText(text).count(), 0, text);
  });

  await step("turning protection off deletes proof", async () => {
    await api("/reset", "POST");
    await api("/protection/flipkart", "PUT", { on: true });
    const visit = await api("/visits", "POST", { brand: "flipkart" });
    await page.goto(`${STORE}/?mx=${visit.id}`);
    await page.goto(`${STORE}/order-confirmed.html`);
    await page.locator(CARD).waitFor({ state: "attached" });
    assert.equal((await flipkart()).length, 1);
    await api("/protection/flipkart", "PUT", { on: false });
    assert.equal((await flipkart()).length, 0);
  });

  await step("deleted proof stays deleted, even when the page is loaded again", async () => {
    await api("/reset", "POST");
    await api("/protection/flipkart", "PUT", { on: true });
    const visit = await api("/visits", "POST", { brand: "flipkart" });
    await page.goto(`${STORE}/?mx=${visit.id}`);
    await page.goto(`${STORE}/order-confirmed.html`);
    await page.locator(CARD).waitFor({ state: "attached" });
    const [order] = await flipkart();
    await api(`/orders/${order.id}`, "DELETE");
    await page.reload();
    await page.waitForTimeout(800);
    assert.equal((await flipkart()).length, 0);
    assert.equal(await has(CARD), false);
  });

  await step("protection turned on after arriving still saves the order, dated on the demo day", async () => {
    await api("/reset", "POST");
    const to = new Date(Date.now() + 20 * 86_400_000).toISOString().slice(0, 10);
    const { today } = await api("/clock", "PUT", { to });
    const visit = await api("/visits", "POST", { brand: "flipkart" });
    await page.goto(`${STORE}/?mx=${visit.id}`);
    await page.waitForTimeout(500);
    await api("/protection/flipkart", "PUT", { on: true });
    await page.goto(`${STORE}/order-confirmed.html`);
    await page.locator(CARD).waitFor({ state: "attached" });
    const [order] = await flipkart();
    assert.deepEqual([order.ordered_on, order.status], [today, "waiting"]);
  });

  await step("Start over puts the card advice back", async () => {
    await api("/reset", "POST");
    await page.goto(`${SITE}/rules`);
    await page.getByRole("checkbox", { name: /gift shop/ }).check();
    await page.getByText("Try ₹100 first").waitFor();
    await page.getByRole("slider").fill("5");
    await page.getByText("Pay with Card B").waitFor();
    await page.getByRole("button", { name: "Start over" }).click();
    await page.getByText("Pay with Card A").waitFor({ timeout: 4000 });
  });

  await step("closing Max keeps the chat, and Start over clears it", async () => {
    const reply = { type: "reply", conversation_id: "x", reply: "A made-up answer for this check.", cards: [] };
    await page.route("**/api/chat/stream", (route) => route.fulfill({ body: `${JSON.stringify(reply)}\n` }));
    await page.getByRole("button", { name: "Ask Max" }).click();
    await page.getByLabel("Message Max").fill("hi");
    await page.keyboard.press("Enter");
    await page.getByText(reply.reply).waitFor();
    await page.getByRole("button", { name: "Close Max" }).click();
    await page.getByText(reply.reply).waitFor({ state: "hidden" });
    await page.getByRole("link", { name: "Phone" }).click();
    await page.getByRole("link", { name: "Cashback" }).click();
    await page.getByRole("button", { name: "Ask Max" }).click();
    await page.getByText(reply.reply).waitFor();
    await page.getByRole("button", { name: "Start over" }).click();
    await page.getByText(reply.reply).waitFor({ state: "detached" });
    await page.unroute("**/api/chat/stream");
  });

  await step("a picked language is sent with the first message, and a claim Max filed shows as filed", async () => {
    await api("/reset", "POST");
    await api("/sample-order", "POST");
    await api("/clock", "PUT", { to: (await api("")).jump_to });
    await page.reload();
    const order = (await flipkart())[0];
    const facts = {
      store: "Flipkart",
      status: "file_now",
      today: "2 Jan",
      ordered_on: "20 Dec",
      last_day_to_claim: "9 Jan",
      order: { id: order.id, number: order.number, amount: order.amount },
      rules: [],
      why: [],
    };
    const sent = [];
    await page.route("**/api/chat/stream", async (route) => {
      sent.push(route.request().postDataJSON().language);
      const reply = {
        type: "reply",
        conversation_id: "x",
        reply: "A made-up answer for this check.",
        cards: [{ tool: "file_claim", facts }],
      };
      await route.fulfill({ body: `${JSON.stringify(reply)}\n` });
    });
    await page.getByRole("button", { name: "Ask Max" }).click();
    await page.getByRole("button", { name: "मराठी" }).click();
    await page.locator(".start li button").first().click();
    await page.getByRole("button", { name: "Submit claim" }).waitFor();
    await api(`/orders/${order.id}/claim`, "POST");
    await page.getByLabel("Message Max").fill("हो");
    await page.keyboard.press("Enter");
    await page.getByText("Claim submitted.").first().waitFor();
    assert.deepEqual(sent, ["mr", null]);
    assert.equal(await page.getByRole("button", { name: "Submit claim" }).count(), 0);
    await page.unrouteAll();
    await page.getByRole("button", { name: "Close Max" }).click();
  });

  await step("a draft the terms don’t back can’t be approved, and approving adds to the rulebook", async () => {
    const draft = (id, problem, state = "waiting") => ({
      id,
      kind: "note",
      statement: `Rule ${id}`,
      quote: "Gift cards, gold coins",
      problem,
      state,
    });
    const desk = (state) => ({
      store: "Test Shop",
      text: "Gift cards, gold coins do not earn.",
      sample_store: "Test Shop",
      sample_terms: "x".repeat(50),
      drafts: [draft("good", null, state), draft("bad", "These words aren't in the text.")],
    });
    await page.route("**/api/team/terms", (route) =>
      route.fulfill({ json: route.request().method() === "GET" ? { ...desk(), store: null, drafts: [] } : desk() }),
    );
    await page.route("**/api/team/terms/good", (route) => route.fulfill({ json: desk("approved") }));
    await page.goto(`${SITE}/rules`);
    await page.getByText(/^\d+ of \d+ caught$/).waitFor();
    await page.getByRole("button", { name: "Draft the rules" }).click();
    await page.getByText("Can’t be used.").waitFor();
    assert.equal(await page.getByRole("button", { name: "Approve", exact: true }).count(), 1);
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await page.getByText("Max can now answer about Test Shop").waitFor();
    await page.unrouteAll();
  });

  await step("a call ended while it is connecting never starts", async () => {
    let passes = 0;
    await page.route(/livekit/, async (route) => {
      await new Promise((done) => setTimeout(done, 1200));
      await route.continue();
    });
    await page.route("**/api/voice/token", (route) => (passes++, route.abort()));
    await page.getByRole("button", { name: "Ask Max" }).click();
    await page.getByLabel("Talk to Max").click();
    await page.getByText("Calling Max…").waitFor();
    await page.getByRole("button", { name: "Close Max" }).click();
    await page.waitForTimeout(2500);
    assert.equal(passes, 0);
    await page.unrouteAll();
  });

  await step("a press that fails says so", async () => {
    await page.route("**/api/account/reset", (route) => route.abort());
    await page.getByRole("button", { name: "Start over" }).click();
    await page.getByRole("alert").getByText("Nothing was changed").waitFor();
    await page.unrouteAll();
  });

  await step("a friend joins, orders, and both are paid only when the store confirms", async () => {
    await api("/reset", "POST");
    await page.goto(`${SITE}/earn-max/brands/flipkart`);
    await page.getByRole("button", { name: "Refer & Earn" }).click();
    await page.getByRole("heading", { name: "Your friends" }).waitFor();
    await shot("15-refer");
    await page.getByRole("button", { name: /Join as Aisha/ }).click();
    const aisha = page.locator(".friends li", { hasText: "Aisha" });
    await aisha.getByRole("button", { name: /Add a/ }).click();
    await aisha.getByText("Waiting for the store").waitFor();
    assert.equal((await api("")).referrals.earned, "₹145");
    await aisha.getByRole("button", { name: /Jump to/ }).click();
    await aisha.getByText("₹30 each so far").waitFor();
    assert.equal((await api("")).referrals.earned, "₹205");
  });

  await step("cheating a referral gets nothing, and an odd sign gets a person", async () => {
    await api("/reset", "POST");
    await page.goto(`${SITE}/refer`);
    await page.getByText("Pay it").waitFor();
    await page.getByRole("checkbox", { name: /Same Wi-Fi/ }).check();
    await page.getByText("Same Wi-Fi only").waitFor();
    await page.getByRole("checkbox", { name: /Same phone/ }).check();
    await page.getByText("Ask a person").waitFor();
    await page.getByRole("checkbox", { name: /Same UPI/ }).check();
    await page.getByText("one person, two accounts").waitFor();
    if (shots) await page.screenshot({ path: `${shots}/16-refer-full.png`, fullPage: true });
    await page.getByRole("button", { name: "Real friend" }).click();
    await page.getByText("Nobody is waiting").waitFor();
  });

  await step("the recording link opens Max with the order story ready, every time", async () => {
    for (let take = 1; take <= 2; take++) {
      await page.goto(`${SITE}/talk`);
      await page.getByLabel("Talk to Max").waitFor();
      const orders = await flipkart();
      assert.deepEqual(
        orders.map((o) => o.status),
        ["file_now"],
      );
      await shot("18-talk");
      await api(`/orders/${orders[0].id}/claim`, "POST"); // the next take must not start from a filed claim
    }
  });

  await step("on a phone the new pages are in sight", async () => {
    await page.setViewportSize({ width: 375, height: 760 });
    await page.goto(SITE);
    await page.getByText("Best first").waitFor();
    await shot("14-narrow");
    for (const name of ["My Claims", "Rules", "Phone", "Refer"]) {
      const box = await page.getByRole("link", { name }).boundingBox();
      assert.ok(box.x >= 0 && box.x + box.width <= 375, name);
    }
    await page.goto(`${SITE}/refer`);
    await page.getByRole("heading", { name: "Your friends" }).waitFor();
    assert.ok((await page.evaluate(() => document.documentElement.scrollWidth)) <= 375);
    assert.ok(await page.locator(".links").evaluate((menu) => menu.scrollWidth <= menu.clientWidth), "menu is cut off");
    if (shots) await page.screenshot({ path: `${shots}/17-refer-narrow.png`, fullPage: true });
  });
  assert.deepEqual(problems, []);
} catch (error) {
  await shot("failed");
  throw error;
} finally {
  await api("/reset", "POST");
  await context.close();
}
