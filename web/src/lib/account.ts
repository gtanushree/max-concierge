/** The sample user's account: orders, claims and permissions. One copy, shared by the site, Max and the phone. */
import { useSyncExternalStore } from "react";
import type { CardFacts, PayFacts, RulesRow } from "./api";

export type Order = {
  id: string;
  brand: string;
  store: string;
  number: string;
  amount: string;
  cashback: string | null;
  ordered_on: string;
  opened_at: string | null;
  proof: string;
  status: "waiting" | "file_now" | "too_late" | "no_claims" | "tracked" | "claimed";
  tracking_until: string;
  file_from: string | null;
  last_day: string | null;
  claimed_on: string | null;
  deadline_before_tracking_ends: boolean;
  rule_ids: string[];
  message: string | null;
};
export type Visit = { id: string; brand: string; store: string; opened_at: string };
/** One referral. Amounts are per person: the friend and the inviter get the same. */
export type Friend = {
  id: string;
  name: string;
  stage: "joined" | "ordered" | "earning" | "complete" | "checking" | "refused";
  detail: string;
  earned: string;
  percent_of_limit: number;
  next_on: string | null;
  next_day: string | null;
  can_jump: boolean;
};
export type Referrals = {
  earned: string;
  on_the_way: string;
  each_up_to: string;
  friends: Friend[];
  to_review: { id: string; name: string; answer_by: string; reasons: string[] }[];
  answer_promise: string;
};
export type ReferralSignals = {
  same_network: boolean;
  same_device: boolean;
  same_payment: boolean;
  had_account: boolean;
  accounts_on_device: number;
  returned: boolean;
  kept_percent: number;
};
export type ReferralCheck = {
  verdict: "pay" | "review" | "refuse";
  reasons: { text: string; basis: string }[];
  kept: string;
  each: string;
  left: string;
  each_percent_of_kept: number;
};
export type Account = {
  today: string;
  ahead: boolean;
  jump_to: string | null;
  jump_to_label: string | null;
  protected: string[];
  orders: Order[];
  visits_without_order: { id: string; brand: string; store: string; opened_on: string }[];
  waiting_to_confirm: string;
  category_changed: boolean;
  failed_today: number;
  referrals: Referrals;
};
/** What a screenshot says. Anything unreadable is null, for the user to fill in. */
export type ReadOrder = {
  brand: string | null;
  number: string | null;
  amount_paise: number | null;
  ordered_on: string | null;
  item: string | null;
};

class AccountError extends Error {}

async function call<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const picture = body instanceof Blob;
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? {} : { "Content-Type": picture ? body.type : "application/json" },
    body: body === undefined ? undefined : picture ? body : JSON.stringify(body),
  }).catch(() => null);
  if (!response) throw new AccountError("Can’t reach the server.");
  if (response.ok) return (await response.json()) as T;
  if (response.status === 401) location.assign("/login"); // only a shared link asks for this
  const detail = ((await response.json().catch(() => null)) as { detail?: unknown } | null)?.detail;
  throw new AccountError(typeof detail === "string" ? detail : "That didn’t work. Try again.");
}

let current: Account | null = null;
let pending: number | undefined; // a change to the simulation not yet sent
const listeners = new Set<() => void>();
const set = (next: Account) => {
  current = next;
  listeners.forEach((listener) => listener());
};
const update = async (path: string, method?: string, body?: unknown) => set(await call<Account>(path, method, body));

let problem: string | null = null;
const listenForProblem = (listener: () => void) => {
  listeners.add(listener);
  return () => void listeners.delete(listener);
};
const setProblem = (next: string | null) => {
  problem = next;
  listeners.forEach((listener) => listener());
};
/** Why the last button press didn't work, for the site to show. */
export const useProblem = () => useSyncExternalStore(listenForProblem, () => problem);
export const clearProblem = () => setProblem(null);
/** For buttons with no place of their own for an error: a failed press must never look like it worked. */
export const act = (action: Promise<unknown>) =>
  void action.then(clearProblem, (error: Error) =>
    setProblem(`${error.message.replace(/\.$/, "")}. Nothing was changed.`),
  );

export const refresh = () => update("/account").catch(() => undefined);

// The extension and the Android app change the account from outside this page.
if (typeof document !== "undefined") {
  window.setInterval(() => document.visibilityState === "visible" && !pending && void refresh(), 3000);
  void refresh();
}

export function useAccount(): Account | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current,
  );
}

export const protect = (brand: string, on: boolean) => update(`/account/protection/${brand}`, "PUT", { on });
export const submitClaim = (id: string) => update(`/account/orders/${id}/claim`, "POST");
export const deleteOrder = (id: string) => update(`/account/orders/${id}`, "DELETE");
export const noOrder = (visitId: string) => update(`/account/visits/${visitId}/no-order`, "POST");
export const moveClock = (to: string | null) => update("/account/clock", "PUT", { to });
export const addSampleOrder = () => update("/account/sample-order", "POST");
export const friendJoins = () => update("/account/referrals/friends", "POST");
export const friendOrders = (id: string) => update(`/account/referrals/friends/${id}/order`, "POST");
export const decideFriend = (id: string, real: boolean) =>
  update(`/account/referrals/friends/${id}/review`, "POST", { real });
export const checkReferral = (signals: ReferralSignals) =>
  call<ReferralCheck>("/account/referrals/check", "POST", signals);
export const resetDemo = () => update("/account/reset", "POST");
/** The order story, up to the day its claim can go in: for opening Max with nothing to set up first. */
export const setUpStory = async () => {
  await resetDemo();
  await addSampleOrder();
  await moveClock(current?.jump_to ?? null);
};
/** Moves the controls at once, and tells the server when the user pauses, so a quick drag can't end on an old answer. */
export const setSignals = (category_changed: boolean, failed_today: number, then: () => void) => {
  if (current) set({ ...current, category_changed, failed_today });
  window.clearTimeout(pending);
  pending = window.setTimeout(() => {
    pending = undefined;
    void update("/account/signals", "PUT", { category_changed, failed_today }).then(then, refresh);
  }, 90);
};
export const openStore = (brand: string) => call<Visit>("/account/visits", "POST", { brand });
export const readScreenshot = (picture: Blob) => call<ReadOrder>("/account/screenshot", "POST", picture);
export const saveOrder = async (order: ReadOrder, visitId?: string) => {
  await call("/account/orders", "POST", { ...order, source: "screenshot", visit_id: visitId });
  await refresh();
};

const query = (params: Record<string, string>) => new URLSearchParams(params).toString();
export const getPay = (brand: string, amount: string, item: string) =>
  call<PayFacts>(`/account/pay?${query({ brand, amount, item })}`);
export const getCards = (brand: string, amount: string) =>
  call<CardFacts>(`/account/cards?${query({ brand, amount })}`);
export const getRules = () => call<RulesRow[]>("/rules");

/** What Claude drafted from a store's terms, for Maximize's team to approve or reject. */
export type Draft = {
  id: string;
  kind: string;
  statement: string;
  quote: string;
  problem: string | null;
  state: "waiting" | "approved" | "rejected";
};
export type Desk = { store: string | null; text: string; drafts: Draft[]; sample_store: string; sample_terms: string };
export const getDesk = () => call<Desk>("/team/terms");
export const readTerms = (store: string, text: string) => call<Desk>("/team/terms", "POST", { store, text });
export const decideDraft = (id: string, approve: boolean) => call<Desk>(`/team/terms/${id}`, "POST", { approve });

/** The last saved run of the question set. */
export type Scorecard = {
  run_on: string;
  asked: number;
  right: number;
  first_right: number;
  languages: { name: string; asked: number; right: number }[];
  planted: number;
  caught: number;
  answers: { language: string; topic: string; question: string; reply: string; right: boolean }[];
};
export const getScorecard = () => call<Scorecard>("/scorecard");
