# CI/CD

Continuous integration and delivery for the OkadaDrop monorepo. Three GitHub
Actions workflows live in [`.github/workflows/`](../.github/workflows/): one that
validates every change, and one deploy workflow per deployable component.

| Workflow | Trigger | Target |
|---|---|---|
| `ci.yml` | every PR and push to `master` | — (checks only) |
| `backend-deploy.yml` | push to `master` touching `backend/**` | Azure Container Apps |
| `web-deploy.yml` | push to `master` touching `web/**` | Azure Static Web Apps |

Both deploy workflows are inert until the repository variable
`AZURE_DEPLOY_ENABLED` is `true`. **[`DEPLOYMENT.md`](DEPLOYMENT.md) is the
setup guide** — the Azure resources to create, every secret and where to get it.
This file covers what the pipeline does; that one covers how to make it run.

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
- **`DEPLOY_ENABLED` is no longer read.** The deploy gate is now
  `AZURE_DEPLOY_ENABLED`. If the old variable is still set on the repo it does
  nothing — delete it, so it can't be mistaken for a live switch.

## Backend delivery — `backend-deploy.yml`

On pushes to `master` that touch `backend/**` (or via manual dispatch):

1. **`build-and-push`** builds `backend/Dockerfile` and pushes to Azure Container
   Registry as `<registry>.azurecr.io/okadadrop-backend:<sha>`. Every deploy is
   pinned to a commit; there is no floating `latest` to be unsure about.
2. **`deploy`** rolls that image out to **three** container apps — the API, a
   Celery worker and a Celery beat scheduler. One image, three processes: worker
   and beat override the container command, nothing else differs. It then waits
   for the API revision to report `Running` and calls `/health`, so a revision
   that never came up fails the run instead of reporting a green tick.

Both jobs are skipped entirely unless `AZURE_DEPLOY_ENABLED=true`.

Two constraints the workflow depends on, both explained in
[`DEPLOYMENT.md`](DEPLOYMENT.md):

- **The API stays at one replica** while the image runs `alembic upgrade head`
  on start — two replicas race each other through the migration.
- **Beat stays at one replica** permanently. Two schedulers fire every periodic
  task twice.

## Web delivery — `web-deploy.yml`

Every route in `web/` prerenders to static HTML — the dashboard talks to the API
from the browser, so the Next server holds no credentials and never needs to run.
That makes Azure Static Web Apps the whole hosting story: no Node process in
production, and a free tier that covers this comfortably.

The workflow builds with `npm ci && npm run build` on the same Node version as
CI, then uploads with `skip_app_build: true`. That flag matters:
`NEXT_PUBLIC_API_BASE_URL` is **baked into the browser bundle at build time**, so
letting the platform rebuild would drop it and ship a dashboard pointing at
`localhost`. For the same reason the build step fails outright when that secret
is unset, rather than shipping something broken.

Pull requests touching `web/**` get their own preview URL, torn down by the
`close_pull_request` job when the PR closes.

### Changing the API URL

`NEXT_PUBLIC_API_BASE_URL` cannot be changed after the fact — a static bundle
has nothing to re-read it from. Moving the API to a custom domain means updating
the secret and **re-running Web Deploy**, not just restarting anything.
