# Solana Market Reality Auditor

**Long Tail hackathon · Analytics, Data & Media · v0.5.1**

A read-only research application that asks whether apparent token-price differences survive progressively stricter market-evidence filters. It combines CoinGecko's Solana pool data with independent transaction corroboration and flags extreme historical price wicks for investigation. It is not a trading bot, investment recommendation or token safety rating.

## Try the application

- Public offline demo: open `index.html` in a browser. The five synthetic markets are explicitly marked as invented; the interactive analysis is real, but its sample inputs are not market observations. No key, network request or wallet is needed.
- Live research: install Python 3.10+ (standard library only), extract the repository, then double-click `RUN_HACKATHON_LIVE.bat` on Windows or run `python competition.py --live --limit 8` in the repository. Enter your own authorized CoinGecko Pro/Analyst key in the hidden prompt, or supply `COINGECKO_API_KEY` as a process environment variable. `.env.example` documents variables; it is not loaded automatically. The tool saves a private interactive HTML report and evidence files in `private_results/competition_*`. Open `competition.html` in that directory. No Jupiter key needed for this batch workflow.
- Offline live-data replay: `python competition.py --replay` or `OPEN_PREVIOUS_LIVE_AUDIT.bat`. Select the previously saved v0.3.0/v0.4.0 `audits.json` or the containing folder; the launcher searches sibling version folders first. The original observations and timestamps are retained, no API requests are made, and the original file is not modified. The replay rejects synthetic fixtures.
- Tests: `python -m unittest -v`. Generate the synthetic public demo again: `python competition.py --demo --no-browser`.

## How CoinGecko API is used

CoinGecko is the primary data source, not an optional price widget. The engine calls its Pro REST endpoint with the `x-cg-pro-api-key` header. It uses `/onchain/pools/megafilter` for stratified Solana discovery, `/onchain/networks/solana/tokens/{mint}/pools` for pool observations, `/onchain/networks/solana/pools/{address}/trades` for trade samples, and `/onchain/networks/solana/pools/{address}/ohlcv/{day|hour}` for completed daily and hourly candles. All requests are bounded. The live run of eight candidates uses up to 35 CoinGecko calls, with collection stopped on authentication/access or rate-limit errors. No paid fallback. See [CoinGecko API docs](https://docs.coingecko.com/reference/pools-megafilter).

## How Solana is used

Tokens are identified by Solana mint, not symbols. A separate comparison matches the canonical Solana USDC mint exactly. The engine queries finalized `getTransaction` on public Solana RPC providers to corroborate successful execution and mint presence in a bounded trade sample. That is not verification of the exact trade amount, swap venue, or issuer authenticity. No signing, wallet or broadcasts. See [Solana RPC documentation](https://solana.com/docs/rpc/http/gettransaction).

## What the application does

- Compare bounded token samples from new, established and thin-reserve pools.
- Vary minimum reported reserves across $0, $1,000, $10,000 and $100,000 and compare all eligible pools with canonical USDC pairs. The raw spread is `(max price / min price − 1) × 100`; at least two distinct priced pools with positive reserves are needed. Conflicting duplicates are excluded. Reported reserves are not executable depth.
- Inspect raw and filtered extreme-price pools and the retained share of reported eligible reserves.
- Inspect completed daily/hourly closes, with gaps kept explicit. A wick flag means high / max(open,close) >= 5 or min(open,close) / low >= 5. Daily and hourly flags can overlap; flags do not establish manipulation or data errors. Historical price/volume is not historical liquidity or survival.
- Review original candle and transaction evidence; export detailed CSV/JSON using the accompanying local `report.html`. Missing evidence is not zero. No guaranteed executable exit or profitability is claimed.

## Screenshots (synthetic demonstration only)

![Interactive market comparison](screenshots/01-overview.png)

![Evidence audit and reserve filter](screenshots/02-evidence.png)

## What was built from 1 December 2026 onward

The existing private DeFi Intelligence Centre predates the hackathon. This separate Solana-specific project was developed during the hackathon window: Solana/CoinGecko collection, stratified token discovery, RPC corroboration, price-spread sensitivity, canonical USDC comparison, completed-interval history, extreme-wick screening, offline replay and the interactive competition interface. The private DeFi Intelligence Centre, its database and prior research archives are not included. The analytical engine was validated locally on genuine market observations before the competition UI was added. See `DEVELOPMENT_HISTORY.md` for version history, including limitations. The owner verified v0.5.0 live-data replay and its threshold controls and individual audit by screenshot. v0.5.1 refines presentation, adds persistent navigation, UTC chart labels and flagged-candle markers, and removes duplicate replay annotations. Its 61 offline tests and synthetic browser checks passed; live-data replay of the redesigned edition remains to be validated by the owner.

## Privacy and publication

`index.html` contains synthetic data only. No real API key is included. Never put keys into frontend JavaScript, URLs, screenshots, GitHub or public repositories. Never upload `private_results`, raw API responses or private audit JSON to GitHub. Git ignore is a secondary safeguard, not a substitute for reviewing staged files. Keep live data and screenshots private unless their publication is permitted by the API terms. The public demo does not call CoinGecko; the local live application does. Complimentary hackathon access ends 31 December 2026. No automatic subscription or paid service is configured.

## Submission status

The source and interactive demo are prepared for publication, not published. The project owner must validate the real-data replay, confirm eligibility and permission for public data use, publish the repository and Pages demo, record a <=3-minute video, and submit the actual links to Superteam Earn. See `SUBMISSION_GUIDE.md`.
