# Finding real deals without API keys

Researched 2026-12-24. Nothing here is "working" until it has run against the real site.

## Ranked: what to build

| # | Method | What it gives | Allowed? | Reliability | Work |
|---|---|---|---|---|---|
| 1 | **Deal-site feeds**: Slickdeals (done), **DealNews** RSS | Deals from every store, posted or edited by people | DealNews publishes its feeds for use (asks for credit; no use in public browser extensions) | Good | Small |
| 2 | **camelcamelcamel** "Popular" / "Top price drops" RSS | Amazon price drops measured against Camel's own price history: **real discounts** | Public RSS links on the site; check robots.txt and terms when building | Good, Amazon only | Small |
| 3 | **Open storefront feeds**: Shopify `/products.json`, WooCommerce `/wp-json/wc/store/v1/products` | Price and "compare at" (was) price for every product of a shop | Public by design (Shopify serves it by default; Woo's Store API is public); some shops turn it off | Good where on | Medium (you pick the shops) |
| 4 | **Watch a product by link** (read the page's schema.org price label) | Exact price, list price, stock for that one product, rechecked over time | Fine where robots.txt allows; big stores often block apps | Mixed | Medium |
| 5 | **Built-in browser reader**: you browse Target/Walmart/Amazon inside Deal Hunter; it reads the price label on pages **you** open and keeps the history | Works on big stores, because it's really you browsing | Same idea as Keepa/Honey browser extensions. Stores' terms may still object | Good | Large; installer grows by about 100+ MB |
| 6 | **Your own inbox**: read store promo emails you already get (IMAP) | Coupons and sales sent to you | Your own email: fine | Messy to read reliably | Large |

## Ruled out (checked)

- **Automated browsers (Playwright etc.) on Target, Walmart, Amazon**: these stores use Akamai, HUMAN (PerimeterX) or DataDome bot defenses. Getting through means disguising the app and solving or avoiding challenges, which breaks the project rule against bypassing security. Even scraping vendors report needing paid proxies and hours of fixes every month.
- **Reddit deal subreddits**: Reddit ended RSS feeds on 2026-11-13; the free API needs approval.
- **Google search for apps**: Custom Search JSON API is closed to new customers and ends 2027-01-01.
- **Paid scraping services** (Apify actors, Bright Data, SerpApi…): not free, and they scrape the same stores.
- **Old open datasets** (Common Crawl and others): prices are months old, useless for deals.

## Legal note (not legal advice)

US courts have been friendlier to reading **public, logged-out** pages (hiQ v. LinkedIn on hacking law;
Meta v. Bright Data, 2024, on contract terms), but a site's terms, copyright and bot defenses still matter.
Deal Hunter keeps to: honest identity, slow pace, robots.txt respected unless the owner decides otherwise
for a site, never logging in, never getting around a block.

## Recommended plan

1. DealNews feed: more deals, edited, many stores. 2. camelcamelcamel drops: real Amazon discounts.
3. Shopify/Woo store list: real "was" prices from shops you like. 4. Watch-by-link. 5. Built-in browser reader (bigger build).

## Sources

- DealNews RSS: https://www.dealnews.com/rss.html , https://dealnews.com/pages/rss.html
- camelcamelcamel: https://www.camelcamelcamel.com/popular , https://camelcamelcamel.com/features
- Shopify product JSON: https://shopify.dev/docs/api/ajax/reference/product ,
  https://community.shopify.com/t/product-json-endpoints-missing-data-on-compare-at-price-field/256365
- WooCommerce Store API: https://developer.woocommerce.com/docs/apis/store-api/resources-endpoints/products/
- schema.org adoption: https://topcited.ai/blog/ecommerce-schema , https://ppc.land/json-ld/
- Bot defenses: https://scrapeops.io/websites/walmart/ , https://scrapewise.ai/blogs/playwright-stealth-2026 ,
  https://www.joinmassive.com/blog/2026-anti-bot-playbook
- Retailer robots.txt studies: https://ppc.land/amazon-blocks-20-of-24-ai-agents-by-name-the-most-of-79-top-us-retailers/ ,
  https://www.sneeze.it/blog/amazon-locks-out-ai-agents-but-not-googlebot
- Browser-extension trackers: https://www.ghacks.net/2018/03/20/keepa-amazon-price-history-and-tracking/ ,
  https://palant.de/2021/08/02/data-exfiltration-in-keepa-price-tracker/
- Qt page reading: https://doc.qt.io/QT-6/qwebenginepage.html
- Reddit RSS end: https://bavior.com/blog/reddit-rss-feed , https://upscrape.com/blogs/reddit-rss-feed-ending
- Google Custom Search end: https://developers.google.com/custom-search/v1/overview , https://brave.com/learn/google-api-shutdown/
- Legal: https://truescrape.com/blog/is-web-scraping-legal , https://scrapingapi.ai/blog/legal-battles-that-changed-web-scraping
- Email deal parsing: https://nive927.github.io/projects/2025-04-13-promo-miner/index.html
