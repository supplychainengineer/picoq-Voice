# Picoq: run a small shop by voice

India's small shop owners see what leaves the shelf, but not what it earned. Picoq lets the owner **speak** the shop's
numbers in Kannada, Telugu or Hindi (mixed with English product names), and answers the questions that matter:
**what made me the most money, what's stuck, and what should I reorder.**

This repo is the hackathon prototype: a one-screen mobile web app with a sample kirana store and 60 days of
made-up sales already loaded.

## Run it

```bash
docker compose up
```

Open **http://localhost:3000**. No keys and no `.env` file are needed.

Use **Chrome** for voice: pick the language at the top (**ಕನ್ನಡ** by default, తెలుగు, हिंदी, English), tap the green mic once and speak. It keeps listening, shows your words as you speak, and turns each sentence into a card when you pause. Tap again to stop. Chrome's speech recognition needs an internet connection. In any browser you can tap the example phrases or type what you'd say.

## What it does

| Say (or type) | Picoq |
|---|---|
| `eradu Colgate ondu Lux 475 UPI` (Kannada) / `రెండు కోల్గేట్, ఒక లక్స్` (Telugu) / `do Colgate ek Lux, cash` (Hindi) | A **sale card**: items, prices from the shop's list, total, payment. Save with a tap or by saying *haudu / avunu / haan*. Stock goes down. |
| `do Colgate ek Lux total 455 cash` | The spoken total doesn't match ₹475: *"I make it ₹475, you said ₹455. Which is right?"* with both as buttons. |
| `Received 20 Colgate at 82 each` / `Colgate ippattu bandide, 82` / `Bees Colgate aaye, 82 wala` | **Stock in**: quantity and cost. The product's cost becomes the average of what's on the shelf and what came in. |
| `What made me the most money this month?` | Top products by **profit** (sales minus cost), not by how many sold: *"Pantene made you the most… Nandini Milk sold more, but earned less."* |
| `What's stuck?` / `ಯಾವುದು ಮಾರಾಟವಾಗಿಲ್ಲ` | Items unsold for 21 days and the cash locked in them. |
| `What should I reorder?` | High-profit items with under 7 days of stock left, with a quantity for 14 days. |
| `How many Lux left?` / `price of Colgate` / `Maggi eshtu ide?` / `kitne Lux bache hai` | **One product**: stock, price, and how many days the stock lasts at the last 30 days' pace. A question, never a sale card. |
| `Sales this week` / `yesterday's sales` / `best selling item` | Last 7 days by day (with the best day), yesterday, or the top earner and fastest seller. |
| `half kg sugar` / `toor dal 2 kg` / `Colgate 100 gram` / `nooru rupees sakkare` | **Weights, pack sizes and rupee amounts**: 0.5 of the 1 kg pack, 2 packs, the 100 g Colgate, ₹100 worth of sugar. |
| `Clear the shampoos` | A deal for the stuck shampoo that keeps a 5% margin, or a bundle with a fast seller. Publish it in one tap: it goes **live on Picoq Local** for WhatsApp buyers, with a QR to scan (see below). |
| `cancel the last one` / `hindakke` / `venakki` / `wapas` | Undoes the last entry (each saved card also has Undo for 10 seconds). |

Every reply is shown and **spoken** in the language used. Browsers usually have English and Hindi voices but no Kannada or Telugu voice: without `SARVAM_API_KEY`, those replies are spoken in English (and shown in Kannada or Telugu). With the key, Sarvam speaks them in Kannada and Telugu.

**Listen at counter**: keeps the mic on at the counter and turns only sale phrases into cards to confirm. Nothing
else that is said is kept.

**Deals go live**: publishing saves the deal here, then sends it to Picoq Local's live deals
(`POST {PICOQ_LOCAL_URL}/api/ops/deals`, as *name, MRP, deal price*, for 14 days) at the shop named by
`PICOQ_SHOP_NAME` (Reddy's Supermart for the demo). The card then shows a QR that opens the Picoq WhatsApp bot on
that shop's deals (*"Reddy's Supermart offers"*), so anyone can scan it with their own phone. If Picoq Local can't be
reached, the key is wrong or not set, the deal stays saved here and the card says **"Saved here, not live yet"** and why.

**Bill photo** (📷): a photo of a printed bill or a billing-screen screenshot becomes the same sale card (needs a key, see below).

## Pitch screen: `/pitch`

Open `http://localhost:3000/pitch` on the projector: three big live numbers from Picoq Local (**shops**, **live
deals**, **items priced**), refreshed every 15 seconds. It needs `PICOQ_LOCAL_URL` and `PICOQ_OPS_KEY` (without them it
says which is not set). The server reduces Picoq Local's workspace to those three counts before answering
(`GET /api/pitch`), so no customer names, phone numbers, messages or shops' prices ever reach the screen.

## For AI agents: MCP server at `/mcp`

Any AI agent that speaks [MCP](https://modelcontextprotocol.io) can find the town's shops through Picoq. The app
serves a small MCP server at `http://localhost:3000/mcp` (Streamable HTTP), started with the app. Three tools read, and
two let an agent order from this shop for pickup:

| Tool | What it answers | From |
|---|---|---|
| `find_price(item)` | *"Where is Diet Coke cheapest?"*: prices per shop, unit, when each was seen, whether it's still current | Picoq Local `GET /api/local/search?q=` (bot key) |
| `shop_deals()` | Deals running today at the town's shops, biggest saving first | Picoq Local `GET /api/local/deals` (bot key) |
| `shop_insights(question)` | This shop's profit, stuck stock, what to reorder, today's sales (*"what's stuck?"*, Kannada / Telugu / Hindi too) | The voice app's own book |
| `request_order(items)` | *"Get me 2 Maggi from Reddy's"*: asks the shop to hold items for pickup, returns an `order_id` | The voice app: read aloud on the shop's phone |
| `check_order(order_id)` | Accepted (ready, pay at the counter), declined, still waiting, or expired | The voice app |

**The agent order loop.** An agent calls `request_order([{"item": "Maggi", "qty": 2}])`. Within a few seconds the
shop's phone shows the order and reads it aloud in the owner's language (*"New order for pickup: 2 Maggi. ₹28.
Accept?"*). The owner says **"haudu"** (or taps Accept): the sale is recorded and stock goes down, and plain undo
("hindakke") cancels it. Saying **"illa"** (or tapping Decline) refuses it. `check_order` then tells the agent
*"Confirmed: ready for pickup at Reddy's Supermart. Pay ₹28 at the counter."* Limits: nothing is paid online, no
name or phone number is asked for, up to 10 items and 1–20 of each, never more than the stock, at most 5 orders
waiting at once, and an unanswered request expires after 10 minutes. The agent sees prices and its order, never
costs or stock levels.

Needs `PICOQ_LOCAL_URL` and `PICOQ_BOT_KEY` for the first two (without them the tool answers "PICOQ_BOT_KEY not set:
key not set"); `shop_insights` always works. Agent lookups aren't counted as buyers' searches or deal views on
Picoq Local, and who collected a price (name, GPS pin, trip) is removed before an agent sees it.

**Claude Code:**

```bash
claude mcp add --transport http picoq http://localhost:3000/mcp
```

Then ask: *"Using picoq, where is Diet Coke cheapest, and what deals are on?"*

**Claude (claude.ai or Claude Desktop):** Settings → Connectors → *Add custom connector*, URL
`https://<your-address>/mcp`. claude.ai connects from the internet, so it needs a public HTTPS address for the app
(for a demo, a tunnel such as `cloudflared tunnel --url http://localhost:3000`). The server has no login of its own:
anyone who can reach the address can use the tools, including this shop's profit answers, and can send orders
(within the limits above; the owner still has to say yes).

**Test it with the MCP Inspector:**

```bash
npx @modelcontextprotocol/inspector
```

Choose *Streamable HTTP*, URL `http://localhost:3000/mcp`, Connect, then *Tools*. Or from the command line:

```bash
npx @modelcontextprotocol/inspector --cli http://localhost:3000/mcp --transport http --method tools/list
```

```bash
npx @modelcontextprotocol/inspector --cli http://localhost:3000/mcp --transport http --method tools/call --tool-name find_price --tool-arg item="Diet Coke"
```

## When things go wrong

- **Noise:** if speech confidence is below 0.6, Picoq doesn't guess. It asks again in the user's language
  (*Matte heli? / Malli cheppandi? / Phir se boliye?*) and shows what it half-heard in grey.
- **Misheard product:** fuzzy matching against every product's names in English letters and Kannada, Telugu and
  Hindi script.
  - 80% or more: used, with the match shown (*heard "colget" → Colgate Charcoal*).
  - 50–80%: the top 3 shown as buttons.
  - Below 50%: offer to add a new product.
- **Learning:** when the owner picks the right product, the misheard word is saved for that shop, so next time it's
  understood (*Learnt: "colget" = Colgate*).
- **Mixed languages and numbers:** spoken numbers in all three languages and both scripts, including compounds:
  *nooru tombattu* = 190, *eradu nooru* = 200, *dedh sau* = 150. Digits said next to each other ("20 82") are kept apart.
- **Offline:** a save that can't reach the server is kept on the phone and synced when it's back online.
- **Nothing saves without a tap or a spoken "yes".**

## Environment variables (all optional)

Copy `.env.example` to `.env` to switch these on (read by `docker compose`, and by the app itself when run with `python -m uvicorn app.main:app --port 3000`). Without them the app runs fully and the features that need a key say "key not set".

| Variable | What it adds | Without it |
|---|---|---|
| `SARVAM_API_KEY` | [Sarvam AI](https://www.sarvam.ai) speech-to-text and voices, made for Indian languages and code-mixed speech; cuts speech at each pause | Chrome's speech recognition in the chosen language (Kannada, Telugu, Hindi or English) and the browser's voices |
| `ANTHROPIC_API_KEY` | Claude reads **bill photos**, and rewrites sentences the built-in rules can't read | Bill photos say "key not set"; everything else works |
| `PICOQ_MODEL` | Claude model to use (default `claude-sonnet-5-5`) | |
| `PICOQ_LOCAL_URL` | Picoq Local's address. From Docker, a Picoq Local on this computer is `http://host.docker.internal:8000` | Deals are "saved here, not live yet"; `/pitch` and the MCP price and deal tools say "key not set" |
| `PICOQ_OPS_KEY` | Picoq Local's ops key: publishes this shop's deals; counts for `/pitch` | Deals are "saved here, not live yet"; `/pitch` says "key not set" |
| `PICOQ_BOT_KEY` | Picoq Local's bot key: read-only search and deals for the MCP tools | `find_price` and `shop_deals` say "key not set" |
| `PICOQ_SHOP_NAME` / `PICOQ_SHOP_ID` | The shop on Picoq Local (default `Reddy's Supermart`, looked up by name once; the id skips the lookup) | |
| `PICOQ_WHATSAPP_NUMBER` | The Picoq WhatsApp bot's number, digits with country code: the deal QR opens it | The deal goes live; the QR says "key not set" |

Finale demo script, judging map and checklist: [docs/FINALE.md](docs/FINALE.md).

## How it's built

```
app/lang.py      spoken numbers, command words and replies in Kannada, Telugu, Hindi (both scripts)
app/parse.py     what was said -> sale / stock in / question / deal; fuzzy product matching with confidence
app/insights.py  profit by product, stuck stock, reorder list, today, deal pricing
app/db.py        SQLite: products (+ the names people say), entries, lines, deals; sample shop and sales
app/keys.py      optional Sarvam speech and Claude (bill photos, hard sentences)
app/local.py     Picoq Local: deals go live, the deal QR, read-only search and deals
static/pitch.html the projector screen at /pitch (counts only)
app/agent.py     MCP server for AI agents at /mcp: find_price, shop_deals, shop_insights, request_order, check_order
app/orders.py    agent orders: request, owner accepts or declines by voice, expiry, limits
app/main.py      FastAPI routes
static/          the one-screen app: tap-to-talk listening, cards, undo, counter listening, offline queue
tests/           python -m unittest discover -s tests
```

- **Stack:** Python 3.12, FastAPI, SQLite, plain HTML/JS.
- **Data:** kept in a Docker volume (`picoq-data`). Delete the volume to start again with the sample shop.
- **Prices:** all sample products and prices are invented for the demo.
