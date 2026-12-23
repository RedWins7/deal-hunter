# Deal Hunter

**⬇ Download:** https://github.com/RedWins7/deal-hunter/releases/latest
(click **DealHunter-Setup-….exe** under "Assets")

A free Windows app that helps you find genuinely good deals on **any** kind of product,
and tells you when a "discount" is real and when it's an inflated "was" price.

Version: **0.1.2 (Phase 1: Foundation)**. See CHANGELOG.md for what's new. In Phase 1, prices come from what **you type in**
or from clearly marked **SAMPLE** data. Automatic searching of real stores starts in Phase 2.

---

## Installing

1. Go to **https://github.com/RedWins7/deal-hunter/releases/latest**, download the newest
   **`DealHunter-Setup-<version>.exe`**, open your **Downloads** folder and double-click it.
2. Windows will probably show a blue box saying **"Windows protected your PC"**. Click
   **More info**, then **Run anyway**. This happens with any new program that hasn't paid for a
   Microsoft "code signing" certificate (they cost hundreds of dollars a year). It doesn't mean
   something is wrong.
3. Click **Next → Install → Finish**. Deal Hunter starts, and you'll have a **Deal Hunter** icon on
   your desktop and in the Start menu.

Good to know:
- Everything the app needs (including Python) is inside the installer. Nothing else is downloaded,
  and no administrator rights are needed.
- The app is installed in `%LOCALAPPDATA%\Programs\Deal Hunter`.
- **Your data** (deals, profiles, settings) is kept separately in `%LOCALAPPDATA%\DealHunter\data`,
  so installing a newer version never erases it. To update, run the new installer.
- **To uninstall:** Windows Settings → Apps → Deal Hunter → Uninstall, or Start menu → Deal Hunter →
  Uninstall Deal Hunter. Your data folder is kept unless you delete it yourself.
- **Updates are automatic.** Deal Hunter checks for a new version when it starts and once a day,
  downloads it in the background and checks it for damage. A green bar offers **Restart now**;
  otherwise it updates by itself the next time you close the app. You can switch this off, or
  check right away, in Settings → Updates.
- If Deal Hunter ever fails to start, it shows the error in a message box. Please send that to your developer.

### For developers: running from the source folder
Double-click `Start Deal Hunter.bat` in the source folder. It downloads Python and the libraries into
that folder. To build the installer (on Linux): `installer/build_installer.sh`.

---

## Using Deal Hunter

The app has four tabs.

### 🔥 Deals
Every product with its **deal score**, sorted best first. Click any column heading to sort
(price, discount, unit price, score, date discovered…).

- **Profile**: show only products that match one of your search profiles.
- **Discount**: 10 / 25 / 50 / 70 / **90% or more**, or **Custom…** for any percentage.
  - *checked against history* (recommended) compares with the price Deal Hunter has actually seen.
  - *as the store advertises* uses the store's own "was" price.
- **Max price**: show everything under a dollar amount, whatever the discount.
- **Click a row** to see, in plain words, *why* it got its score. **Double-click** to see its price history.

| Column | Meaning |
|---|---|
| You pay | Price + shipping − coupons |
| 'Was' price | What the store says it used to cost. **⚠** = looks inflated (hover for why) |
| Discount | The store's advertised discount |
| Real discount | Discount compared with the **usual** price Deal Hunter has seen |
| Unit price | Cost per lb, per fl oz, per TB, per roll… (n/a when sizes can't be compared) |
| Lowest seen | Lowest recorded price. **★ now** = it's at that low right now |
| Source | Manual entry, or **SAMPLE** (made-up prices for practice) |

### 🎯 Search Profiles
A profile describes what you want and what counts as a deal: keywords, categories, brands,
stores, minimum discount, maximum price, maximum unit price, minimum score, conditions, shipping,
notifications and how often to check. Make as many as you like: cat food, monitors, detergent,
shoes… Use **New, Edit, Duplicate, Activate/Deactivate, Delete**.

### 📦 My Products
Add products from any store by hand. **Detect size** reads sizes like "24 x 5.5 oz" or "2TB".
Each time you see a new price, click **Record new price**. The more price checks, the better
Deal Hunter can tell a real deal from a fake one.

### ⚙ Settings
Currency, which units to show prices in, **custom units** (e.g. "scoop"), the retailer list,
loading/removing **sample data**, and where your data is saved.

---

## How the deal score works (0–100)

| Part | Weight |
|---|---|
| Real discount vs. usual price | 35 |
| Unit price vs. similar products (same category) | 20 |
| Near the lowest price seen | 15 |
| Store's claimed discount (counts much less if it looks inflated) | 15 |
| Shipping & coupons | 10 |
| Availability | 5 |

Parts that can't be worked out yet are left out. Without price history the score is
capped at **75**, with only a little history at **90**, and out-of-stock items at **40**.
So a genuine low price beats a big but fake "was" price.

A "was" price is flagged **⚠ inflated** when it's higher than any price Deal Hunter has seen,
or when the price was raised shortly before the "sale".

---

## Your data

Everything is stored on your computer in `%LOCALAPPDATA%\DealHunter\data\deal_hunter.db`
(Settings → "Open data folder" takes you there).
To back up, copy that file. Nothing is sent anywhere.
If something goes wrong, details are written to the `logs` folder next to it.

## Project layout (for developers)

```
main.py                     starts the app
dealhunter/core/            price math, units, size reading, scoring (no screens)
dealhunter/data/            the database
dealhunter/retailers/       one file per retailer (independent plug-ins)
dealhunter/services/        the deal engine and sample data
dealhunter/ui/              the screens
tests/                      automatic tests
PROGRESS.md                 what's done and what's next
```
