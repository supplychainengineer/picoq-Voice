# Finale brief: Sunday 13 December

What is built, mapped to how each round scores it. `[fill in]` marks numbers only you can stand behind: don't
present a figure you can't source.

## Round 1: mentors, everybody (100 points)

### Build depth: 50%. *The logic, data and fallbacks built beyond the APIs*

Say this: **"Every feature works with no AI key. The APIs make it better; they aren't the product."**

| Built here, not an API call | Where |
|---|---|
| Spoken numbers in Kannada, Telugu, Hindi and English, both scripts, compounds (*nooru tombattu* = 190, *dedh sau* = 150) | `app/lang.py` |
| Fuzzy product matching with confidence bands: ≥80% used, 50–80% top 3 as buttons, <50% "add new product" | `app/parse.py` |
| Learns the shop's own words: pick the right product once and "colget" means Colgate from then on | `/api/learn` |
| Pack sizes, weights and rupee amounts: "half kg sugar", "toor dal 2 kg", "Colgate 100 gram", "₹100 of sugar" | `app/parse.py` |
| Total check: "I make it ₹475, you said ₹455. Which is right?" | `app/parse.py` |
| Profit by product (sales minus *average* cost, updated on every delivery), not by units sold | `app/insights.py` |
| Stuck stock (21 days unsold, cash locked), reorder (high profit, <7 days left), days of stock left per item | `app/insights.py` |
| Clearance deal that keeps a 5% margin, or a bundle with the fastest seller; one tap and it's live on WhatsApp | `insights.clear`, `app/local.py` |
| Fallbacks: no Sarvam key → browser speech; no Kannada voice → English; no Claude → rules; no network → saved on the phone, synced later; Picoq Local down → "saved here, not live yet" | throughout |
| 45 tests, including 80 off-script counter sentences that each broke once | `tests/` |

### Live reliability: 20%. *Mentors use it off-script and it holds up*

Hand them the phone and say: *"Say anything you'd say at a shop counter, in any language."* Off-script sentences
that now work (each is a test):

- "how many Lux left" / "Maggi eshtu ide?" / "kitne Lux bache hai": answers stock, price and days left. **Never a sale.**
- "give me three Parle-G", "customer took 5 Lays", "add 30 Lux" (stock in)
- "half kg sugar", "atta 5 kg one bag", "Red Label 250", "nooru rupees sakkare"
- "sales this week", "yesterday's sales", "best selling item", "make a deal for stuck items"
- "no wait" cancels the draft; "super!" is thanked; "the weather is nice" gets "I didn't follow"

**Nothing saves without a tap or a spoken "yes"**: a misheard sentence costs a retry, never wrong stock.

### Voice-first flow: 15%. *How much of the core task runs on voice*

Core loop on voice end to end: **say the sale → hear the total → say "haudu / avunu / haan" → saved**. Stock in,
every question, undo ("hindakke"), and publishing a deal ("yes") are all voice. *Listen at counter* keeps the mic
on and turns only sale phrases into cards.

Still a tap: adding a brand-new product's price, and picking between 3 close matches. **Sprint idea** if time
allows: answer "which one?" by voice ("the first one" / "modalanedu").

### User fit for voice: 15%. *A clear user, a real pain point, why voice wins*

- **User:** the kirana owner in Gowribidanur: one person at the counter, hands full, a queue, speaks Kannada with
  English brand names, often types slowly or not at all.
- **Pain:** they don't know which product makes them money, what's stuck, or what to reorder, because writing
  every sale down is impossible mid-queue. Cash is locked in unsold stock they can't see.
- **Why voice wins:** saying "eradu Colgate ondu Lux UPI" takes about 3 seconds, hands-free, in their language.
  Typing or scanning doesn't fit a busy counter.

## Round 2: jury, top 15 (100 points)

Full brief with research and sources: [ROUND2.md](ROUND2.md).

### Problem and market opportunity: 25%

- Who: small grocery and general stores (kirana) in Tier-3 towns, starting with Gowribidanur, Karnataka.
- How big: `[fill in: number of kirana stores in India / Karnataka, with source]`,
  `[fill in: shops already on Picoq Local, live from /pitch]`.
- Revenue: `[fill in: who pays: a per-shop monthly fee, a fee per deal or order (Picoq Local already charges a fee per paid order), brands paying for clearance deals]`.

### Competitive edge and adoption potential: 25%

- **Competition:** shop ledger and billing apps (`[fill in the ones you've compared: e.g. credit-ledger and
  billing apps]`). Check what each one offers before you claim "only we do X".
- **Why voice wins:** the owner speaks the sale in Kannada, Telugu or Hindi; no typing, no barcode, no catalogue
  setup (it starts with the shop's 30 products and learns their words).
- **Moat:**
  1. **The network:** a deal said at the counter goes live to WhatsApp buyers on Picoq Local, alongside prices
     collected in person at the town's shops. A ledger app has no buyers on the other side.
  2. **Local data:** each shop's learnt words and real costs, plus verified prices per shop that competitors
     would have to walk the town to collect.
  3. **Any AI agent can find the shops and order from them** (MCP server at `/mcp`): Claude asks for 2 Maggi, the
     shop's phone reads it aloud, the owner says "haudu", and Claude hears "ready for pickup, pay ₹28 at the counter".
- **Adoption:** a QR at the counter → WhatsApp, no app install for buyers; for owners the app opens in a browser.

### Technical depth and relevance: 25%. *Does it deliver on the problem?*

Show live, in this order (about 3 minutes):

1. Say a sale in Kannada → card with total → "haudu" → saved, stock goes down.
2. "What made me the most money?" → profit, not units ("Nandini Milk sold more, but earned less").
3. "Clear the shampoos" → deal that keeps the margin → "yes" → **live on Picoq Local** → judges scan the QR with
   their own phones and see the deal on WhatsApp.
4. `/pitch` on the projector: shops, live deals, items priced, live from Picoq Local.
5. **Agent order loop:** a judge asks Claude (connected to `/mcp`) "get me 2 Maggi from Reddy's" → the shop phone
   says "New order for pickup: 2 Maggi. ₹28. Accept?" → you say "haudu" → Claude: "Confirmed, ready for pickup at
   Reddy's Supermart. Pay ₹28 at the counter." (Ask Claude to check the order after you answer.)

### Risks and challenges: 25%. *What could go wrong, and how it's handled*

| Risk | How it's handled now | Next |
|---|---|---|
| Speech is misheard in a noisy shop | Below 0.6 confidence it asks again; close matches shown as buttons; nothing saves without "yes"; learns the shop's words | Sarvam models tuned for code-mixed Indian speech (already wired, needs the key) |
| Owner stops using it | Counter listening: no tap per sale; replies spoken in their language | Daily summary on WhatsApp |
| Paid APIs (Sarvam, Claude) go down or cost too much | Everything works without them | |
| Internet drops | Sales queue on the phone and sync later | |
| Privacy: a mic at the counter | Counter mode keeps only sale phrases; `/pitch` shows counts only; agents never see who collected a price | Consent notice at the counter |
| Wrong prices shown to buyers | Every price has the time it was seen; stale prices are marked | |
| WhatsApp rules (24-hour window, templates) | Buyers start the chat by scanning the QR | Approved templates for notices |
| No login on the voice app or `/mcp` yet | Fine for a one-shop demo | Per-shop accounts before a second shop |

## Before you walk up: checklist

- [ ] `.env`: `PICOQ_LOCAL_URL`, `PICOQ_OPS_KEY`, `PICOQ_BOT_KEY`, **`PICOQ_WHATSAPP_NUMBER`** (the QR needs it),
      and `SARVAM_API_KEY` for Kannada voices
- [ ] Picoq Local running and reachable; Reddy's Supermart is an active shop on it
- [ ] `docker compose up --build`; open `http://localhost:3000` in **Chrome** and allow the mic
- [ ] Scan the deal QR with your own phone once: does WhatsApp open and the bot list Reddy's deals?
- [ ] `/pitch` shows numbers (not "key not set") on the projector
- [ ] To start from the sample shop again: `docker compose down -v`
- [ ] Phone hotspot ready in case the venue Wi-Fi drops
