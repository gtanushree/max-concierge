# Max Concierge

A concept demo of a cashback assistant. Max saves proof of an order, notices when its cashback hasn't tracked, and
has the claim filled in before the last day. Customers can type or talk to him in Hindi, English, Tamil, Telugu,
Bengali or Marathi.

A rules engine decides every date and amount. Claude only writes the sentences.

Sample data only. This is not a Maximize product. For a short, non-technical introduction, read
[docs/max-concierge.md](docs/max-concierge.md).

## Folders

| Folder | What's in it |
| --- | --- |
| `backend/app/engine` | Rules, dates, money, payment options and referrals. Plain code, no AI. |
| `backend/app/concierge` | The chat: routing, Claude, the tools it may call and the check on every reply |
| `backend/app/voice` | Voice calls |
| `backend/app/account` | The sample account: orders, claims, screenshots, referrals and drafted rules |
| `backend/tests`, `backend/evals` | Tests, and the question set run against the real models |
| `web/src/site`, `web/src/max` | The site, and Max's chat and call window |
| `extension` | Chrome extension that saves proof on the confirmation page |
| `android` | The same for Android, plus a small sample store app |
| `mock-store` | The made-up store that the extension works on |
| `e2e` | Browser checks of the whole story |
| `deploy` | Hosting |

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node 22 or newer. Copy `backend/.env.example` to `backend/.env` and fill
in the keys. Then use four terminals:

```bash
cd backend && uv run --env-file .env uvicorn app.main:app --port 8000
```

```bash
cd backend && uv run --env-file .env python -m app.voice.worker start
```

```bash
cd web && npm install && npm run dev
```

```bash
cd web && npm run store
```

Open http://localhost:5180. The second terminal is only for calls.

**Extension:** open `chrome://extensions`, turn on Developer mode, choose "Load unpacked" and pick the `extension`
folder.

**Android:** `android/build.sh` builds both apps. `android/walkthrough.sh <emulator serial> <folder>` installs them on a
running emulator and walks through an order. Its tap positions are for a Pixel 8.

## How one message is answered

1. Jev works out the question and the store (`concierge/router.py`). Code reads the date or amount from the message.
2. The engine works out the answer and names the rules it used (`engine/`).
3. Claude Haiku puts it into words (`concierge/agent.py`).
4. Every number and date in the reply must come from the engine or the customer (`concierge/guard.py`). If one doesn't,
   the reply is sent back once. If it is still wrong, it isn't shown.

If Jev isn't sure, Claude picks from the same tools instead. Claims are filed by code, and only after a plain yes
(`concierge/consent.py`). A call goes through the same steps as a typed message.

## Checks

```bash
cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest -q
```

```bash
cd web && npm run format:check && npm run build
```

With the backend, site and store running, this walks the whole story in a test browser. It needs Playwright's Chromium
(`npx playwright-core install chromium`), or set `CHROMIUM` to another Chromium's path:

```bash
cd e2e && npm install && npm run check
```

The question set uses the real models and saves its score for the site:

```bash
cd backend && uv run --env-file .env python -m evals.scorecard
```

## What is sample and what isn't

- Store rules come from Maximize's public pages, each with its link and the date it was read (`engine/seed.py`).
  Cashback rates and gift-card discounts were read the same day (`concierge/sample_routes.py`).
- Reports of how often cashback arrives, the cards, the friends and the orders are invented.
- Referral amounts, limits and the 3% margin are our own guesses (`engine/referrals.py`).
- "Submit claim" only marks the claim as sent. Nothing leaves the demo.
- Accounts live in memory, so a restart clears them.
- The regional-language lines haven't been checked by native speakers.

## Sharing it

With `DEMO_PASSWORD` set, the whole demo runs from one container, at one address, behind that password. Each visitor
gets their own account, and daily limits on paid requests apply (`backend/app/visitors.py`).

| Setting | What it is |
| --- | --- |
| `DEMO_PASSWORD` | At least 12 characters. Changing it signs everyone out. |
| `PUBLIC_URL` | The address people open, starting with `https://` |
| The keys in `backend/.env.example` | Set on the host. They are never copied into the image. |

To try it on this computer:

```bash
docker build -t max-demo .
```

```bash
docker run --rm -p 127.0.0.1:8010:8000 --env-file backend/.env -e MAX_AGENT_NAME=max-trial -e DEMO_PASSWORD=<password> -e PUBLIC_URL=http://localhost:8010 max-demo
```

To host it, see [deploy/README.md](deploy/README.md).
