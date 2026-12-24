# Where Deal Hunter can get real prices (free sources)

Researched 2026-12-24. Limits and terms change: each source is re-checked when it is built,
and nothing is called "working" until it has run against real data.

## The short version

| Rank | Source | What it gives | Cost | What you do once | Status |
|---|---|---|---|---|---|
| 1 | **Kroger Products API** | Regular **and** promo price per store: groceries, pet food, household | Free | Make a developer account, create an app | Next to build |
| 2 | **eBay Browse API** | Millions of new/used items; `originalPrice` (was) and price | Free, 5,000 calls/day | Join eBay Developers Program | Next to build |
| 3 | **Best Buy Products API** | `regularPrice`, `salePrice`, `percentSavings`, stock | Free, 50,000 calls/day | Get a key. **May need a company email** (they stopped accepting Gmail/Yahoo-type addresses in 2017) | Build if a key can be had |
| 4 | **Slickdeals** | Community-posted deals from every store, votes, list price | Free | Nothing | **Working (0.3.1)** |
| 5 | **DealNews feeds** | Editor-checked deals from many stores | Free | Nothing | Worth testing |
| 6 | **Shopify stores' `/products.json`** | Price and `compare_at_price` for any Shopify-based shop | Free | Add the stores you like | Worth building |
| 7 | **Open Prices** (Open Food Facts) | Crowdsourced grocery shelf prices, open license | Free, no key to read | Nothing | Small US coverage: a helper, not a main source |
| 8 | **UPCitemdb** | Product facts by barcode, some offers | Free, 100 requests/day, no signup | Nothing | Helper for sizes/brands |
| 9 | **CheapShark** | PC game deals across stores | Free, no key | Nothing | Only if you want a games profile |

## Not free or not available (checked)

- **Keepa** (Amazon price history): the best real-discount data for Amazon, but the API starts at about €49/month, with no free API tier.
- **Walmart Affiliate API**: approval needed, and only for advertising Walmart products.
- **Amazon official API**: needs an Amazon Associates account with sales.
- **Target, Costco**: no public API. They stay "Open in browser".
- **Woot API**: key requests are closed.
- **Reddit** (r/deals, r/buildapcsales): free tier needs approval for non-commercial use, and reports say new requests may be closed. Unclear, so skipped for now.
- **Flipp** (weekly store flyers): no public API.
- **Paid "price APIs"** (RetailerAPI, ProductSource, PricesAPI…): small free trials, then paid, and most scrape stores.

## How Deal Hunter will use them

1. **Stores' own APIs first** (Kroger, eBay, Best Buy): real regular-vs-sale prices, never expired.
2. **Deal sites second** (Slickdeals, DealNews): find deals at stores without an API (Amazon, Walmart, Target).
3. **History over time**: every search records prices, so the app learns the usual price and spots fake "was" prices.
4. **Same product, many stores**: match by barcode (UPC) when an API gives one, so the cheapest store wins.

## Sources

- Best Buy: https://bestbuyapis.github.io/api-documentation/ ,
  https://apis.io/plans/best-buy/best-buy-plans-pricing/ ,
  https://medium.com/best-buy-developers/announcing-a-change-to-best-buy-s-api-access-b09afc4bc27a
- Kroger: https://developer.kroger.com/documentation/api-products/public/products/overview ,
  https://apis.io/plans/kroger/kroger-plans-pricing/ , https://pypi.org/project/kroger-api/
- eBay: https://developers.ebay.com/api-docs/buy/browse/resources/item_summary/methods/search ,
  https://developer.ebay.com/develop/api/buy/api_call_limits
- DealNews: https://www.dealnews.com/rss.html
- Shopify: https://shopify.dev/docs/api/ajax/reference/product ,
  https://dev.to/scrapemint/every-shopify-store-ships-a-public-product-api-almost-nobody-uses-it-4m22
- Open Prices: https://openfoodfacts.github.io/open-prices , https://en.wikipedia.org/wiki/Open_Food_Facts
- UPCitemdb: https://www.upcitemdb.com/wp/docs/main/plan , https://upcitemdb.com/api
- CheapShark: https://apidocs.cheapshark.com/
- Keepa: https://revenuegeeks.com/software/keepa/api
- Walmart: https://walmart.io/apidocs/affiliates/quickstart , https://www.zinc.com/blog/walmart-api
- Woot: https://forums.woot.com/t/request-developer-api-key-ended/734283
- Reddit: https://www.socialcrawl.dev/blog/reddit-data-api-2026 , https://octolens.com/blog/reddit-api-pricing
- Flipp: https://apis.io/providers/flipp/
- Other price APIs: https://retailerapi.com/ , https://productsource.io/ , https://pricesapi.io/docs
