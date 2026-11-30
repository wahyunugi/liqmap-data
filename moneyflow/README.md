# Money Flow: 25 assets

Page: `https://wahyunugi.github.io/liqmap-data/moneyflow/` (built by the `site` workflow, same GitHub Pages site as Liqmap Chart).

Tracks where money is moving across 25 large assets: US, Europe, Japan, Hong Kong, Indonesia, India and emerging market stocks; US Treasuries, corporate and high-yield bonds; the US dollar, rupiah, euro, yen and yuan; gold, silver, oil and copper; US real estate; Bitcoin, Ethereum and stablecoins. The list is in `assets.json` and can be changed there.

## Why three measures, not one
Every trade has a buyer and a seller, so "money flowing into a market" cannot be seen directly. The page shows three things that can be measured, and each answers a different question:

| Measure | Question it answers | How it is calculated |
|---|---|---|
| Value change (USD) | How much richer or poorer are holders of this asset? | size x price change. Mostly price, not new cash. |
| Buy/sell pressure (CMF20) | Are buyers or sellers more aggressive on volume? | Chaikin Money Flow, 20 trading days, on the proxy ETF's daily candles: sum of (volume x close location) / sum of volume. Close location = ((close - low) - (high - close)) / (high - low), from -1 (closed at the low) to +1 (at the high). |
| Fund flow (USD) | How much real money entered or left funds? | Spot BTC/ETH ETFs: daily flow of all US issuers (Farside, `data/etf/`). Stablecoins: daily change in USD stablecoin supply (DefiLlama, `data/stablecoins/`). 10 other assets: one State Street SPDR ETF (`flow_etf` in `assets.json`), daily change in shares outstanding x NAV from the issuer's own history file on ssga.com. |

"Signals" on the page are three dots: price direction, CMF20 sign, fund flow sign, for the chosen period. All three green = all agree money is coming in.

## Where every number comes from
- Prices and volume: Yahoo Finance chart API, daily candles. A trading day still in progress is left out until it closes (`last_is_partial` in `data/moneyflow/meta.json`).
- Foreign indexes are converted to USD with the Yahoo exchange rate of the same day (`fx` in `assets.json`).
- Sizes, by type:
  - `anchor`: one dated market cap figure, written in `assets.json` with its source, moved with the price since that date. Size(t) = anchor in USD x price_USD(t) / price_USD(anchor date).
  - `stock`: above-ground metal x price. Gold 224,200 tonnes (World Gold Council, end Q3 2026). Silver 19.3 billion oz (Silver Institute, end 2023).
  - `coingecko`: Bitcoin and Ethereum market cap, daily.
  - `stablecoins`: total USD stablecoin supply, daily.
  - `treasury`: marketable US Treasury bills or bonds outstanding (US Treasury Fiscal Data, monthly). This is face value, not market value (long bonds with old low coupons trade well below face value), so it is shown as size only, with no value change.
- Assets with no defensible free market value figure show no value change: US Treasuries, currencies, oil, copper, corporate and high-yield bonds, REITs, Euro Stoxx 50.
- Bad ticks: a daily candle whose close is outside its own high-low range is dropped (Yahoo sometimes reports these on currencies). Dropped dates are listed in the asset's notes in `data.json`.

## Limits
- Fund flow outside crypto comes from one State Street SPDR fund per asset (SPY, FEZ, GXC, SPEM, SPTL, BIL, SPBO, JNK, GLD, XLRE), because State Street is the only big issuer found that publishes daily shares outstanding free in a file. Yahoo Finance share counts were tested on 30 Nov 2026 and rejected: months old (SPY 917.8 million shares on Yahoo vs 1,066.7 million in the issuer file for 27 Nov 2026). iShares, Vanguard and Invesco funds are not included, so these flows are a sample of each market, not the total. No SPDR fund = no fund flow (Nasdaq 100, Japan, Indonesia, India, currencies, silver, oil, copper).
- The issuer file is checked every build: shares x NAV must match total net assets; days that do not match are reported in the asset's notes.
- Anchored sizes drift: they ignore new listings, buybacks and index changes after the anchor date. Update the figures about every quarter.
- Value change rows overlap (Nasdaq 100 is inside the S&P 500; MSCI EM contains China, India and Indonesia). Do not add them. Fund flow rows are different funds and can be added; the class cards do that.
- One proxy ETF (for example SPY for the S&P 500) is a small part of all the money in that market. Its flow is a sample, not the total.

## Where the money went (complete published accounts)
The 25-asset table answers "what moved". This section answers "who bought, who sold, and how much was real money versus price". Each source is complete for what it covers; none covers everything.

| Source | Covers | How often | File |
|---|---|---|---|
| Federal Reserve, Financial Accounts of the United States (Z.1) | Every US sector that created or bought US stocks, Treasuries, money market fund shares, and bank deposits and currency. Total created = total bought, apart from the Fed's statistical discrepancy (shown on the page). For stocks, market value change is split into money in and price change. | Quarterly, about 10 weeks after the quarter | `data/moneyflow/z1/` (tables + the Fed's data dictionary); sector groups in `moneyflow/z1_groups.json` |
| US Treasury, TIC table SLT 1 | Foreign holdings of US Treasuries, agency bonds, corporate bonds and stocks, by country, with net buying (money) and valuation change (price) | Monthly, about 6 weeks after the month | `data/moneyflow/tic.csv` |
| CFTC Commitments of Traders | Net futures positions of hedge funds and asset managers in gold, silver, WTI oil, copper, euro, yen, S&P 500 e-mini and 10-year Treasury note | Weekly | `data/moneyflow/cftc.csv` |

Not included, and why:
- ICI (US fund industry association) weekly fund flows and money market fund assets: the site refuses requests from GitHub's servers (HTTP 403, tested 30 Nov 2026).
- Indonesia Stock Exchange daily foreign net buy and sell: same, HTTP 403 from GitHub's servers.
- FRED (St. Louis Fed data site): requests time out from GitHub's servers. The same Fed data comes from federalreserve.gov instead (Z.1).
- Worldwide fund flows across all countries (EPFR): paid only.
- Money that never passes through a reporting firm (private trades, deposits moved between people, most currency trading between banks) is not published anywhere.

## Files
| File | What |
|---|---|
| `assets.json` | the 25 assets, their symbols, proxy ETFs, size figures with sources |
| `collect.py` | downloads data into `data/moneyflow/` (never deletes old rows) |
| `build.py` | computes the measures, writes `_site/moneyflow/data.json` and copies `index.html` |
| `accounts.py` | downloads and summarises the Fed Z.1, TIC and CFTC data for the "Where the money went" section |
| `z1_groups.json` | which Fed Z.1 series make up each sector group (for example pension funds = private + federal + state and local) |
| `check.py` | checks the formulas on synthetic data with known answers; runs before every collect and build |
| `index.html` | the page |
| `../data/moneyflow/` | `prices/<symbol>.csv`, `etf/<TICKER>.csv` (issuer NAV and shares), `etf_meta.json`, `crypto_caps.csv`, `treasury.csv`, `meta.json`, `status.json` |

## Run
- Automatic: workflow `moneyflow` at 00:41 and 10:41 UTC (07:41 and 17:41 WIB), then `site` rebuilds the page.
- By hand: Actions -> moneyflow -> Run workflow.
- Local: `pip install -r requirements.txt openpyxl==3.1.5`, then `python moneyflow/check.py`, `python moneyflow/collect.py`, `python moneyflow/build.py`.
