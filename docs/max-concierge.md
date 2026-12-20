# Max Concierge

A working demo of a cashback assistant for Maximize.

**Live demo:** https://maxconcierge.tanushree.me (the password is shared separately)

This is a concept, not a Maximize product. The orders, cards and people in it are sample data.

## The problem

When cashback goes missing, the customer has to do all the work. They have to notice it, find the order ID, know the last date to claim, and write to support. Many people would miss the date or give up, and then they blame the app.

We wanted Maximize to notice first, and have the claim ready before the customer even asks.

## What Max does

![Max telling a customer that their Flipkart cashback hasn't tracked, with the dates and the claim ready](images/max.png)

1. **Saves proof of the order.** With the customer's permission, a browser extension or Android app saves the order ID, amount and date from the confirmation page. On iPhone, they can share a screenshot. The payment page is never read.
2. **Watches the dates.** Every store has its own rules. Max knows when the cashback should show up and the last day to claim.
3. **Speaks up first.** If the cashback hasn't tracked, Max says so, with the claim already filled in.
4. **Files the claim after a yes.** Max reads the order back and files only when the customer agrees.
5. **Answers questions.** Customers can type or talk, in Hindi, English, Hinglish, Tamil, Telugu, Bengali or Marathi. Max can also say whether a gift card or the cashback link saves more, and which card to use.

**For the Maximize team:** paste a new store's terms, and Claude drafts the rules. Each rule shows the exact line it came from, and a person approves it before Max uses it.

## Refer and earn

Half of what Maximize earns on a friend's orders goes to the two friends, in equal parts, up to ₹100 each.

For example, say Maximize keeps 3% of a ₹4,000 order, which is ₹120. Half of that is ₹60, so each friend gets ₹30 and Maximize keeps ₹60. The 3% is our guess, and the demo has a slider to change it.

- **It can't lose money.** Rewards are paid only after the store confirms the order, out of money already earned. A returned order pays nothing.
- **Both can see where it stands.** Each friend has a stage and a date, and Max can answer "mera referral reward kab aayega?"
- **Fake accounts are caught.** Someone who already had an account gets nothing. Nor does a second account with the same phone and the same payment details.
- **Families aren't punished.** One odd sign, like a shared phone, goes to a person, who has three days to decide. If nobody does, the reward is paid.

In the demo, the friends and the warning signs are samples that you switch on yourself.

## How it works

The main idea is simple: **the AI does the talking, and normal code makes the decisions.** AI models are good with language but can get a date or an amount wrong. With people's money, that isn't acceptable.

When a customer asks something:

1. **Jev**, a small decision model, works out what they are asking and about which store.
2. **The rules engine** works out the answer. It is plain Python: dates, amounts and store rules, with no AI in it.
3. **Claude Haiku** puts that answer into a short, natural reply.
4. **A check** compares every number and date in the reply with what the engine said. If something doesn't match, the reply goes back to be rewritten. If it is still wrong, the customer never sees it.

Filing a claim uses no AI at all. Code reads the order back, checks for a clear yes, and checks the dates once more.

Voice calls use the same steps, so Max gives the same answers on a call and in chat. Deepgram turns speech into text, Cartesia speaks the reply, and LiveKit carries the call. Sarvam writes a short first line, so there is no awkward silence while Max checks.

| Part | Built with |
| --- | --- |
| Backend | Python, FastAPI |
| Website | React, TypeScript |
| Browser extension | Chrome extension, plain JavaScript |
| Android app | Java |
| AI | Claude Haiku 5.5, Jev |
| Voice | LiveKit, Deepgram, Sarvam, Cartesia |
| Hosting | Docker on AWS, domain on Cloudflare |

## How we tested it

- **555 backend tests** cover the rules, dates, money, chat, voice and login.
- **19 browser checks** go through the whole story in a real browser with the extension installed.
- **60 questions, 10 in each language option**, were asked to the real AI and marked by code. The first run got 57 right. We fixed what it found, and the latest run got all 60.
- **106 wrong numbers and dates**, put into replies on purpose, were all caught by the check.

These are our own tests on sample orders. Real customers will ask things we haven't thought of.

## What is real and what isn't

**Real:** the chat, the voice calls, the rules engine, reading a screenshot, drafting rules from terms, the extension and the Android app. The rules for nine stores come from Maximize's public pages, read on 20 December 2026.

**Not real yet:**

- Submitting a claim only marks it as sent. Nothing goes to Maximize or a store.
- The extension and Android app work on a sample store we made, not on the real Flipkart.
- Reports of how often cashback arrives are made up. The referral amounts are our suggestion.
- Accounts are kept in memory, so a restart clears them.
- Native speakers haven't checked the Tamil, Telugu, Bengali and Marathi replies yet.

## What comes next

These are not in the demo. They are what we would build with Maximize.

**Saving proof on every phone**

- **Android:** our test app uses Android's accessibility permission to read the order confirmation screen, and only in the sample store's app. The real version would sit inside Maximize's own app, cover real stores, and need Google Play's approval for that permission.
- **iPhone, shopping in Safari:** a Safari extension can do what our Chrome extension does, with mostly the same code.
- **iPhone, shopping in a store's app:** Apple doesn't let one app read another. The demo already accepts a screenshot. Forwarded order emails would be a second way.
- **Order emails, on any phone:** each customer gets their own address to forward orders to, and Max fills in the details. He wouldn't need access to their inbox.

**Connecting it to Maximize**

- Use real order and tracking data, send claims to the support team, and tell the customer when the status changes.
- Send phone notifications, and let people reach Max on WhatsApp or a phone number.
- Add more stores, and warn the team when a store changes its terms.
- Check referrals against real phone and payment details.

**Before real customers use it**

- Move accounts to a proper database, and get a privacy and legal review.
- Have native speakers check every language.
- Start with one store and a small group. Measure claims filed in time, support messages saved, and how often Max is wrong.

## Try it

1. Open the live demo and sign in.
2. Go to https://maxconcierge.tanushree.me/talk. It sets up a sample order whose cashback hasn't tracked, and opens Max.
3. Ask "Mera cashback kahan hai?", or press the microphone and say it.
4. Say yes when Max offers to file the claim, then look at My Claims.

The code is in the same repository as this document. The README explains how to run it.
