# Picoq Voice

**Run a local shop by voice. Find slow-moving stock and turn it into a deal customers can discover.**

At Reddy’s Supermart in Gowribidanur, Karnataka, the team found ₹5 lakh tied up in unsold stock. The store already had computerized billing. The owner still needed to know which products were sitting on the shelf and what to do about them.

Picoq Voice is a Scaler × Wispr hackathon prototype for shopkeepers who serve customers while keeping the books. Owners can speak Kannada, Telugu, Hindi or English, mixing local number words with English brand names. The same sales records power profit reports, reorder suggestions, GST worksheets and a public storefront.

## From a spoken sale to a published deal

> **Owner** — “Eradu Colgate, ondu Lux, 475 UPI.”  
> **Picoq** — 2 × Colgate Charcoal, 1 × Lux Soap · **₹475** · UPI  
> **Owner** — “Haudu.” (Yes.)

Picoq looks up prices in the shop’s catalogue. If the owner says ₹455 instead, Picoq shows both totals and asks which is right. Once the owner confirms, Picoq records the sale and reduces stock.

Try these questions against the demo shop’s 60 days of sample sales.

| Ask | What to look for |
| --- | --- |
| “What made me the most money this month?” | Products ranked by sales minus cost. Milk can outsell shampoo and still earn less. |
| “What’s stuck?” | Items with no sales for 21 days and the money tied up in each, calculated as quantity on hand × unit cost. |
| “Clear the shampoos.” | Review a suggested markdown that keeps a 5% margin or a bundle with a faster seller. Publish the deal to make it visible to shoppers. |
| “What should I reorder?” | Profitable items with less than a week of stock and suggested quantities for the next 14 days. |
| “Close the day.” | Review sales, perishables at risk of spoiling and tomorrow’s shopping list. |

## Run the demo

With Docker and Docker Compose installed, run this from the repository root.

```bash
docker compose up --build
```

Open [localhost:3000](http://localhost:3000) and select **Kirana**. No API keys or `.env` file are required.

1. In Chrome, choose a language, tap the microphone and allow microphone access. Chrome speech recognition needs an internet connection. You can also type or tap a sample phrase.
2. Try the sale above. Pause to review the card, then say “haudu”, “avunu”, “haan” or “yes” to save. Say “cancel the last one” to undo it.
3. Ask “What’s stuck?”, publish a deal and check the [public storefront](http://localhost:3000/store).

Switch to **Barber**, **Bakery** or **Vegetables** to try another business. Each has a separate SQLite database with fictional transactions. Services such as haircuts stay out of stock alerts. Docker keeps the databases in the `picoq-data` volume across restarts.

## At the counter

| Say or type | Result |
| --- | --- |
| “రెండు కోల్గేట్, ఒక లక్స్” or “do Colgate ek Lux, cash” | Review a sale in Telugu or Hindi. |
| “Received 20 Colgate at 82 each” | Add a delivery and recalculate the weighted average unit cost. |
| “Colgate kitna hai?” | Check stock, price and recent sales without creating a bill. |
| “Lux price 40” | Review a price change with a warning if the new price is below cost. |
| “Add a new product Hide and Seek price 30” | Create a catalogue entry after checking for duplicates. |
| “GST eshtu kattabeku?” | See estimated GST based on recorded transactions. |

Picoq asks the speaker to repeat low-confidence speech. When several products sound alike, the owner can pick a match. The shop remembers that correction, so “colget” can mean Colgate next time. The parser also understands spoken numbers such as *nooru tombattu* (190), weights and pack sizes.

**Stock health** shows how quickly inventory sells, when to reorder with safety stock and where physical counts differ from recorded quantities. Customer credit balances (udhaar) are outside the demo.

**GST preparation** uses product rates and HSN codes to prepare figures for GSTR-1 and GSTR-3B or composition schemes such as CMP-08 and GSTR-4. Download the worksheet and verify rates and eligible input credit against supplier invoices and GSTR-2B before filing. Picoq does not file returns.

## How buyers find the shop

A customer can ask “Where can I get milk near the KSRTC bus stand in Gowribidanur?” or “Any shampoo deals nearby?” Picoq uses local shop listings, published offers and availability. The demo uses Gandhi Circle as its starting point unless the buyer shares a location. Buyers can send orders through WhatsApp.

| Endpoint | Purpose |
| --- | --- |
| [`/store`](http://localhost:3000/store) | Public catalogue with prices, availability and structured data for search engines |
| [`/store.json?item=maggi`](http://localhost:3000/store.json?item=maggi) | Filtered catalogue in JSON |
| `/mcp` | Read-only Model Context Protocol connector for AI assistants |
| `/llms.txt`, `/sitemap.xml` | Links for crawlers |

Connect an MCP client to `https://<your-host>/mcp` over Streamable HTTP. Use `find_shops_near`, `shop_products` and `shop_deals` for local shopping, `search` and `fetch` for individual listings, or `barber_times` and `bakery_cakes` for booking options.

**Roadmap** — A buyer could ask an assistant to reserve two packets of Maggi. The shopkeeper would hear the request in Kannada and confirm it by voice before stock changes. The current connector can surface booking links but cannot place a pickup order.

## Development

The [FastAPI app](app/main.py) runs on Python 3.12 with SQLite and a [plain HTML and JavaScript client](static/). The client queues entries during connection drops. Voice recognition may still require connectivity.

- [Language rules](app/lang.py) and the [parser](app/parse.py) turn speech into commands and match products against the shop’s catalogue.
- [Database](app/db.py), [insights](app/insights.py), [stock health](app/stockhealth.py) and [GST](app/gst.py) handle records and calculations.
- [Storefront](app/storefront.py) and [MCP tools](app/agent.py) expose buyer-facing information. Costs, margins, exact stock counts and customer details stay private.

### Optional configuration

| Variable | Purpose |
| --- | --- |
| `SARVAM_API_KEY` | Enable Sarvam speech recognition and spoken replies. Without it, Picoq uses browser speech services. |
| `ANTHROPIC_API_KEY` | Enable bill photo reading and Claude interpretation when built-in rules miss a command. The app still looks up prices and calculates totals. |
| `PICOQ_MODEL` | Override the Claude model selected in [Docker Compose](docker-compose.yml). |

For a public deployment, point a separate hostname at the app and set `PICOQ_PUBLIC_URL` to its HTTPS origin. That hostname serves the storefront and connector while blocking owner screens and private API routes. Keep the owner hostname access-controlled. Set `PICOQ_SHOP_NAME`, `PICOQ_SHOP_LAT` and `PICOQ_SHOP_LNG` in the server environment to customize the listing. Add these variables to the service environment if deploying with Compose.

### Run the tests

From the repository root in a Python 3.12 virtual environment, run

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```
