# Picoq Voice: the voice-first Shopify for Bharat's local shops

**The owner speaks. The shop sells to WhatsApp buyers today, and to AI agents tomorrow.**

India has 1.4 crore kiranas selling 91% of its groceries, and under 1% of them sell online. Even shops that bill on
computers don't know what's stuck: a town supermarket we met has lakhs of rupees in dead stock. Recording sales isn't
the gap. Knowing what's stuck, and selling it, is.

Picoq lets a local shop owner **speak** the shop's numbers at a busy counter, in Kannada, Telugu, Hindi or English
(mixed with English brand names: *"eradu Colgate, ondu Lux, 475 UPI"*), and turns them into a shop that runs itself:

- **Sale by voice, hands-free.** One listening session takes the whole order; Picoq reads it back and saves on *"haudu"*. Stock and cost update.
- **Answers, not records.** What made money, what's stuck, what to reorder, and a close-the-day briefing for perishables.
- **Stock health.** Reorder points with safety stock, A/B/C items, stock-outs, dead stock and shrinkage, measured against quick-commerce dark-store benchmarks.
- **GST, prepared.** Rates and HSN per item, GSTR-1 and GSTR-3B (or CMP-08) figures and due dates from the spoken sales, ready to file or hand to a CA.
- **Brings customers.** *"Clear the shampoos"* builds a deal that keeps a margin; one *"yes"* publishes it live on the shop's public page and to AI assistants.
- **Open to AI agents.** An MCP server at `/mcp` lets Claude, ChatGPT or any assistant find the shops' live prices, stock and deals (read-only: nothing an assistant asks can change the shop). Next: agents place pickup orders that the owner accepts by voice.
- **Four kinds of shop.** Kirana, barber, bakery and vegetables run on the same app.

It works with no AI key: spoken numbers, fuzzy product matching and the rules are built in, and Sarvam speech and Claude
only help when they're set up. This repo is the hackathon prototype, starting in Gowribidanur (Karnataka), with four
sample shops and 60 days of made-up sales already loaded.

## Run it

```bash
docker compose up
```

Open **http://localhost:3000**. No keys and no `.env` file are needed.

Use **Chrome** for voice: pick the language at the top (**ಕನ್ನಡ** by default, తెలుగు, हिंदी, English), tap the mic (*Hey, listen to me*) and say the whole order. Picoq stays quiet while you speak and lists the items under the mic; tap again to stop, and it reads the order back as one numbered list to correct and confirm. Chrome's speech recognition needs an internet connection. In any browser you can tap the example phrases or type what you'd say.

## What it does

| Say (or type) | Picoq |
|---|---|
| `eradu Colgate ondu Lux 475 UPI` (Kannada) / `రెండు కోల్గేట్, ఒక లక్స్` (Telugu) / `do Colgate ek Lux, cash` (Hindi) | A **sale card**: items, prices from the shop's list, total, payment. Save with a tap or by saying *haudu / avunu / haan*. Stock goes down. |
| `do Colgate ek Lux total 455 cash` | The spoken total doesn't match ₹475: *"I make it ₹475, you said ₹455. Which is right?"* with both as buttons. |
| `Received 20 Colgate at 82 each` / `Colgate ippattu bandide, 82` / `Bees Colgate aaye, 82 wala` | **Stock in**: quantity and cost. The product's cost becomes the average of what's on the shelf and what came in. |
| `What made me the most money this month?` | Top products by **profit** (sales minus cost), not by how many sold: *"Pantene made you the most… Nandini Milk sold more, but earned less."* |
| `What's stuck?` / `ಯಾವುದು ಮಾರಾಟವಾಗಿಲ್ಲ` | Items unsold for 21 days and the cash locked in them. |
| `What should I reorder?` | High-profit items with under 7 days of stock left, with a quantity for 14 days. |
| `Clear the shampoos` | A deal for the stuck shampoo that keeps a 5% margin, or a bundle with a fast seller. Publish it in one tap. |
| `cancel the last one` / `hindakke` / `venakki` / `wapas` / `delete the last sale` | Undoes the last entry (each saved card also has Undo for 10 seconds). |
| `How much Colgate do I have?` / `ಕೋಲ್ಗೇಟ್ ಎಷ್ಟು ಇದೆ` / `Colgate kitna hai` / `కోల్గేట్ ఎన్ని ఉన్నాయి` | Stock, price, what sold in 30 days and how many days the stock lasts. Never turned into a sale. |
| `Total sales yesterday` / `profit this week` / `ನಿನ್ನೆ ಲಾಭ ಎಷ್ಟು` / `pichle mahine kitna munafa` | Sales, profit and bills for yesterday, the last 7 days or the last 30 days. |
| `Best selling item?` | What sold the most, and whether that's also what earned the most. |
| `What's running low?` / `kya khatam hone wala hai` | The reorder list. |
| `Lux price 40` / `Lux bele nalavattu maadi` / `Colgate ka daam 215 karo` | A price change card (*₹35 now, change to ₹40?*), warned if below cost. Saved only on a tap or *yes*. |
| `Add a new product Hide and Seek price 30` | A new product card; if it's already on the list (*Good Day biscuit*), Picoq says so instead. |
| `Who owes me money?` / `Ramesh 200 udri` | Says plainly that udhaar (credit) isn't kept yet, rather than guessing. |

| `Shops near me` / `Where can I get milk near me?` / `ಹತ್ತಿರ ಪೆಟ್ರೋಲ್ ಬಂಕ್ ಎಲ್ಲಿ` / `sabzi kahan milega` / `దగ్గరలో బేకరీ` | The nearest of Gowribidanur's 27 shops on Picoq (milk, petrol, vegetables, fruits, flowers, bakery, grocery), with distance and a map link, spoken in the language asked. Distances are from Gandhi Circle until **📍 Use my location** is tapped. |

Numbers that can't be right are caught: `0 Colgate` is asked again, and selling more than is on the shelf
(*1000000 Lux*) shows the card with *Only 125 in stock: check the number.*

Every reply is shown and **spoken** in the language used. Browsers usually have English and Hindi voices but no Kannada or Telugu voice: without `SARVAM_API_KEY`, those replies are spoken in English (and shown in Kannada or Telugu). With the key, Sarvam speaks them in Kannada and Telugu.

**Listen at counter**: keeps the mic on at the counter and turns only sale phrases into cards to confirm. Nothing
else that is said is kept.

**Bill photo** (📷): a photo of a printed bill or a billing-screen screenshot becomes the same sale card (needs a key, see below).

## Connector for AI assistants

`/mcp` is an MCP server (streamable HTTP, read-only, no key), so Claude or any assistant can answer "shops near me in
Gowribidanur" and "where can I get tomatoes" from the same data, for every Picoq shop (kirana, barber, bakery, vegetables):

| Tool | Answers |
|---|---|
| `find_shops_near` | Nearest shops, optionally one type, from a location (`lat,lng`) or a landmark (*KSRTC Bus Stand*, *Gandhi Circle*, *BH Road*) |
| `shop_products` | The shops' products, prices and whether they're in stock (never costs or margins); every shop unless `shop` names one |
| `shop_deals` | Deals the owners published by voice, newest first |
| `search`, `fetch` | Search every shop for a product, then its full live record |

In Claude: **Settings → Connectors → Add custom connector** → `https://<your-host>/mcp`. Then ask *"Where's the nearest
milk parlour to the KSRTC bus stand in Gowribidanur?"* or *"Any shampoo deals in Gowribidanur?"*. The shop's own name and
map point can be set with `PICOQ_SHOP_NAME`, `PICOQ_SHOP_LAT` and `PICOQ_SHOP_LNG`.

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
| `ANTHROPIC_API_KEY` | Claude reads **bill photos**, and understands anything the built-in rules miss: any language or mix, misheard words, any request, small talk (see below) | Bill photos say "key not set"; the rules still answer everything they know |
| `PICOQ_MODEL` | Claude model to use (default `claude-opus-5-5`) | |

## How it's built

```
app/lang.py      spoken numbers, command words and replies in Kannada, Telugu, Hindi (both scripts)
app/parse.py     what was said -> sale / stock in / question / deal; fuzzy product matching with confidence
app/insights.py  profit by product, stuck stock, reorder list, today, deal pricing
app/db.py        SQLite: products (+ the names people say), entries, lines, deals; sample shop and sales
app/keys.py      optional Sarvam speech and Claude (bill photos, anything the rules miss)
app/main.py      FastAPI routes
static/          the one-screen app: tap-to-talk listening, cards, undo, counter listening, offline queue
tests/           python -m unittest discover -s tests
```

- **Stack:** Python 3.12, FastAPI, SQLite, plain HTML/JS.
- **Data:** kept in a Docker volume (`picoq-data`). Delete the volume to start again with the sample shop.
- **Prices:** all sample products and prices are invented for the demo.

## Rules first, Claude when they miss

Every sentence goes to the built-in rules first: instant, free, offline, and they never make up a price. When they can't
place it (a word they don't know, a mix of languages, a misheard "houdu", small talk), and `ANTHROPIC_API_KEY` is set,
Claude works out what was meant and names one of the app's own intents: a sale, stock in, a question, a price change, a
new product, shops nearby, yes, no, undo or chat. The app turns that into a line the rules read and reads it again, so:

- prices, totals and stock still come from the shop's list, and only products on the list are used;
- nothing is saved without a yes, as before;
- small talk gets a short reply in the speaker's own language and script;
- if Claude is slow, unreachable or unsure, the rules' own answer stands.

Claude runs at low effort to answer quickly, and with refusal fallback turned on (another model answers if one declines).

## The shop as AI agents see it (agentic commerce)
The same records the owner keeps by voice are published, live, for AI assistants and AI search:

| Path | What |
|------|------|
| `/store` | A plain page with schema.org `GroceryStore` + `Offer` data: price, in stock / only a few left / out of stock, open now |
| `/store.json` | The same as JSON (`?item=maggi` filters, `?shop=fresh` picks the shop; `/store?shop=fresh` too) |
| `/mcp` | MCP connector (read-only, no key): `shop_products`, `shop_deals`, `search`, `fetch`, `find_shops_near`, `barber_times`, `bakery_cakes` |
| `/llms.txt`, `/sitemap.xml` | Pointers for AI crawlers |

**Public address (e.g. `store.picoq.si`).** Point a subdomain at this app (Render → Custom Domains, a CNAME at the
registrar) and set `PICOQ_PUBLIC_URL=https://store.picoq.si`. On that address only the public pages and `/mcp` are served,
with the store at `/`; the owner's screens and `/api` answer 404. Never shared: cost, margin, profit, exact stock counts,
customers.

**Search engines hear about changes.** Set `INDEXNOW_KEY` (any 8–128 letters/digits; it's public by design) and every
change to stock, prices, deals or open/closed pings IndexNow (Bing, which ChatGPT search uses, and others), at most once
per 10 minutes. The key file is served at `/<key>.txt`.

**ChatGPT and Claude connectors.** `/mcp` also has `search` and `fetch`, the pair ChatGPT connectors look for.

## One Picoq, four businesses (demo)

The buttons at the top of the page switch between **Kirana**, **Barber**, **Bakery** and **Vegetables**. Each has its
own book: a separate SQLite file next to `PICOQ_DB` (`picoq-barber.db`, `picoq-bakery.db`, `picoq-fresh.db`) with 60 days of made-up sales, so
the same voice commands and questions work for each ("eradu cutting ondu shave 250 UPI", "mooru puff eradu tea 90
cash", "what made me the most money?"). Services (haircut, tea) have no stock and are left out of the stock alerts.

The barber and the bakery also show **online bookings on WhatsApp**: the advance, booking charge and cancellation
policy, and (with `PICOQ_LOCAL_PUBLIC_URL` set to Picoq Local's address) the live open times or cake prices and a
"Book on WhatsApp" link. The connector at `/mcp` has the same as `barber_times` and `bakery_cakes`, so ChatGPT and
Claude can tell people where to book. Assistants can't book: the customer books and pays on WhatsApp.

## Close the day (perishables)

Every evening an owner needs three answers: how did today go, what goes bad tonight, and how much to buy at the market
tomorrow. The **Close the day** panel (and the voice question: "close the day", "what should I order for tomorrow?",
"ನಾಳೆಗೆ ಏನು ತರಿಸಬೇಕು", "రేపటికి ఏం తెప్పించాలి", "आज का हिसाब") gives them, and **Hear it** reads it out in the
owner's language.

- **Today:** sales against a usual day of the same weekday, up to the same time.
- **Spoils tonight:** stock is aged first in, first out from the deliveries Picoq heard; what's past its shelf life
  after the rest of today's expected sales is listed with a markdown price. **Thrown** writes it off (out of stock,
  into the waste book at cost).
- **Order for tomorrow:** for each perishable, expected sales for tomorrow's weekday (the same weekday over 4 weeks,
  blended with the last 7 days), plus a buffer that depends on shelf life, less what will still be good tomorrow.
  Packaged goods about to run out ride along. One tap sends the list to the supplier on WhatsApp.
- **The outcome:** the last 28 days are replayed buying what Picoq would have said each morning, against the same
  sales. The panel shows the waste really thrown away, the waste it would have been, and the profit a leaner order
  would have missed, with the net saving per month.

Shelf lives are per product (`products.shelf_days`; milk, curd, puffs and pastries are set for the sample shops). The
**Vegetables** demo shop is run by gut feel for 60 days (buy a busy day and a half each morning), so the replay has
real waste to cut: on the sample, ₹7,163 thrown away in 4 weeks against ₹962 ordering Picoq's way, about ₹3,500 a
month more profit after missed sales. Spoken quantities include half and quarter kilos ("ardha kg beans", "ಅರ್ಧ ಕೆಜಿ",
"आधा किलो", "pav kilo chilli").

## Stock health (the dark-store playbook, for one counter)

Inventory → **Stock health** runs stock the way quick-commerce dark stores do, sized for a kirana:

- **Reorder point** = expected daily sales × supplier lead time (2 days) + safety stock (1.65 × day-to-day swing × √lead time). Below it, Picoq orders enough for the lead time plus 7 (A), 10 (B) or 14 (C) days.
- **A / B / C:** the few items that make 80% of sales are never allowed to run out.
- **Stock-out rate** (keep under 3%) and **fill rate**: how much of each day's demand is on the shelf.
- **Dead stock:** money stuck in items that haven't sold in 30 days.
- **Days of cover and stock turns:** whether too much money sits on the shelf.
- **Shrinkage:** count a few items a day and type the number; anything missing (theft, mistakes, expiry) is measured against the ~1% of stock value dark stores plan for.
- **Near the counter:** the fastest sellers, kept within reach.
- **Festivals ahead:** Christmas, New Year, Sankranti and holidays lift particular items.

## GST (prepared, not filed)

The **GST** area works out the shop's returns from the sales and deliveries it records. Prices include GST, so each sale is split into its taxable value plus CGST and SGST at the product's rate. Rates and HSN codes default to the September 2025 rates, and the owner can change them.

- **Not registered:** sales this financial year against the limit (₹40 lakh for goods, ₹20 lakh for a services business), and when the current pace would cross it.
- **Composition:** CMP-08 every quarter (1% of taxable sales) and GSTR-4 once a year.
- **Regular:** monthly or quarterly (QRMP). GSTR-1 gets B2C sales by rate and the HSN summary. GSTR-3B gets tax on sales minus input credit, box by box.
- Due dates are shown for each return. **Download sheet** gives the numbers to enter on the GST portal, or to send to a CA.
- Ask by voice: "GST eshtu kattabeku?"

Picoq doesn't file: that needs the owner's GST portal login and OTP. Input credit is an estimate from recorded deliveries; only invoices from registered suppliers that show in GSTR-2B can be claimed. A CA's once-a-year check is still worth it.
