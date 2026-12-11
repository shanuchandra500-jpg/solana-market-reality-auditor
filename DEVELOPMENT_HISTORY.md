# Solana Market Reality Auditor — v0.3.0
Standalone hackathon prototype; independent of the existing private DeFi Intelligence Centre. No wallet, signing, swap construction, transaction submission, paid dependencies, or Docker. Python 3.10+ standard library.

## Windows
1. Extract the ZIP. Run `OPEN_DEMO.bat` for a clearly labelled synthetic report. No internet or keys needed.
2. Once your complimentary CoinGecko Analyst key arrives, run `RUN_LIVE_AUDIT.bat`. The key is entered using a hidden prompt; do not send it to anyone. Optionally enter a Jupiter API key (or press Enter to skip).
3. Enter a Solana token mint address or press Enter for a bounded Megafilter discovery sample, then choose a candidate. Results open in your browser and are stored under `private_results/`.
4. `RUN_TESTS.bat` runs offline unit tests.

CoinGecko Pro API is the primary source. Live endpoint access is not yet verified. The project reads the first page of top pools, corrects base/quote orientation by mint, deduplicates pool addresses, calculates a reserve-weighted median reference, and compares prices and reserve concentration. Up to three recent trades per each of three largest observed pools are corroborated via Solana RPC, which confirms successful transactions and mint presence, not exact swap details. Optional Jupiter v2 quote-only requests omit taker and use 10/100/1000 USD reference positions. The quoted USDC is not guaranteed settlement, assumes USDC near $1 and excludes unverified network costs. Reserves are not executable liquidity. No historical survival claim or real profit calculation is implemented. Missing data is not zero. All live snapshots are sequential and bounded.

## Evidence and privacy
The raw provider responses, URL, request time and response digest are local private evidence (not an independent authenticity proof). Keys are not written by the program or sent in URLs. The source tree ignores private results and common secret files. Before publishing, verify licensing, attribution and redistribution permissions; never commit live data archives, keys or the existing private project. This is a prototype, not a submission-ready deployed product. The included sample report is entirely synthetic. No automated submission or registration is performed.

## Sources
- https://docs.coingecko.com/reference/top-pools-contract-address
- https://docs.coingecko.com/reference/pools-megafilter
- https://docs.coingecko.com/reference/pool-trades-contract-address
- https://solana.com/developers/docs/rpc/http/gettransaction
- https://solana.com/developers/docs/rpc/http/gettokensupply
- https://developers.jup.ag/docs/api-reference/swap/order

## Next milestones
Live API validation, real market case study, repeated snapshots, historical OHLCV comparison, interactive interface, publishable code and three-minute demo. Determine hackathon and outside-work/prize eligibility before entry. Free CoinGecko API access expires 31 December 2026. No paid fallback is configured.

## v0.2.0 — comparative market audit (9 December 2026)
The v0.1.0 single-token workflow remains available. Authentication, discovery, one pool snapshot and partial RPC corroboration were demonstrated on the user's laptop on 9 December. The new batch functionality has only been tested offline.

- `TEST_BATCH_5.bat`: first live test, up to five unique base-token mints from a single discovery page. Enter the same Analyst key via hidden prompt. No Jupiter key needed.
- `RUN_BATCH_20.bat`: up to 20 unique candidates, subject to availability; run only after reviewing the five-token test.
- `OPEN_BATCH_DEMO.bat`: offline synthetic comparison with search, status filter, sortable columns, token-detail pages and CSV/JSON exports.
- `RUN_LIVE_AUDIT.bat`: original single-token audit, including optional Jupiter quote-only feature.
- `RUN_TESTS.bat`: all 27 offline tests.

Each batch candidate samples one page of pools; the largest sampled pool provides up to two recent indexed trades and up to seven completed UTC daily OHLCV candles. A finalized transaction lookup checks successful execution and mint presence, not exact amount or swap. PublicNode provides a second read-only RPC endpoint if the primary does not return a result. Each endpoint is disabled for the rest of the run on HTTP 403/429; CoinGecko collection stops on 401/403/429. No rate-limit circumvention. The historical response must include matching token metadata; incomplete or missing candles are not imputed. This is historical trading activity, not historical liquidity or survival analysis. Symbol collisions are only flagged among sampled distinct mints with included metadata. Token labels do not prove issuer affiliation. The batch uses at most 61 CoinGecko requests and 80 RPC attempts for 20 candidates; no automatic retries beyond the two documented RPC providers. Results are written under `private_results/batch_...`. Do not publish or share live raw data unless permitted by the license. The HTML report is local, not a hosted app. No new paid services or dependencies.

Additional docs: https://docs.coingecko.com/reference/pool-ohlcv-contract-address ; https://solana.com/developers/docs/rpc ; https://solana.publicnode.com/ .

## v0.3.0 — stratified comparison (10 December 2026)
The user's v0.2.0 five-token batch returned five priced single-pool samples, zero completed daily candles and five matches across ten trade samples. The cause of absent daily candles was not established. The new module is separate from the preserved v0.1.0 and v0.2.0 launchers.

- Run `TEST_DIVERSE_8.bat` first. Use the same Analyst API key via hidden local prompt.
- `RUN_DIVERSE_20.bat` expands the sample after validating the first test.
- `OPEN_DIVERSE_DEMO.bat` produces a synthetic comparison offline.
- `RUN_TESTS.bat` runs all 40 offline tests.

Discovery requests one Megafilter page for each of three strata: new pools (<=24 hours), established pools (>=168 hours), thin-reserve pools (24+ hours and reported $1,000–$5,000 reserve). Each uses a $10M FDV cap; the labels are discovery criteria, not token age, risk or issuer verification. The sampler rotates across strata with established pools prioritized (including candidates observed in multiple distinct discovery pools), deduplicates mints and may return fewer than the requested number. Multi-pool coverage is not guaranteed. One token-pool page, two indexed trade samples, seven completed daily intervals and 24 completed hourly intervals are requested per selected mint. OHLCV uses explicit base/quote selection and verifies returned metadata. Empty responses, invalid/out-of-window candles and errors are separate states; no gaps are filled. Reserves are not executable depth, and historical prices/volumes do not establish historical liquidity or survival. Two public Solana RPC providers are unchanged; no bypass of restrictions. No Jupiter integration in batch mode; the earlier single-token workflow still exists. Up to 35 CoinGecko calls and 32 RPC attempts for eight candidates (83 and 80 respectively for 20); no live credentials are included.

Output: `private_results/diverse_.../report.html`, token evidence pages, `summary.csv`, `audits.json`, `private_evidence.json`, and `diagnostic_counts.json`. The diagnostic contains counts and error labels, not token addresses or raw API responses. Share only diagnostic counts and appropriate screenshots if permitted by the API terms; keep credentials and restricted data private. Browser dashboard uses local filtering/sorting and responsive CSS. Live testing of the new discovery filters and OHLCV requests remains pending. No hosted deployment yet. The synthetic demo is not genuine market evidence.

Official references: https://docs.coingecko.com/reference/pools-megafilter and https://docs.coingecko.com/reference/pool-ohlcv-contract-address .

## v0.4.0 — market evidence reliability (10 December 2026)
The v0.3.0 live test on the user's laptop returned eight priced tokens, four multi-pool samples, four tokens with hourly history and nine RPC matches. The new analysis layer preserves the original collection code, source observations and earlier launchers. It is not a live trading or price execution system.

**First run:** extract to a new folder next to the v0.3.0 folder. Run `REANALYSE_PREVIOUS_AUDIT.bat`. If the program finds a previous live audit in the sibling folder, confirm the displayed path by pressing Enter. Otherwise paste the path to the earlier live `audits.json` or its containing folder. A synthetic audit is explicitly rejected by the replay launcher. This uses no network requests and needs no API key. The original archive is not modified. New results appear under `private_results/reliability_...`; the dashboard is marked OFFLINE REPLAY, and the original observation timestamps are retained. Raw provider evidence remains in its original folder.

- `TEST_RELIABILITY_8.bat`: optional fresh bounded live collection using the existing Analyst key, entered privately.
- `OPEN_RELIABILITY_DEMO.bat`: offline synthetic demonstration. The included `synthetic_reliability_demo/report.html` can also be opened directly.
- `RUN_TESTS.bat`: 54 offline tests (40 inherited, 14 new).

### Methodology
- Raw spread: `(max price / min price - 1) × 100` across distinct pools with positive reported reserves and prices. Missing reserve/price observations are excluded; fewer than two eligible pools yields unknown, not zero spread. Duplicate identical observations count once; conflicting duplicate pool addresses are excluded in the reliability layer.
- Reserve sensitivity: repeat at $0, $1,000, $10,000 and $100,000 total reported pool reserve thresholds. These are heuristic diagnostic filters, not liquidity or execution guarantees. Report counts and retained share of eligible sample reserves. No reserve is inferred from market capitalization.
- Comparable counterasset: use the exact Solana USDC mint (not a token symbol) for a separate set of comparisons. USD prices are still CoinGecko indexed observations; the filter neither validates the price nor ensures executable depth.
- Historical anomaly screen: flag valid candles with high / max(open, close) >= 5 or min(open, close) / low >= 5. Preserve all original candles. This heuristic detects extreme wicks, not all anomalies; it does not diagnose data errors, manipulation or actual trades. Daily and hourly flags can overlap. Missing candle coverage remains explicit.
- Evidence conclusions are rule-based descriptions of available observations, not risk ratings, financial advice or safety/issuer verification. The report displays extreme pools with prices, reserves, volume, mint and address for follow-up. Original transaction corroboration remains limited to successful transaction and mint presence.
- Results: local HTML, original `summary.csv`, new `reliability_summary.csv`, enriched `audits.json`, and counts-only `diagnostic_counts.json`. Never publish keys or unlicensed data. For troubleshooting, share only the new diagnostic counts and permissible screenshots, not the whole archive.

The bundled example uses invented fixtures to illustrate a thin-pool price extreme and an abnormal wick; it does not contain the user's actual MU observations. The new layer has passed local unit tests and report generation; actual v0.3.0 file replay on the user's computer remains pending. Chromium rendered-HTML checks passed for search, sorting, mobile dashboard width and detail heading. Local file navigation was blocked in the build environment and remains to be tested on Windows. The optional Jupiter feature is unchanged in the original single-token workflow and is not part of batch or replay. No deployment or GitHub publication has occurred.


## v0.5.1 — 11 December 2026

Presentation-only refinement of v0.5.0: compact research workspace, persistent section navigation, navy/slate visual identity, denser table layout, UTC chart labels and markers for flagged candles, separate reserve and USDC extreme-price labels. Replay metadata is deduplicated in the competition wrapper. The four underlying collection and analytical Python modules remain byte-identical. 61 offline unit tests passed, including all 59 inherited tests. Synthetic browser checks passed; owner validation on the local Windows live replay is pending. No new API requests were made. The private original application was not modified.
