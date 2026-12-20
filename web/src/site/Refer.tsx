import { useEffect, useState } from "react";
import {
  type Account,
  type Friend,
  type ReferralCheck,
  type ReferralSignals,
  type Referrals,
  act,
  checkReferral,
  decideFriend,
  friendJoins,
  friendOrders,
  moveClock,
} from "../lib/account";
import { Icon } from "./Icon";

const LINK = "maximize.example/r/riya7";

export function Refer({ account }: { account: Account | null }) {
  if (!account) return <p className="gone">Loading your referrals…</p>;
  const { referrals } = account;
  return (
    <div className="refer">
      <h1>Invite a friend, and you both earn</h1>
      <p className="lead">
        Half of what Maximize earns on your friend’s orders goes to the two of you, in equal parts, until you’ve each
        had {referrals.each_up_to}.
      </p>
      <div className="lab">
        <Invite upTo={referrals.each_up_to} />
        <FriendSees referrals={referrals} />
      </div>

      <h2>Your friends</h2>
      <dl className="stats">
        <div className="box">
          <dt>Earned</dt>
          <dd>{referrals.earned}</dd>
        </div>
        <div className="box">
          <dt>On the way</dt>
          <dd>{referrals.on_the_way}</dd>
        </div>
        <div className="box">
          <dt>Friends joined</dt>
          <dd>{referrals.friends.length}</dd>
        </div>
      </dl>
      <ul className="box friends note" data-note="Every friend has a stage and a date">
        {referrals.friends.map((friend) => (
          <FriendRow key={friend.id} friend={friend} upTo={referrals.each_up_to} />
        ))}
      </ul>
      <p className="lead">You never see what a friend bought or where. They don’t see your orders either.</p>

      <h2 className="side">Maximize’s side</h2>
      <p className="lead">
        Your customers wouldn’t see this part. It shows how fake accounts are caught, and why a referral can’t lose
        money.
      </p>
      <Reviews referrals={referrals} />
      <Simulator />
      <Evidence />
    </div>
  );
}

const MESSAGES = {
  English: (upTo: string) =>
    `You’ll get up to ${upTo} extra on your first orders if you join Maximize with my link. I use it for cashback.\n\n${LINK}\n\n(Referral link: I get the same as you.)`,
  Hinglish: (upTo: string) =>
    `Mere link se Maximize join karoge toh pehle orders pe ${upTo} tak extra milega. Main cashback ke liye use karta hoon.\n\n${LINK}\n\n(Referral link hai: jitna aapko milega, utna mujhe bhi.)`,
};

function Invite({ upTo }: { upTo: string }) {
  const [language, setLanguage] = useState<keyof typeof MESSAGES>("English");
  const [copied, setCopied] = useState<string | null>(null);
  const message = MESSAGES[language](upTo);
  const copy = () =>
    navigator.clipboard.writeText(message).then(
      () => setCopied("Copied. The link is a sample, so it won’t open."),
      () => setCopied("Couldn’t copy. Select the message instead."),
    );
  return (
    <section className="box invite note" data-note="Leads with what the friend gets">
      <header>
        <h3>Your message</h3>
        <div className="chips" role="group" aria-label="Language">
          {(Object.keys(MESSAGES) as (keyof typeof MESSAGES)[]).map((name) => (
            <button key={name} aria-pressed={name === language} onClick={() => (setLanguage(name), setCopied(null))}>
              {name}
            </button>
          ))}
        </div>
      </header>
      <p className="bubble">{message}</p>
      <button className="btn big fill" onClick={() => void copy()}>
        Copy message
      </button>
      <small role="status">{copied ?? "It says you earn too, as Maximize’s referral terms ask."}</small>
    </section>
  );
}

function FriendSees({ referrals }: { referrals: Referrals }) {
  const joined = referrals.friends.some((f) => f.id === "aisha");
  return (
    <section className="box invite">
      <h3>What your friend sees</h3>
      <div className="welcome">
        <b className="avatar">R</b>
        <p className="big-line">Riya invited you</p>
        <p>Get up to {referrals.each_up_to} extra as you shop, on top of your normal cashback. Riya gets the same.</p>
        <button className="btn big fill" disabled={joined} onClick={() => act(friendJoins())}>
          {joined ? "Aisha has joined" : "Join as Aisha, a sample friend"}
        </button>
      </div>
      <small>
        {joined
          ? "Aisha is in your list below. Place an order for her there."
          : "Try it: Aisha then appears in your list below."}
      </small>
    </section>
  );
}

const STAGE: Record<Friend["stage"], string> = {
  joined: "Joined",
  ordered: "Waiting for the store",
  earning: "Earning",
  complete: "Complete",
  checking: "Being checked",
  refused: "No reward",
};

function FriendRow({ friend, upTo }: { friend: Friend; upTo: string }) {
  const good = friend.stage === "earning" || friend.stage === "complete";
  const quiet = friend.stage === "joined" || friend.stage === "refused";
  const canOrder = ["joined", "ordered", "earning"].includes(friend.stage);
  return (
    <li>
      <b className="avatar" aria-hidden="true">
        {friend.name[0]}
      </b>
      <div className="who">
        <p>
          <b>{friend.name}</b>{" "}
          <span className={`tag ${good ? "good" : quiet ? "quiet" : "warn"}`}>{STAGE[friend.stage]}</span>
        </p>
        <p>{friend.detail}</p>
      </div>
      <div className="bar" role="img" aria-label={`${friend.earned} of ${upTo} each`}>
        <i>
          <i style={{ width: `${friend.percent_of_limit}%` }} />
        </i>
        <small>
          {friend.earned} of {upTo}
        </small>
      </div>
      <div className="try">
        {canOrder && (
          <button className="btn ghost" onClick={() => act(friendOrders(friend.id))}>
            Add a ₹4,000 order
          </button>
        )}
        {friend.can_jump && friend.stage !== "checking" && (
          <button className="btn ghost" onClick={() => act(moveClock(friend.next_on))}>
            Jump to {friend.next_day}
          </button>
        )}
      </div>
    </li>
  );
}

function Reviews({ referrals }: { referrals: Referrals }) {
  return (
    <section className="box reviews note" data-note="One odd sign gets a person, not a ban">
      <h3>Needs a person to look</h3>
      {referrals.to_review.length === 0 && <p>Nobody is waiting for an answer.</p>}
      {referrals.to_review.map((review) => (
        <div key={review.id} className="review">
          <p>
            <b>{review.name}</b>, answer by {review.answer_by}
            {review.reasons.map((reason) => (
              <span key={reason}>{reason}</span>
            ))}
          </p>
          <button className="btn ghost" onClick={() => act(decideFriend(review.id, false))}>
            Not a new person
          </button>
          <button className="btn fill" onClick={() => act(decideFriend(review.id, true))}>
            Real friend
          </button>
        </div>
      ))}
      <small>{referrals.answer_promise} The friend and the inviter only see “being checked” and the date.</small>
    </section>
  );
}

const CLEAN: ReferralSignals = {
  same_network: false,
  same_device: false,
  same_payment: false,
  had_account: false,
  accounts_on_device: 1,
  returned: false,
  kept_percent: 3,
};
const SWITCHES = [
  ["same_network", "Same Wi-Fi as the inviter"],
  ["same_device", "Same phone as the inviter"],
  ["same_payment", "Same UPI ID or card as the inviter"],
  ["had_account", "Already had an account"],
  ["returned", "Returned the order"],
] as const;
const VERDICT: Record<ReferralCheck["verdict"], string> = {
  pay: "Pay it",
  review: "Ask a person",
  refuse: "No reward",
};

function Simulator() {
  const [signals, setSignals] = useState(CLEAN);
  const [result, setResult] = useState<ReferralCheck | null>(null);
  const [problem, setProblem] = useState(false);
  useEffect(() => {
    let wanted = true;
    checkReferral(signals).then(
      (next) => wanted && (setResult(next), setProblem(false)),
      () => wanted && setProblem(true),
    );
    return () => void (wanted = false);
  }, [signals]);
  const change = (next: Partial<ReferralSignals>) => setSignals({ ...signals, ...next });
  return (
    <section className="box lab note" data-note="Try to cheat it">
      <div className="controls">
        <h3>Try to cheat it</h3>
        <p>A new friend places a ₹4,000 order. What else is true?</p>
        <div className="switches">
          {SWITCHES.map(([key, label]) => (
            <label key={key} className="switch">
              <input type="checkbox" checked={signals[key]} onChange={(e) => change({ [key]: e.target.checked })} />
              <b>{label}</b>
            </label>
          ))}
        </div>
        <label className="slider">
          <b>
            {signals.accounts_on_device} {signals.accounts_on_device === 1 ? "account" : "accounts"} opened on this
            phone
          </b>
          <input
            type="range"
            min={1}
            max={12}
            value={signals.accounts_on_device}
            onChange={(e) => change({ accounts_on_device: Number(e.target.value) })}
          />
        </label>
        <label className="slider">
          <b>Maximize keeps {signals.kept_percent}% of the order</b>
          <input
            type="range"
            min={1}
            max={6}
            value={signals.kept_percent}
            onChange={(e) => change({ kept_percent: Number(e.target.value) })}
          />
        </label>
      </div>
      {result && (
        <div className="advice" aria-live="polite">
          <p className={`pick ${result.verdict}`}>{VERDICT[result.verdict]}</p>
          <ul className="reasons">
            {result.reasons.map((reason) => (
              <li key={reason.text}>
                {reason.text} <small>{reason.basis}</small>
              </li>
            ))}
          </ul>
          <div className="money">
            <h4>{result.verdict === "review" ? "If the answer is yes" : "Where the money goes"}</h4>
            <div className="share-bar" aria-hidden="true">
              <i style={{ width: `${result.each_percent_of_kept}%` }} />
              <i style={{ width: `${result.each_percent_of_kept}%` }} />
            </div>
            <dl>
              <dt>Maximize earned</dt>
              <dd>{result.kept}</dd>
              <dt>Friend gets</dt>
              <dd>{result.each}</dd>
              <dt>Inviter gets</dt>
              <dd>{result.each}</dd>
              <dt>Maximize keeps</dt>
              <dd>{result.left}</dd>
            </dl>
          </div>
          {problem && <p role="alert">Couldn’t update. This is the last answer.</p>}
          <small>We don’t know Maximize’s real margin. 3% is a guess, so move the slider.</small>
        </div>
      )}
    </section>
  );
}

const EVIDENCE = [
  {
    text: "Splitting the reward equally, or giving it to the friend, beat paying only the inviter in randomised field experiments.",
    label: "Jung and others, 2021",
    url: "https://www.researchgate.net/publication/350600381_Impact_of_Incentive_Mechanism_in_Online_Referral_Programs_Evidence_from_Randomized_Field_Experiments",
  },
  {
    text: "People who joined through a friend made 31–57% more referrals. Reminding them of it raised their chance of referring by 21%. So a friend gets their own link with their first reward.",
    label: "Journal of Marketing Research",
    url: "https://www.linkedin.com/posts/journal-of-marketing-research_referralprograms-marketing-marketingresearch-activity-7434309353857376256-M9Bd",
  },
  {
    text: "Maximize’s terms pay a referral only when the store confirms and pays commission, and can take rewards back later. Here nothing is paid before that point, so nothing has to be taken back.",
    label: "Maximize’s Refer & Earn terms",
    url: "https://www.maximize.money/terms-and-conditions",
  },
];

function Evidence() {
  return (
    <section className="box evidence">
      <h3>Why it works this way</h3>
      <ul>
        {EVIDENCE.map((item) => (
          <li key={item.url}>
            <Icon name="tick" size={20} />
            <p>
              {item.text}{" "}
              <a href={item.url} target="_blank" rel="noreferrer">
                {item.label}
              </a>
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
