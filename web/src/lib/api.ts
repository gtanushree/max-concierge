/** The backend's answers, as the page uses them. Figures on cards come from `facts`, never from the reply text. */

export type Rule = { id: string; statement: string; source: string; url: string; checked_on: string };

/** One step of how the engine got its answer, and the rule behind it if there is one. */
export type Reason = { text: string; rule: string | null };
export type ClaimKitFacts = { send_to: string; ordered_on: string; one_claim_only: boolean };

export type ClaimFacts = {
  store: string;
  status: "tracked" | "waiting" | "file_now" | "too_late" | "no_claims" | "claimed";
  today: string;
  ordered_on: string;
  last_day_to_claim?: string; // not given once it's tracked: there is nothing to claim
  if_still_not_tracked_file_from?: string;
  tracking_can_take_until?: string;
  tracking_over?: boolean;
  assumption?: string;
  claim_kit?: ClaimKitFacts; // only while a claim is still possible
  order?: { id: string; number: string; amount: string }; // the saved order this is about
  claimed_on?: string;
  rules: Rule[];
  why: Reason[];
};

export type PayOption = {
  label: string;
  expected_saving: string;
  certain_saving: string;
  saving_that_may_not_arrive: string;
  chance_it_arrives_percent: number | null;
  suggest_small_test_first: boolean;
  rules: Rule[];
};

/** Which of the user's cards to buy a gift card with. */
export type CardFacts = { store: string; gift_card_value: string; best_first: PayOption[]; why: Reason[] };
/** One row of the rules registry. */
export type RulesRow = {
  id: string;
  brand: string;
  statement: string;
  source: { label: string; url: string };
  verified_on: string;
  quote: string | null; // the line it came from, for a rule approved from pasted terms
};
export type PayFacts = { store: string; order_amount: string; best_first: PayOption[]; why: Reason[] };
type RulesFacts = { store: string; rules: Rule[] };

export type ReferralFacts = {
  earned: string;
  on_the_way: string;
  how_it_works: string;
  asked_about: string | null;
  friends: { id: string; name: string; detail: string }[];
};

export type Card =
  | { tool: "check_missing_cashback" | "file_claim"; facts: ClaimFacts }
  | { tool: "compare_payment_options"; facts: PayFacts }
  | { tool: "choose_card"; facts: CardFacts }
  | { tool: "get_store_rules"; facts: RulesFacts }
  | { tool: "check_referrals"; facts: ReferralFacts };

type ReplyEvent = { type: "reply"; reply: string; verified: boolean; cards: Card[]; conversation_id?: string };
export type TurnEvent =
  | { type: "heard"; text: string }
  | { type: "thinking"; text?: string }
  | ReplyEvent
  | { type: "error"; detail: string };

/** The language picked on the page. What the user writes still comes first. */
export type Language = "hinglish" | "ta" | "te" | "bn" | "mr";

/** Sends one message and passes on each event as it arrives. Throws if the backend can't be reached. */
export async function ask(
  message: string,
  conversationId: string | null,
  language: Language | null,
  onEvent: (event: TurnEvent) => void,
) {
  const response = await fetch("/api/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId, language }),
  });
  if (!response.ok || !response.body) throw await failure(response);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return;
    const lines = (pending + value).split("\n");
    pending = lines.pop() ?? "";
    for (const line of lines) if (line.trim()) onEvent(JSON.parse(line) as TurnEvent);
  }
}

export type CallPass = { conversation_id: string; server_url: string; token: string };

export async function startCall(conversationId: string | null, language: Language | null): Promise<CallPass> {
  const response = await fetch("/api/voice/token", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ conversation_id: conversationId, language }),
  });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as CallPass;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly detail: string | null, // what the user can be told
  ) {
    super(`The backend answered ${status}`);
  }
}

async function failure(response: Response): Promise<ApiError> {
  const detail = ((await response.json().catch(() => null)) as { detail?: unknown } | null)?.detail;
  return new ApiError(
    response.status,
    [429, 503].includes(response.status) && typeof detail === "string" ? `${detail}.` : null,
  );
}
