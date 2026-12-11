# Hackathon completion checklist

Deadline: 15 December 2026, 23:59 UTC (16 December, 05:29 IST).
Track: Analytics, Data & Media. https://superteam.fun/earn/listing/long-tail-analytics-data-and-media-with-coingecko-data/

## First: private validation
1. Extract alongside the v0.4.0 folder. Run OPEN_PREVIOUS_LIVE_AUDIT.bat; accept the detected absolute path by pressing Enter, or supply the full path to the earlier live audits.json. No key needed. Check MU's evidence at $1,000 and $100,000, navigation, and daily/hourly chart. Keep results local. Do not upload private_results.
2. Optional fresh test: RUN_HACKATHON_LIVE.bat, using the key locally only. Do not record the prompt or key.

## Publish safely after review
1. Confirm eligibility to enter and accept a prize, including any outside-work permission applicable to government employment. Confirm CoinGecko permits the intended public display of real results before publishing any live examples.
2. On GitHub, create a new public repository (e.g. solana-market-reality-auditor). Do not upload the existing private project. Upload the contents of this CLEAN package as files at the root, including README.md, .env.example, index.html, Python sources, dashboard.html and screenshots. Do not upload your working folder after a live run unless you have carefully excluded all private_results and keys. GitHub web uploads do not apply .gitignore automatically.
3. In the repository Settings > Pages, choose Deploy from a branch, main, /(root). Once GitHub publishes the URL, open it and test all filters. The public index is a functional synthetic-data demonstration; it is not a hosted live API service. The repository contains the actual live collector. Confirm with organizers whether this demo plus a permissible live recording meets the live/demo requirement; do not claim a public live API is available.
4. Record a video up to 3 minutes, public or unlisted viewable by link. Show the actual working software. Show real data only where permitted. No credential or personal/private project content.
5. Submit the actual GitHub URL, GitHub Pages URL, video URL and concise description on the competition listing. Do not invent URLs or claim live hosting that is not running.

## Suggested narration (adapt to actual screen recording)
0:00–0:25: A displayed token price is not the same as dependable market evidence. Our read-only Solana auditor measures how a price signal changes with the underlying pools.
0:25–1:00: Show discovery groups and the comparison table; distinguish synthetic public demonstration from the locally authenticated live run. Explain CoinGecko's pool, trade and OHLCV endpoints and the Solana mint-based evidence checks.
1:00–1:45: Select a market. Change the minimum reserve filter, compare raw and exact-USDC spreads, and inspect the pool creating the extreme. Show retained reserves. This is an evidence sensitivity analysis, not executable depth.
1:45–2:25: Show daily/hourly closes and wick flags. Discuss the fivefold threshold and missing intervals; the flags are investigation leads, not conclusions about manipulation.
2:25–2:50: Show transaction corroboration and local reproducibility. Explain the read-only approach, data limits and key privacy.
2:50–3:00: Show the repository and setup instructions. End with the core question: does a market signal survive stricter evidence filters?
