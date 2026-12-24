# Deal Hunter: Progress Record

## Agreed architecture (2026-12-21)
Python 3.13 + PySide6 (interface) + SQLite (database, one local file). Retailer
integrations are independent plug-ins in `dealhunter/retailers/`. Runs locally, $0.
Working method: Claude builds and tests each phase in its cloud environment and hands
over a ZIP with `Start Deal Hunter.bat`; the user tests the whole phase on Windows before
the next phase starts.

## Phase 1: Foundation: BUILT, waiting for the user's test on Windows
- [x] Project structure, launcher (`Start Deal Hunter.bat`), error log
- [x] Launcher downloads EVERYTHING automatically (uv → Python 3.13 → libraries) into the
      app folder; no manual Python install; falls back to an installed Python if downloads are blocked
- [x] Real Windows installer `DealHunter-Setup-<version>.exe` (built on Linux with NSIS): bundles
      Python 3.13 + libraries + app, Start menu/desktop shortcuts, uninstaller, no admin rights,
      nothing downloaded at install; `Deal Hunter.exe` starter shows startup errors in a message box
- [x] Automatic updates from GitHub Releases: background check (start + every 24 h), download,
      SHA-256 verification, "Restart now / Later" bar, silent install on close, relaunch;
      Settings → Updates (on/off, check now). GitHub Actions builds + publishes each tagged version
      (see RELEASING.md). Needs: the GitHub repository + UPDATE_REPO set in dealhunter/__init__.py
- [x] Data stored in %LOCALAPPDATA%\DealHunter\data (survives updates/reinstalls)
- [x] Slimmer download: PySide6-Essentials instead of full PySide6 (about 350 MB instead of 850 MB installed)
- [x] Database with automatic upgrades (versioned migrations)
- [x] Data models: search profiles, products, price observations, settings
- [x] Universal units: weight, volume, data storage, many count types, custom units
- [x] Package-size reader ("24 x 5.5 oz", "12 pack 12 fl oz", "2TB", "6 rolls"…)
- [x] Discount math, total cost (shipping, coupons), price-history statistics
- [x] Inflated "was" price detection (above any seen price / raised before sale)
- [x] Deal score 0–100 with plain-language reasons and history caps
- [x] Dashboard: sortable columns, discount presets (10–90% and custom), max price,
      min score, retailer, condition, free shipping, at-historical-low, text search,
      profile filter, score explanation panel, open link, record price, history
- [x] Search profiles: create, edit, duplicate, delete, activate/deactivate
- [x] Manual product entry, record new prices, price history view/clean-up
- [x] Settings: currency, display units, custom units, retailer status, sample data
- [x] Sample data clearly labelled SAMPLE, made-up stores, example.com links, removable
- [x] 53 automatic tests (all passing in the build environment)

Verified in the build environment (Linux, off-screen): all tests pass; the app starts;
every screen was rendered and checked by screenshot; adding products and profiles works.
The automatic download flow (uv → Python 3.13 → PySide6-Essentials) was tested with the Linux
version of uv; the app ran from that environment and all tests passed.
**Not yet verified:** running on Windows: the installer, `Deal Hunter.exe` and `Start Deal Hunter.bat`
(no Windows machine in the build environment; a Wine emulation attempt crashed). The installer is
unsigned, so Windows SmartScreen shows "Windows protected your PC" (More info → Run anyway).

## Version 0.2.0: design overhaul + profile fix (2026-12-23)
- [x] Bug: deals of inactive profiles still showed (Deals defaulted to "All products").
      Now defaults to active profiles; hidden count + "Show all"; 3 new tests.
- [x] Design system (`ui/theme.py`): WCAG AA contrast checked in light and dark, one accent
      color, 8 px grid, Windows light/dark following; own line icons (`ui/icons.py`).
- [x] Reusable components (`ui/widgets.py`): cards, toggle switch, chips, empty states,
      banners, toasts with Undo, collapsible sections, flow layout, table cell painters.
- [x] Sidebar navigation; Deals page with summary cards, progressive filters, master-detail
      panel; profile cards; products list with search; settings that save automatically.
- [x] Price chart in history; inline form validation; live size detection; remembered layout.
- [x] Checked with off-screen screenshots in light, dark and at 1100×680.

## Phase 2: First retailer integration: not started
- [ ] Choose the first retailer (candidates: Best Buy Products API, eBay Browse API, Kroger API)
- [ ] User signs up for the free developer key; key stored in Windows Credential Manager
- [ ] Retailer plug-in + "Search now" screen; real links; source labelled "Retrieved from …"
- [ ] Download product images

## Phase 3: Automation: not started
- [ ] Scheduled searches per profile (interval already saved in each profile)
- [ ] Automatic price monitoring (builds history automatically)
- [ ] Windows notifications with clickable link (thresholds already saved in profiles)
- [ ] Run minimized in the system tray
- [ ] Watchlist (products, brands, keywords; target prices; new lows)

## Phase 4: Expansion: not started
- [ ] More retailers; better scoring; more filters (price-history chart done in 0.2.0)

## Phase 5: Additional features: not started
- [ ] Inventory module (optional, setting placeholder exists)
- [ ] Optional: code-signing certificate to remove the SmartScreen warning (paid, ~$100+/year)

## Retailer integration status
| Retailer | Status | Access method |
|---|---|---|
| Manual entry (any store) | ✅ Works | You type it in |
| (none yet) | | |

## Known limitations
- Phase 1 has no internet searching; prices are typed in or SAMPLE.
- Unit-price comparisons use products in the same category with the same kind of unit.
- Image column shows local picture files only (web images come with Phase 2).
- Changing the currency symbol fully applies to price boxes after restarting the app.

## Version 0.2.1 (2026-12-24)
- Fixed a crash when saving a profile opened by clicking its card (the card was removed while Qt was still handling its click).
- Edit profile window: discount is now a dropdown; options stack so nothing is cut off; dialogs widen themselves if content needs it.
- New `profile_wants` / `why_not_a_deal` / `profile_report` in the deal engine explain near misses on profile cards and in the Deals note.
- Body text raised to 10.5 pt (14 px, the Windows standard).
- First release published by pushing to the `release` branch.

## Version 0.3.0 (2026-12-24): Phase 2 begins
- "Search for deals": `services/searcher.py` (network in a background thread, saving on the main thread),
  `ui/search_ui.py` (progress, Cancel, Open in browser dialog), `services/store_links.py` (browser links only).
- First real source: `retailers/slickdeals.py`, tested against the live feed (229 offers for the example
  profiles in 32 s). Slickdeals' robots.txt asks apps not to use its search feed; the owner decided on
  2026-12-24 to use it anyway. It identifies itself honestly, waits 3 s between requests, and stops when refused.
- `retailers/http.py`: honest User-Agent, robots.txt check (on by default), blocks are reported, never bypassed.
- Known limits: Slickdeals gives no "was" prices, so discounts show "Unknown" until history builds up;
  "similar products" comparisons are by unit kind, not product type.
- Outstanding: eBay and Best Buy official APIs (need free keys); automatic searches on a schedule (Phase 3).

## Version 0.3.1 (2026-12-24)
- Slickdeals deal pages (allowed by its robots.txt) give `expired`, `finalPrice`, `listPrice`, votes, brand,
  category and publish date. The searcher opens them only for offers a profile wants (up to 150 per search,
  1 per second), drops ended/60-day-old deals and deletes saved ones that ended. Live test: 217 offers,
  11 ended dropped, 17 deals with list prices, about 3 minutes.
- Size reader: a size must start a word and the unit must end it ("G8", "27G41WB" are not sizes).
