# CI/CD

Continuous integration and delivery for the OkadaDrop monorepo. Two GitHub Actions
workflows live in [`.github/workflows/`](../.github/workflows/); web deploys are
handled by Vercel's native Git integration (no workflow needed).

## CI — `ci.yml`

Runs on every pull request and every push to `master`. The repo is a monorepo,
so a `changes` job detects which component changed and only that component's job
runs — a backend-only PR won't rebuild the Flutter app.

| Job | Runs when | Checks |
|-----|-----------|--------|
| `backend` | `backend/**` changes | `ruff check` + `pytest` (offline: in-memory SQLite + fakeredis, no service containers) |
| `web` | `web/**` changes | `tsc --noEmit` + `next build` |
| `mobile` | `mobile/**` changes | `flutter analyze` + `flutter test` |
| `simulator` | `simulator/**` changes | byte-compile smoke check |
| `ci-success` | always | aggregates the above into one status |

### Branch protection

Require the single **`ci-success`** check on `master` rather than the individual
component jobs. It always runs and only passes when every component job passed
or was skipped, which sidesteps the monorepo footgun where a required job that
gets *skipped* (because its files didn't change) blocks the merge.

### Notes / follow-ups

- **Web lint** is not in CI: `next lint` is unconfigured and prompts
  interactively (would hang CI). Set up ESLint (`npx @next/codemod next-lint-to-eslint-cli .`)
  and add `npm run lint` to the `web` job when ready.
- **Simulator** has no tests or lint config; the job only byte-compiles. Add
  `ruff` and `pytest` when the simulator grows a test suite.
- **Mobile** uses the latest `stable` Flutter. Pin `flutter-version` in the job
  if you need to track a specific SDK.

## Backend delivery — `backend-deploy.yml`

On pushes to `master` that touch `backend/**` (or via manual dispatch):

1. **`build-and-push`** builds `backend/Dockerfile` and pushes to GHCR as
   `ghcr.io/<owner>/okada-backend` tagged `latest` and the commit SHA. Uses the
   built-in `GITHUB_TOKEN` — no extra secrets needed.
2. **`deploy`** is gated behind the repo variable `DEPLOY_ENABLED=true` and stays
   inert until you configure it. To roll the image out to your container host,
   set that variable and fill in the deploy step (Fly.io / Render / ECS examples
   are in the workflow comments), adding any host token as a repo secret.

## Web delivery — Vercel

Deploy the Next.js site with Vercel's Git integration rather than Actions:

1. Import the repo in Vercel and set **Root Directory** to `web`.
2. Vercel auto-builds `master` → production and every PR → a preview URL.

This keeps preview deployments and build caching native to Vercel; CI above still
gates the PR with typecheck + build before merge.
