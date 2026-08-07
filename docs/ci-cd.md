# CI/CD

Continuous integration and delivery for the OkadaDrop monorepo. Three GitHub
Actions workflows live in [`.github/workflows/`](../.github/workflows/): one that
validates every change, and one deploy workflow per deployable component.

| Workflow | Trigger | Target |
|---|---|---|
| `ci.yml` | every PR and push to `master` | — (checks only) |
| `backend-deploy.yml` | push to `master` touching `backend/**` | DigitalOcean Droplet (Docker Compose) |
| `web-deploy.yml` | push to `master` touching `web/**` or `.do/app.yaml` | DigitalOcean App Platform (static site) |

Both deploy workflows are inert until the repository variable
`DO_DEPLOY_ENABLED` is `true`. **[`DEPLOYMENT.md`](DEPLOYMENT.md) is the setup
guide** — the DigitalOcean resources to create, every secret and where to get
it. This file covers what the pipeline does; that one covers how to make it run.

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

- **The test suite builds its schema with `Base.metadata.create_all`**, not by
  running migrations. That makes it fast and offline, but it means CI cannot see
  migration drift: a column the models declare and no migration creates passes
  every test and fails in production. Migration `0013_stop_status_enum` and
  `0022_dispute_enums` were both this exact bug. Consider a job that runs
  `alembic upgrade head` against a throwaway Postgres.
- **Web lint** is not in CI: `next lint` is unconfigured and prompts
  interactively (would hang CI). Set up ESLint (`npx @next/codemod next-lint-to-eslint-cli .`)
  and add `npm run lint` to the `web` job when ready.
- **Simulator** has no tests or lint config; the job only byte-compiles. Add
  `ruff` and `pytest` when the simulator grows a test suite.
- **Mobile** uses the latest `stable` Flutter. Pin `flutter-version` in the job
  if you need to track a specific SDK.

## Backend delivery — `backend-deploy.yml`

On pushes to `master` that touch `backend/**` (or via manual dispatch):

1. **`build-and-push`** builds `backend/Dockerfile` and pushes to the
   DigitalOcean Container Registry as
   `registry.digitalocean.com/<registry>/okadadrop-backend:<sha>`. A `latest`
   tag is pushed too, but only ever for pulling by hand — deploys always use the
   SHA, so "which build is running?" has an answer.
2. **`deploy`** copies `backend/deploy/` to the Droplet, rewrites
   `BACKEND_IMAGE` in `/opt/okadadrop/.env` to that exact SHA, and runs
   `docker compose pull && up -d`. It then waits for the API container to report
   healthy and calls the public `/health` over HTTPS — so a stack that never
   came up fails the run instead of reporting a green tick.

Both jobs are skipped entirely unless `DO_DEPLOY_ENABLED=true`.

The Droplet never builds anything: CI produces the image, the Droplet pulls it.
Registry credentials are written on the box only for the length of the pull, and
the token used is read-only, so a compromised Droplet cannot publish an image
that the next deploy would happily roll out.

Deploys are never cancelled mid-flight (`cancel-in-progress: false`). A
half-rolled stack with some containers on the new image and some on the old is
worse than a queued deploy.

Two constraints the compose file depends on, both explained in
[`DEPLOYMENT.md`](DEPLOYMENT.md):

- **The API stays at one container** while the image runs `alembic upgrade head`
  on start — two would race each other through the migration. Worker and beat
  wait on the API's healthcheck precisely so they never run tasks against an
  older schema.
- **Beat stays at one container** permanently. Two schedulers fire every
  periodic task twice.

## Web delivery — `web-deploy.yml`

Every route in `web/` prerenders to static HTML (`output: "export"` in
`web/next.config.ts`) — the dashboard talks to the API from the browser, so the
Next server holds no credentials and never needs to run. The site is therefore a
folder of files on App Platform's static tier: no Node process, no scaling, free.

App Platform deploys the site **itself**: `.do/app.yaml` sets `deploy_on_push`,
so merging a change under `web/` triggers a build on DigitalOcean's side. The
workflow owns the two things it cannot:

1. **`verify-export`** runs on pull requests too, with no DigitalOcean
   credential, and fails the PR when a route stops being statically exportable.
   That regression is easy to introduce — a route handler, a `cookies()` call or
   a dynamic segment is all it takes — and App Platform would only find it
   mid-deploy. The job asserts the exported files exist rather than trusting the
   build's exit code, because `next build` succeeds and emits nothing servable
   if `output: "export"` is dropped.
2. **`sync-spec`** applies `.do/app.yaml` with `doctl apps update`, so the
   running app matches what is in git. Change the app's shape in the spec, not
   in the console.

### Changing the API URL

`NEXT_PUBLIC_API_BASE_URL` is **baked into the browser bundle at build time** —
a static file has nothing to re-read it from. It lives in `.do/app.yaml`, and
changing it means editing the spec and letting the site rebuild. Restarting
anything achieves nothing.

The `/api/v1` suffix on it is not optional: `lib/api.ts` calls
`${NEXT_PUBLIC_API_BASE_URL}/developer/…` against it.
