# Round 2: jury brief (top 15 · 100 points)

One section per point on the jury's card. Each claim says where it comes from: a **source** (linked at the end),
**this repo**, **live** (checked on Picoq's running servers on 13 Dec), or **`[YOU]`**, which only you can fill in
from your own users. Don't present a number you can't source. "We don't know yet" scores better than a guess.

**Team:** Nithin N (solo).

**Slides:** [Picoq-Voice-pitch.pptx](Picoq-Voice-pitch.pptx).

**The one line:** *Voice is how offline shops come online. The owner speaks sales at the counter, and the shop's
stock, prices and deals become live for WhatsApp buyers today and AI agents tomorrow. We're building the
foundation stone for the next Amazon, on the shops already in every street.*

---

## 1. Problem and market opportunity: 25%

### Who exactly the user is (not "everyone")
- **The owner of a small kirana (grocery and general store) in a Karnataka Tier-3 town**, starting with
  Gowribidanur: one or two people at the counter, a queue at peak hours, speaks **Kannada with English brand names**
  ("eradu Colgate ondu Lux"), paid in cash and UPI, keeps accounts in memory or a notebook.
- **Also the user: town supermarkets that already bill on computers.** Reddy's Supermart in Gowribidanur has
  computers and billing software, and still has **₹5 lakh of dead stock**. Billing records each sale; it doesn't tell
  the owner what's stuck or help sell it. *(Nithin, from the shop)*
- **Not the user (yet):** metro shops served by quick commerce.

### The specific pain: how often, and what it costs
- **How often:** every sale. The owner can't write each one down mid-queue, so they **don't know which product
  makes money, what's stuck, or what to reorder** until the shelf is empty or the stock has expired.
- **What it costs:**
  - **Cash locked in stock that doesn't sell.** One kirana transformation case found **20–30% of stock
    expired or unused** before the change *(Accenture)*. Money spent on stock comes back only when the stock sells
    *(Open Magazine)*.
  - **Time:** **74%** of 200 kirana owners named ordering, checking and receiving stock as their biggest
    operational pain *(Flourish Ventures)*.
  - **Our sample shop, from its own book:** 4 items unsold for 21 days with **₹28,700 stuck** in them. This is demo
    data, so say "for example". `[YOU: one real shop's number, if you have one]`

### Evidence from real users, not only desk research
- **Reddy's Supermart, Gowribidanur:** has computers and billing software, still **₹5 lakh of dead stock**. The gap
  isn't recording sales; it's knowing what's stuck and selling it.
- **Live (checked 13 Dec):** Picoq's agent server maps **28 places in Gowribidanur**: 6 grocery shops and
  supermarkets, 8 milk parlours, 2 bakeries, markets and petrol bunks. Each pin was placed in person.
- **This repo / Picoq-V2:** the WhatsApp price bot (V1) is **live with real users**, and Picoq Local's deals count
  how often buyers were shown each deal.
- `[YOU, the most important gap: say what you heard from real shop owners. How many you spoke to, and their own
  words (e.g. "I find out what's stuck when it expires"). Also V1's real numbers from /metrics: users, searches,
  messages per user. Even 3 conversations with quotes beat any report.]`

### How big the market is
- **Total:** India's grocery market was **~$658B in 2025**, and **kiranas hold ~91%** of it *(Redseer)*.
- **Number of kiranas:** **12–20 million** *(CB Insights)*; the government's figure is **1.4 crore (14 million)**
  *(cited via DPIIT/ONDC)*. Say "over a crore kiranas".
- **Still offline for commerce:** after about three years, only **~1.16 lakh retail sellers are live on ONDC**,
  India's open commerce network *(Dec 2025 parliamentary reply)*. That's **under 1%** of kiranas. Getting a shop's
  product list online is the bottleneck, and voice removes it.
- **Beachhead:** Gowribidanur town, **37,947 people in 2011**; the taluk, **~2.9 lakh** *(Census 2011)*.
  `[YOU: how many kiranas you have counted in town]`. Then Karnataka's Tier-3 towns, then Telugu and Hindi
  states (all three languages already work).

---

## 2. Competitive edge and adoption potential: 25%

### How users solve this today, and who the competitors are
| Today | What it does | What it leaves out |
|---|---|---|
| Memory, notebook, paper *khata* | Credit to regulars | No stock, no profit per product |
| Credit-ledger apps: **Khatabook** (claims 5 crore+ users), **OkCredit** (5M+ active merchants, ~2021) | Who owes what | Stock, profit, buyers |
| Billing / GST apps: **Vyapar** | Invoices, GST | Typing-first; needs a product list set up first |
| **Voice billing apps (new):** **Pilloo AI** (launched 2025 in Andhra Pradesh as "India's first voice-based billing agent"), **Udyog** (Hindi/Hinglish), **Total Bill** | Bills by voice | A bill, not a network: no buyers or agents on the other side |
| **ONDC** | Open network to sell online | The shop needs a digital product list first |

**Be honest on stage: voice billing alone isn't new.** Pilloo AI and others do it. Picoq's edge is what voice
*feeds*: stock and profit for the owner, live deals for WhatsApp buyers, and access for AI agents.

### Why users would switch, and why voice is better here
- **No setup:** it starts with the shop's products and **learns the owner's own words** ("colget" = Colgate,
  after one correction). No product list to type.
- **Answers, not just records:** "what made me money?" gives profit, not units sold ("Nandini Milk sold more, but
  earned less"); it also answers what's stuck, what to reorder, and how many days of stock are left.
- **The shop gets customers:** "clear the shampoos" builds a deal that keeps a 5% margin. One "yes" and it's
  **live to WhatsApp buyers**, with a QR at the counter. No ledger or billing app brings buyers.
- **Why voice:** hands full, a queue, Kannada mixed with English, often limited typing. **26%** of kirana owners
  find new tools hard to learn *(Flourish)*; speaking needs no learning. **1 in 5** Indian internet users already
  use voice commands, and **98%** use Indic languages online *(IAMAI–Kantar 2024)*.

### What makes it hard to copy: distribution, data, trust
1. **Data:** verified prices collected **in person** across Gowribidanur's shops, plus each shop's learnt words and
   real costs. A competitor would have to walk the town to collect them.
2. **Distribution:** the same WhatsApp number buyers already use for prices (V1); a QR at the counter; **AI agents
   can already find the shops** through Picoq's live agent server.
3. **Trust:** nothing saves without the owner's "yes"; prices show when they were seen; deals say "confirm at the
   shop"; buyers' phone numbers never reach the shop's screen.
4. **Lessons others learned the hard way:** munshiG, a voice kirana app from 2019, struggled with **accents, and with
   one item having different names in different languages** *(MicroSave)*. Picoq is built for exactly this: matching
   across Kannada, Telugu, Hindi and English in both scripts, and it learns each shop's own words.

### A realistic estimate of how many will adopt it
Say this is a plan, not a forecast. `[YOU: confirm or change these numbers]`
- **Pilot (3 months):** `[e.g. 10]` kiranas in Gowribidanur, chosen from the shops Picoq already maps.
- **Year 1:** `[e.g. 100–200]` shops across neighbouring Chikkaballapur-district towns, through the same in-person
  price-collection team.
- **Sanity check:** ONDC reached ~1.16 lakh live retail sellers in ~3 years with government backing. A small team
  should aim for depth in one district, not national numbers.

---

## 3. Technical depth and relevance: 25%

### How it works, and what we built on top of the APIs (not just a chatbot)
```
voice ─► speech-to-text (Sarvam, or the browser's own, free) ─► Picoq's rules engine (no AI needed)
          numbers in 4 languages · fuzzy product match · sizes / weights / ₹ amounts · total check
       ─► draft card ─► owner says "haudu" ─► SQLite book: stock, average cost, profit
       ─► insights (profit / stuck / reorder / days left) ─► clearance deal ─► Picoq Local ─► WhatsApp + AI agents
       AI agent ─► MCP request_order ─► shop phone reads it aloud ─► owner says "haudu" ─► sale recorded ─► agent: "ready"
```
Built here: spoken numbers in Kannada, Telugu and Hindi (both scripts) and English, including compounds (*nooru
tombattu* = 190); confidence bands (≥80% used, 50–80% three buttons, <50% "add as new"); learning per shop; pack
sizes, weights and rupee amounts ("half kg sugar", "nooru rupees sakkare"); profit at average cost; the deal engine;
offline queue; the agent server; and the **agent order loop** (an AI agent orders for pickup, the owner accepts by
voice). **Every feature works with no AI key.** 55 automated tests, including 80
unscripted counter sentences. *(this repo)*

### How the main task is completed by voice, end to end
**Say the sale → hear the total → say "haudu / avunu / haan" → saved, stock updated.** Stock in, every question,
undo ("hindakke") and publishing a deal ("yes") are voice too. *Listen at counter* keeps the mic on and turns only
sale phrases into cards. Still a tap: picking one of three close matches, and a brand-new product's price.

### Why voice suits the user, and does it work in their language or Hinglish
Code-mixed speech works, because brand names stay in English inside Kannada, Telugu or Hindi:
"eradu Colgate ondu Lux 475 UPI", "rendu Maggi oka Coke", "do Maggi ek Coke", "kitne Lux bache hai",
"Maggi eshtu ide". Each reply comes back in the owner's language, and in English if the phone has no Kannada
voice. *(this repo, all tested)*

**Live proof for agents:** Picoq's agent server is running now. Claude can list Gowribidanur's shops and read
Sample Kirana's stock, last updated by the voice app on 12 Dec at 20:33 IST.

---

## 4. Risks and challenges: 25%

### Key risks, and the fallback plan for each
| Risk | Fallback today | Next |
|---|---|---|
| **API cost** | Every feature works without paid APIs (browser speech, rules engine). Sarvam speech-to-text is **₹30 per hour of audio** *(Sarvam)*. Estimate: 150 sales a day × 5 seconds ≈ 12.5 minutes ≈ **₹6 a day, under ₹200 a month per shop** (speech-to-text only; spoken replies extra). Claude is used only for bill photos and sentences the rules can't read | Switch per shop between free and paid speech by its accuracy |
| **Accuracy** (noise, accents, mixed languages) | Below 60% confidence it asks again; close matches shown as buttons; a total check; **nothing saves without "yes"**; learns the shop's words | Measure the misheard rate with real owners |
| **Consent and privacy** (a mic at the counter) | Counter mode keeps only sale phrases; the pitch screen shows counts only; agents never see who collected a price; WhatsApp buyers start the chat themselves; agent orders carry no name, number or payment | A consent notice at the counter; per-shop logins before a second shop |
| **A runaway agent floods the counter** | Agent orders wait for the owner's "haudu"; at most 5 waiting, 10 items, 20 each, never above stock; expire in 10 minutes; undo cancels | Per-agent keys and rate limits before going public |
| **Owners stop using it** | No tap per sale (counter mode); replies spoken in their language | A daily WhatsApp summary |
| **Wrong prices shown to buyers** | Every price shows when it was seen; stale ones are marked; "confirm at the shop" | |
| **WhatsApp rules** (24-hour window) | Buyers start the chat by scanning the QR | Approved message templates |
| **Payments and regulation** as volume grows | Pilot uses payment links; RBI and GST rules flagged for review *(Picoq-V3 PRD)* | Review before scaling |

### What we don't know yet (say this out loud; it earns trust)
- Whether owners **keep using it after the first week** at a real counter.
- The **real misheard rate** in a noisy Kannada-speaking shop (tests use typed sentences, not live audio).
- **Willingness to pay**, and who pays: the shop, brands paying for clearance deals, or a fee per order.
- Whether **buyers act on deals** (we count views, not purchases yet).
- How soon **AI agents** become a real buyer channel in a Tier-3 town.

---

## Sources
- Redseer, kiranas ~91% of a ~$658B grocery market (2025): https://redseer.com/reports/why-indias-mass-grocery-still-leans-on-kirana-stores/ · https://www.tribuneindia.com/news/business/indias-mass-grocery-continues-to-rely-on-kiranas-report/
- CB Insights, 12–20M kiranas: https://www.cbinsights.com/research/kirana-store-india-retail
- Business Today, kirana count and closure claims (Dec 2026): https://www.businesstoday.in/india/story/18-5-lakh-kirana-shops-at-risk-of-closure-by-2031-warns-retailers-body-572242-2026-12-09
- ONDC, 1.16 lakh live retail sellers: https://www.freepressjournal.in/tech/over-116-lakh-retail-sellers-go-live-on-ondc-across-630-cities-towns-govt · 7 lakh onboarded: https://inc42.com/buzz/ondc-has-onboarded-7-lakh-sellers-till-now-piyush-goyal
- Flourish Ventures, 200 kiranas (74% stock pain, 26% find new tools hard): https://flourishventures.com/research/digitizing-the-corner-shop/india-spotlight/
- Accenture, kirana transformation (20–30% expired or unused stock): https://es2.slideshare.net/accenture/kirana-transformation-in-india
- Open Magazine, cash stuck on kirana shelves: https://openthemagazine.com/business/explained-ondcs-digidukaan-can-it-free-the-cash-stuck-on-kirana-shelves
- IAMAI–Kantar, Indic-language and voice use: https://www.business-standard.com/india-news/india-to-exceed-900mn-internet-users-by-2025-125011600669_1.html
- Khatabook user claim: https://www.similarweb.com/app/google/com.vaibhavkalpe.android.khatabook/india · OkCredit: https://techcrunch.com/?p=1991180
- Pilloo AI, voice billing launch: https://m.thewire.in/article/ptiprnews/pilloo-ai-launched-as-indias-first-voice-based-billing-accounting-ai-agent-for-small-and-medium-businesses-launched-by-andhra-pradesh-cm
- munshiG, voice kirana app lessons (2019): https://www.microsave.net/2019/07/12/munshig-digital-assistant-for-grocery-stores/
- Sarvam speech-to-text pricing: https://www.sarvam.ai/api-pricing · https://docs.sarvam.ai/api/getting-started/pricing
- Census 2011, Gauribidanur: https://www.census2011.co.in/data/town/803226-gauribidanur-karnataka.html
