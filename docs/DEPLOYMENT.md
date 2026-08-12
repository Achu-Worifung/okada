# Deploying OkadaDrop

How to set the deployment up on DigitalOcean. For what the pipeline *does* once
it runs — the CI checks, the deploy jobs, branch protection — see
[`ci-cd.md`](ci-cd.md).

| What | Where | Workflow |
|---|---|---|
| `backend/` — API, Celery worker, Celery beat, Postgres, Redis | A single Droplet running Docker Compose behind Caddy | `.github/workflows/backend-deploy.yml` |
| `web/` — marketing site, developer portal, admin console | App Platform **static site** (free tier) | `.github/workflows/web-deploy.yml` + `.do/app.yaml` |
| Rider documents, proof-of-delivery photos, DB backups | Spaces (S3-compatible) | — |
| Backend images | DigitalOcean Container Registry (DOCR) | — |

Both workflows are **inert until you set one repository variable**, so they are
safe to merge before any DigitalOcean resource exists. Nothing deploys until:

```
Settings → Secrets and variables → Actions → Variables
DO_DEPLOY_ENABLED = true
```

Running cost at the shape described here is roughly **$29/month**: Droplet $24,
Spaces $5, DOCR free tier, static site free.

---

## 0. The shape of it

```
                        ┌───────────────────────────┐
  okadadrop.com ───────▶│ App Platform static site  │  (free, CDN, auto-TLS)
  www.okadadrop.com     └───────────────────────────┘
                                     │ browser calls
                                     ▼
                        ┌───────────────────────────┐
  api.okadadrop.com ───▶│ Droplet — Caddy (TLS)     │
                        │   ├── api       (FastAPI) │
                        │   ├── worker    (Celery)  │
                        │   ├── beat      (Celery)  │
                        │   ├── postgres  (volume)  │
                        │   └── redis               │
                        └───────────────────────────┘
                                     │
                                     ▼
                            Spaces (uploads, backups)
```

Postgres and Redis publish **no ports**. They are reachable on the compose
network and from nothing else; the firewall allows only 22, 80 and 443.

---

## 1. Create the DigitalOcean resources

Install `doctl` and authenticate:

```bash
doctl auth init          # paste an API token from API → Tokens (read+write)
```

### 1.1 Container registry

```bash
doctl registry create okadadrop --subscription-tier starter
```

The **starter** tier is free and holds one repository — exactly what this needs.
The name you choose here is the `DO_REGISTRY_NAME` secret.

### 1.2 Spaces bucket

Uploads and database backups. Create it in the region nearest Accra you can
get — `fra1` (Frankfurt) is the usual choice:

```bash
doctl spaces bucket create okadadrop-uploads --region fra1
```

Then make a **Spaces access key** (Console → API → Spaces Keys → Generate New
Key). You get an access key ID and a secret shown once. These become
`SPACES_ACCESS_KEY_ID` / `SPACES_SECRET_ACCESS_KEY` in the Droplet's `.env`.

> The backend **refuses to start in production** without an object store
> configured. That is deliberate: a container's own disk is destroyed on the
> next deploy, so falling back to it would accept rider documents, report
> success, and lose them at the next release — with nobody finding out until
> someone opened a verification record and the document was gone.

### 1.3 Droplet

```bash
doctl compute droplet create okadadrop-api \
  --region fra1 \
  --size s-2vcpu-4gb \
  --image ubuntu-24-04-x64 \
  --ssh-keys "$(doctl compute ssh-key list --format ID --no-header | head -1)" \
  --wait
```

`s-2vcpu-4gb` ($24/mo) is sized for Postgres, Redis and three Python processes
with room for a traffic spike. `s-1vcpu-2gb` works for a quiet staging box; the
provisioning script adds 2G of swap either way.

Note the public IP:

```bash
doctl compute droplet list okadadrop-api --format Name,PublicIPv4
```

### 1.4 DNS

Point the domain at both targets. If `okadadrop.com` is on DigitalOcean's DNS:

```bash
doctl compute domain create okadadrop.com          # skip if it already exists
doctl compute domain records create okadadrop.com \
  --record-type A --record-name api --record-data <droplet-ip> --record-ttl 300
```

The apex and `www` records are created for you when you attach the domain to
the App Platform app in §3 — App Platform manages those itself.

**Wait for `api.okadadrop.com` to actually resolve before starting the stack.**
Caddy gets its certificate over HTTP-01, which requires the name to point at the
Droplet already. Check with `dig +short api.okadadrop.com`.

---

## 2. Provision the Droplet

From a checkout of this repo. **Copy the files up first** — the script builds
`.env` from `env.example`, so it has to be on the box already:

```bash
scp -r backend/deploy root@<droplet-ip>:/opt/okadadrop
ssh root@<droplet-ip> 'bash /opt/okadadrop/provision.sh'
```

It installs Docker, creates a non-root `deploy` user, configures the firewall
and swap, enables unattended security upgrades, generates
`/opt/okadadrop/.env` with fresh secrets, and installs a nightly backup job.
It is idempotent — safe to re-run, and it will never overwrite a populated
`.env` or regenerate a secret.

**It prints the generated admin API key once.** Save it; that is the
`X-Admin-Key` the admin console authenticates with.

Then fill in the blanks it could not know:

```bash
ssh deploy@<droplet-ip> 'nano /opt/okadadrop/.env'
```

Set `API_DOMAIN`, `ACME_EMAIL`, `SPACES_ACCESS_KEY_ID` and
`SPACES_SECRET_ACCESS_KEY`. Everything else already has a working value.

> **Do not add a `DATABASE_URL`.** The compose file builds it from
> `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB`, so the password is
> written in exactly one place. A second copy is one rotation away from a
> `password authentication failed` that looks like a database fault.

Bring it up by hand once, to see it work before CI owns it:

```bash
ssh deploy@<droplet-ip>
cd /opt/okadadrop
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml ps
curl -fsS https://api.okadadrop.com/health
```

The API applies migrations on boot; worker and beat wait on its healthcheck, so
they never run tasks against an older schema.

---

## 3. Create the static site

```bash
doctl apps create --spec .do/app.yaml
```

App Platform will ask GitHub for access to the repository the first time. Once
created, note the app ID — it is the `DO_APP_ID` secret:

```bash
doctl apps list --format ID,Spec.Name,DefaultIngress
```

The spec sets `deploy_on_push`, so merging a change under `web/` rebuilds the
site without CI doing anything. `.do/app.yaml` is the source of truth for the
app's shape — change it in git, not in the console, and let the workflow apply
it.

Attaching the domain creates the apex and `www` records automatically. Verify
with `doctl apps get <app-id>`.

---

## 4. GitHub secrets and variables

`Settings → Secrets and variables → Actions`.

### Variable (not a secret)

| Name | Value | Why |
|---|---|---|
| `DO_DEPLOY_ENABLED` | `true` | Master switch. Both workflows no-op without it. |

### Secrets

| Secret | Used by | How to get it |
|---|---|---|
| `DIGITALOCEAN_ACCESS_TOKEN` | both | Console → API → Tokens. Needs **read + write** — it pushes images and updates the app. |
| `DO_REGISTRY_NAME` | backend | The registry name from §1.1, e.g. `okadadrop` — not the full URL. |
| `DO_REGISTRY_READ_TOKEN` | backend | A **second, read-only** token. It is sent to the Droplet at deploy time to pull the image; read-only means a compromised Droplet cannot publish an image your next deploy would roll out. |
| `DROPLET_HOST` | backend | The Droplet's public IP, or `api.okadadrop.com`. |
| `DROPLET_USER` | backend | `deploy` |
| `DROPLET_SSH_KEY` | backend | §4.1 |
| `DROPLET_SSH_FINGERPRINT` | backend | §4.2 |
| `API_BASE_URL` | backend smoke test | `https://api.okadadrop.com` — no trailing slash, no path. |
| `DO_APP_ID` | web | The app ID from §3. |

### 4.1 `DROPLET_SSH_KEY`

Make a key that belongs to CI alone, so it can be revoked without touching your
own access:

```bash
ssh-keygen -t ed25519 -C "github-actions" -f ./okadadrop-deploy -N ""
ssh-copy-id -i ./okadadrop-deploy.pub deploy@<droplet-ip>
```

Paste the **private** key (`okadadrop-deploy`, the file without `.pub`) as the
secret — the whole file, including the `BEGIN`/`END` lines. Then delete your
local copy; GitHub is where it lives now.

### 4.2 `DROPLET_SSH_FINGERPRINT`

Pins the host key, so a deploy cannot be intercepted by something answering on
that IP.

**It must be the ECDSA host key**, not the ED25519 one:

```bash
ssh-keyscan -t ecdsa <droplet-ip> | ssh-keygen -lf - | awk '{print $2}'
```

That prints `SHA256:…`. Use it verbatim.

A Droplet offers several host keys — ED25519, ECDSA and RSA — and the fingerprint
has to be the one the *client* ends up negotiating. The `appleboy` SSH actions
are Go programs, and Go's `x/crypto/ssh` ranks ECDSA above ED25519, so it
receives the ECDSA key. Pinning the ED25519 fingerprint (which is what
`ssh-keyscan` gives you by default, and what OpenSSH would have used) fails the
handshake with:

```
ssh: handshake failed: ssh: host key fingerprint mismatch
```

which reads like a wrong key or a compromised host, and is neither.

If a future runner image changes that preference, get the fingerprint the tool
actually wants by testing it directly rather than guessing:

```bash
docker run --rm -v "$PWD/okadadrop-deploy:/key:ro" -v "$PWD:/src:ro" \
  -e PLUGIN_HOST=<droplet-ip> -e PLUGIN_USERNAME=deploy \
  -e PLUGIN_KEY_PATH=/key -e PLUGIN_FINGERPRINT="SHA256:…" \
  -e PLUGIN_SOURCE=/src/somefile -e PLUGIN_TARGET=/tmp/fptest \
  appleboy/drone-scp:1.6.14
```

---

## 5. Backend configuration — set on the Droplet, not in GitHub

These are the app's own settings. They live in `/opt/okadadrop/.env`, where the
running process reads them; GitHub never needs to see them. See
`backend/deploy/env.example` for the annotated list.

The provisioning script generates `JWT_SECRET`, `ADMIN_API_KEY` and the Postgres
password. **Generate `JWT_SECRET` once and keep it** — changing it signs out
every user and invalidates every developer-portal session.

### Going live with third-party providers

The first deploy runs with `PROVIDERS_LIVE=false`: real infrastructure, fake SMS
and payments. Any Ghana number logs in with OTP `000000`, and no money moves.
That is the right way to prove the deploy before real money is in play.

To go live, set every key below **first**, then flip `PROVIDERS_LIVE=true` and
restart. With it on and a key missing, that provider fails at the point of use
rather than at start-up.

| Setting | Where it comes from | Needed for |
|---|---|---|
| `PAYSTACK_SECRET_KEY` | Paystack → Settings → API Keys & Webhooks → **Secret Key** (`sk_live_…`) | Mobile Money charges, account checks, rider payouts |
| `GOOGLE_MAPS_API_KEY` | Google Cloud → Credentials. Enable **Directions**, **Distance Matrix**, **Geocoding**, **Places** | Distances, routing, address search |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` | Twilio console home | SMS and masked calling |
| `TWILIO_VERIFY_SERVICE_SID` | Twilio → Verify → Services (`VA…`) | Phone-OTP login |
| `TWILIO_PROXY_SERVICE_SID` | Twilio → Proxy → Services (`KS…`) | Masking rider ↔ recipient numbers |
| `TWILIO_FROM_NUMBER` | Twilio → Phone Numbers | Outbound SMS sender |
| `RESEND_API_KEY` | Resend → API Keys (`re_…`) | Confirmation links for the developer portal and seller dashboard |
| `EMAIL_FROM` | An address on a domain you have **verified** in Resend → Domains | The `From` header. An unverified domain is rejected on every send |

Email is not optional at launch: an account that cannot confirm its address
cannot mint an API key or open a store, so a missing `RESEND_API_KEY` in
production is a portal nobody can finish signing up to. It can also be switched
on ahead of the rest — set `EMAILS_LIVE=true` to send real confirmation links
while SMS and payments stay fake, the same way `MAPS_LIVE` works.

Apply changes with:

```bash
ssh deploy@<droplet-ip>
cd /opt/okadadrop && nano .env
docker compose -f docker-compose.prod.yml up -d   # recreates what changed
```

---

## 6. Operating it

### Deploying

Push to `master`. A change under `backend/` builds an image, pushes it to DOCR,
copies `deploy/` up, rewrites `BACKEND_IMAGE` in `.env` to the exact SHA, pulls
and restarts. A change under `web/` is picked up by App Platform directly.

Trigger a deploy without a code change from the Actions tab
(**Backend Deploy → Run workflow**).

### Rolling back

Every build is tagged with its commit SHA, so a rollback is one line:

```bash
ssh deploy@<droplet-ip>
cd /opt/okadadrop
sed -i 's|^BACKEND_IMAGE=.*|BACKEND_IMAGE=registry.digitalocean.com/okadadrop/okadadrop-backend:<old-sha>|' .env
docker compose -f docker-compose.prod.yml up -d
```

**Migrations do not roll back with the image.** Alembic downgrades exist but are
not run automatically — check whether the release you are leaving added a
migration before rolling back through it.

### Logs

```bash
docker compose -f docker-compose.prod.yml logs -f api      # or worker, beat, caddy
```

Capped at 3×10MB per container, so they cannot fill the disk and take Postgres
down with them.

### Celery monitoring

Flower is off by default — it exposes queue internals and has no auth. Start it
when needed and reach it over an SSH tunnel rather than opening a port:

```bash
docker compose -f docker-compose.prod.yml --profile monitoring up -d flower
ssh -L 5555:localhost:5555 deploy@<droplet-ip>     # then open localhost:5555
```

### Backups

`provision.sh` installs a nightly `pg_dump` at 02:15 UTC: seven days kept on the
Droplet, and each dump copied to `s3://<bucket>/backups/` when Spaces
credentials are present. Local-only backups do not survive the failure they
exist for, so the upload is the point.

Restore:

```bash
gunzip -c backups/soma-<stamp>.sql.gz \
  | docker compose -f docker-compose.prod.yml exec -T postgres psql -U okada -d soma
```

Test this before you need it. A backup you have never restored is a hypothesis.

### Scaling past one box

The topology has two limits worth knowing before you hit them:

- **The API applies migrations as it boots.** Two API containers starting
  together race each other through Alembic, which is not built to be raced. Run
  migrations as a separate step before starting replicas.
- **Beat must never run twice.** Two schedulers means every periodic task —
  dispatch sweeps, stale-rider reaping, the inactive-rider sweep — fires twice.

When the Droplet stops being enough, the first move is DigitalOcean's managed
Postgres (backups and failover stop being yours), then moving the app
containers to App Platform against that same database.
