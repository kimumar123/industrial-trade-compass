# Industrial Trade Compass 0.0.1 — public foundation

Phone-only setup; no local installation, Ollama, or paid APIs needed. This is an early, functional static workspace and ingestion foundation, not a production SaaS. No accounts, payments, private owner controls, cold email, D1 or Worker implemented yet. No sample commercial records are shipped.

## Deploy from phone
1. Create a private repo `industrial-trade-compass` in your GitHub organization. Initialize with README or add a file to establish the default branch. Upload the **ITC_000_Foundation.zip** to repo root (do not unzip manually).
2. In GitHub web UI choose Add file > Create new file. Set name `.github/workflows/itc.yml`. Copy the complete separate `ITC_Install_and_Refresh.yml` contents into it and commit. Under Actions allow workflow read/write permissions if required. Open Actions > ITC Install and Refresh > Run workflow. It extracts the source once, tests it, runs bounded collection, commits source and data, and updates them on schedule. The original uploaded ZIP stays as a recovery package. Never edit its contents to update the live source after installation.
3. Create a Cloudflare Pages project from the GitHub repository. Build command `node build.mjs`, output `dist`, root repository directory, Node 22. No paid plan. Git-connected deployments should rebuild after repository pushes; confirm scheduled refresh commits actually trigger builds. If not, configure an explicit deployment hook or a free direct deployment workflow in the next step. No hook or API credential is shipped here.
4. Open deployed URL and `/health.json`. Confirm version and commit hash against GitHub; check site navigation and `/data/snapshot.json`. Review Actions log for source status. Successful workflow is not proof of successful collection.
5. Obtain free Census API key at https://api.census.gov/data/key_signup.html ; add GitHub repository Actions secret `CENSUS_API_KEY`. Never put it into the repo or Cloudflare public client environment. Re-run workflow. Missing key simply blocks US trade collection.

## Commands (for automated build)
`python -m unittest discover -s tests -v`
`python engines/refresh.py`
`node build.mjs && npm test`

## Limits
No network from the build sandbox: live APIs and cloud deploy unverified. FTS adapter currently handles one bounded day-window per run with overlap; first run starts two days back, then catches up. Cap eight pages, refuses to advance checkpoint if incomplete. If backlog cannot be processed, split windows in next release. Census selected HS4 codes and 3-month history, weekly refresh; country code filtering is preliminary and must be validated against official country code list before asserting complete totals. Data rows include source and coverage limits; no company shipment claims. Trade graph aggregates returned partner rows, not authoritative world totals. Source registry is curated, not autonomous legal verification. No full browser/visual regression tested here. Public website must not display private customer information. No payment or paid upgrade enabled. GitHub and Pages account limits must be verified at deployment.
