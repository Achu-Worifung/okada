# Deploying OkadaDrop

How to set the deployment up. For what the pipeline *does* once it runs — the CI
checks, the deploy jobs, branch protection — see [`ci-cd.md`](ci-cd.md).

Two workflows, two targets:

| What | Where | Workflow |
|---|---|---|
| `web/` — marketing site + developer portal | Azure Static Web Apps | `.github/workflows/web-deploy.yml` |
| `backend/` — API, Celery worker, Celery beat | Azure Container Apps | `.github/workflows/backend-deploy.yml` |

Both are **inert until you set one repository variable**, so they are safe to
merge before any Azure resource exists. Nothing deploys until:

```
Settings → Secrets and variables → Actions → Variables
AZURE_DEPLOY_ENABLED = true
```

---

## 1. What to create in Azure

Install the CLI (`az`) and sign in with `az login`. Pick names now; they become
the secret values in §2. Everything below sits in one resource group.

```bash
# Adjust these five, then paste the rest as-is.
RG=okadadrop-rg
LOCATION=northeurope          # or westeurope — pick the one nearest Accra you can use
ACR=okadadropacr              # 5-50 chars, letters and digits only, globally unique
ENV=okadadrop-env
PG=okadadrop-pg               # globally unique

az group create --name "$RG" --location "$LOCATION"

# Container registry — where the backend image lands.
az acr create --resource-group "$RG" --name "$ACR" --sku Basic --admin-enabled true

# Postgres. Keep the password; it goes into DATABASE_URL below.
az postgres flexible-server create \
  --resource-group "$RG" --name "$PG" --location "$LOCATION" \
  --tier Burstable --sku-name Standard_B1ms --version 16 \
  --admin-user okada --admin-password '<choose-a-strong-one>' \
  --database-name soma --public-access 0.0.0.0

# Redis — Celery's broker, the dispatch offer keys and the rate limiter.
az redis create --resource-group "$RG" --name okadadrop-redis \
  --location "$LOCATION" --sku Basic --vm-size c0

# The Container Apps environment the three apps share.
az containerapp env create --resource-group "$RG" --name "$ENV" --location "$LOCATION"
```

Then create the three apps. They start on a placeholder image; the first
workflow run replaces it.

```bash
PLACEHOLDER=mcr.microsoft.com/k8se/quickstart:latest

# The API — the only one with an ingress.
az containerapp create --resource-group "$RG" --name okadadrop-api \
  --environment "$ENV" --image "$PLACEHOLDER" \
  --target-port 8000 --ingress external \
  --min-replicas 1 --max-replicas 1 \
  --registry-server "$ACR.azurecr.io"

# Worker and beat: no ingress, nothing reaches them from outside.
az containerapp create --resource-group "$RG" --name okadadrop-worker \
  --environment "$ENV" --image "$PLACEHOLDER" \
  --min-replicas 1 --max-replicas 1 --registry-server "$ACR.azurecr.io"

az containerapp create --resource-group "$RG" --name okadadrop-beat \
  --environment "$ENV" --image "$PLACEHOLDER" \
  --min-replicas 1 --max-replicas 1 --registry-server "$ACR.azurecr.io"
```

> **Keep `--min-replicas 1 --max-replicas 1` on the API for now.** The image runs
> `alembic upgrade head` on start, and two replicas starting together race each
> other through the migration. Before scaling out, move migrations into a
> Container Apps job that runs to completion first — see §5.
>
> `--max-replicas 1` on **beat** is not a scaling choice but a correctness one:
> two beat schedulers means every periodic task fires twice.

Finally, the static site:

```bash
az staticwebapp create --resource-group "$RG" --name okadadrop-web \
  --location "$LOCATION" --sku Free
```

---

## 2. GitHub secrets and variables

`Settings → Secrets and variables → Actions`.

### Variable (not a secret)

| Name | Value | Why |
|---|---|---|
| `AZURE_DEPLOY_ENABLED` | `true` | Master switch. Both workflows no-op without it. |

### Secrets

| Secret | Used by | How to get it |
|---|---|---|
| `AZURE_CREDENTIALS` | both backend jobs | §2.1 below |
| `AZURE_RESOURCE_GROUP` | backend | The `$RG` you chose — e.g. `okadadrop-rg` |
| `AZURE_REGISTRY_NAME` | backend | The `$ACR` name **without** `.azurecr.io` |
| `AZURE_CONTAINERAPP_API` | backend | `okadadrop-api` |
| `AZURE_CONTAINERAPP_WORKER` | backend | `okadadrop-worker` |
| `AZURE_CONTAINERAPP_BEAT` | backend | `okadadrop-beat` |
| `AZURE_API_BASE_URL` | backend smoke test | §2.2 |
| `AZURE_STATIC_WEB_APPS_API_TOKEN` | web | §2.3 |
| `NEXT_PUBLIC_API_BASE_URL` | web | §2.2 — the same host, plus `/api/v1` |
| `NEXT_PUBLIC_GOOGLE_MAPS_API_KEY` | web | **Optional** — §2.4. Unset simply means `/track` shows no map |

### 2.1 `AZURE_CREDENTIALS`

A service principal with rights over the resource group. Run this and paste the
**entire JSON object** it prints, braces included, as the secret's value:

```bash
az ad sp create-for-rbac \
  --name okadadrop-github \
  --role contributor \
  --scopes "/subscriptions/$(az account show --query id -o tsv)/resourceGroups/$RG" \
  --sdk-auth
```

It prints `clientId`, `clientSecret`, `subscriptionId`, `tenantId` and some URLs.
**This is the only time the secret is shown.** If you lose it, delete the
principal and make another rather than trying to recover it.

Scoped to the one resource group on purpose — a leaked credential should not
reach the rest of the subscription.

### 2.2 `AZURE_API_BASE_URL` and `NEXT_PUBLIC_API_BASE_URL`

```bash
az containerapp show --resource-group "$RG" --name okadadrop-api \
  --query properties.configuration.ingress.fqdn -o tsv
```

That prints something like `okadadrop-api.politeisland-1234.northeurope.azurecontainerapps.io`.

- `AZURE_API_BASE_URL` = `https://<that host>` — no trailing slash, no path.
- `NEXT_PUBLIC_API_BASE_URL` = `https://<that host>/api/v1` — **with** the path.

The `/api/v1` on the second one is not optional. It is baked into the browser
bundle at build time, and the dashboard calls `${NEXT_PUBLIC_API_BASE_URL}/developer/…`
against it. Once you put a custom domain in front of the API, change this to the
custom domain and redeploy the web app — a static bundle cannot pick it up later.

### 2.3 `AZURE_STATIC_WEB_APPS_API_TOKEN`

```bash
az staticwebapp secrets list --name okadadrop-web \
  --query properties.apiKey -o tsv
```

(Portal equivalent: the Static Web App → **Manage deployment token**.)

### 2.4 `NEXT_PUBLIC_GOOGLE_MAPS_API_KEY` (optional)

Puts the live map — route, drops, and the rider's moving dot — on the public
`/track` page. Leave it unset and that page falls back to the stepper, route
card and timeline it has always shown; nothing else changes and nothing warns.

Make a **second, browser-restricted key**, not a copy of the backend's
`GOOGLE_MAPS_API_KEY`: this one is compiled into the page and is readable by
anyone. In the Google Cloud console create a key, enable only **Maps JavaScript
API** on it, and restrict it by **HTTP referrer** to your own domain.

---

## 3. Backend configuration — set in Azure, not in GitHub

These are the app's own settings. They belong on the container apps, where the
running process reads them; GitHub never needs to see them.

**Set the same values on all three apps** — worker and beat talk to the same
database, Redis and payment provider as the API does.

```bash
PGPASS='<the password from §1>'
REDIS_KEY=$(az redis list-keys --resource-group "$RG" --name okadadrop-redis --query primaryKey -o tsv)
REDIS_HOST=$(az redis show --resource-group "$RG" --name okadadrop-redis --query hostName -o tsv)

for APP in okadadrop-api okadadrop-worker okadadrop-beat; do
  az containerapp update --resource-group "$RG" --name "$APP" --set-env-vars \
    ENVIRONMENT=production \
    DEBUG=false \
    PROVIDERS_LIVE=true \
    WEB_BASE_URL="https://okadadrop.com" \
    CORS_ORIGINS="https://okadadrop.com,https://www.okadadrop.com" \
    DATABASE_URL="postgresql+asyncpg://okada:${PGPASS}@${PG}.postgres.database.azure.com:5432/soma?ssl=require" \
    REDIS_URL="rediss://:${REDIS_KEY}@${REDIS_HOST}:6380/0" \
    JWT_SECRET="$(openssl rand -hex 32)" \
    ADMIN_API_KEY="$(openssl rand -hex 32)"
done
```

Generate `JWT_SECRET` **once** and use the same value everywhere — regenerating
it per app, or on a later deploy, signs out every user and invalidates every
portal session. Capture the two generated values somewhere safe before you lose
the terminal.

### Third-party keys

| Setting | Where it comes from | Needed for |
|---|---|---|
| `PAYSTACK_SECRET_KEY` | Paystack dashboard → Settings → API Keys & Webhooks → **Secret Key** (`sk_live_…`) | Charging Mobile Money, verifying accounts, rider payouts |
| `GOOGLE_MAPS_API_KEY` | Google Cloud console → APIs & Services → Credentials. Enable **Directions**, **Distance Matrix**, **Geocoding** and **Places** | Distances, routing, address search |
| `TWILIO_ACCOUNT_SID` / `TWILIO_AUTH_TOKEN` | Twilio console home page | SMS and masked calling |
| `TWILIO_VERIFY_SERVICE_SID` | Twilio console → Verify → Services → create one → `VA…` | Phone-OTP login |
| `TWILIO_PROXY_SERVICE_SID` | Twilio console → Proxy → Services → `KS…` | Masking rider ↔ recipient numbers |
| `TWILIO_FROM_NUMBER` | Twilio console → Phone Numbers | Outbound SMS sender |
| `AZURE_STORAGE_CONNECTION_STRING` | §4 | Rider documents and delivery proof photos. **Required** — production will not start without it. |

`PROVIDERS_LIVE=true` is what switches the code from the fake providers to the
real ones. **With it set and a key missing, that provider fails at the point of
use rather than at start-up** — set every key above before flipping it.

Set them as secrets rather than plain env vars so they are not readable from the
app's configuration blade:

```bash
az containerapp secret set --resource-group "$RG" --name okadadrop-api \
  --secrets paystack-key="sk_live_…" twilio-token="…"

az containerapp update --resource-group "$RG" --name okadadrop-api --set-env-vars \
  PAYSTACK_SECRET_KEY=secretref:paystack-key \
  TWILIO_AUTH_TOKEN=secretref:twilio-token
```

---

## 4. Uploads — required in production

Rider verification documents and proof-of-delivery photos go to Azure Blob
Storage. **The backend refuses to start in production without it**, on purpose:
a container's own filesystem is replaced on every deploy, so falling back to
disk would accept uploads, report success, and lose them at the next release —
with nothing to show for it until someone opened a verification record and found
the document gone.

```bash
az storage account create --resource-group "$RG" --name okadadropfiles \
  --location "$LOCATION" --sku Standard_LRS

az storage container create --account-name okadadropfiles --name soma-uploads

az storage account show-connection-string \
  --resource-group "$RG" --name okadadropfiles --query connectionString -o tsv
```

Put that string in `AZURE_STORAGE_CONNECTION_STRING` on **all three** container
apps, alongside the settings in §3. The container name defaults to
`soma-uploads`; override it with `AZURE_STORAGE_CONTAINER` if you used another.

To confirm which store a running process actually chose, look at its `startup`
log line — it reports `storage=AzureBlobStorage` or `storage=LocalFileStorage`:

```bash
az containerapp logs show -n okadadrop-api -g "$RG" --tail 50 | grep startup
```

Seeing `LocalFileStorage` in production is impossible by construction — the
process would not have started — but the line is the quickest way to confirm
what a development or staging environment is doing.

---

## 5. Before you scale the API past one replica

The image applies migrations on start. That is fine for one replica and wrong
for several. Replace it with a job that runs first:

```bash
az containerapp job create --resource-group "$RG" --name okadadrop-migrate \
  --environment "$ENV" --trigger-type Manual --replica-timeout 600 \
  --image "$ACR.azurecr.io/okadadrop-backend:latest" \
  --command "alembic" --args "upgrade,head"
```

Then run it from the deploy workflow before the `az containerapp update` steps,
and change the API's command to `uvicorn app.main:app --host 0.0.0.0 --port 8000`
so it no longer migrates on its own.

---

## 6. First deploy

1. Set `AZURE_DEPLOY_ENABLED=true` and the secrets from §2.
2. Set the backend configuration from §3.
3. Actions → **Backend Deploy** → *Run workflow*. It builds, pushes, rolls out
   all three apps, waits for the revision to report `Running`, and calls
   `/health`.
4. Actions → **Web Deploy** → *Run workflow*.

After that both run on pushes to `master` that touch their own directory.
Pull requests touching `web/` get a preview URL, torn down when the PR closes.

### If something fails

- **`az acr login` fails** → `AZURE_CREDENTIALS` is missing, malformed (paste the
  whole JSON object) or scoped to the wrong resource group.
- **Revision never reaches `Running`** → the app crashed on start.
  `az containerapp logs show -n okadadrop-api -g "$RG" --tail 100`. Usually
  `DATABASE_URL` — note it needs the `postgresql+asyncpg://` scheme and
  `?ssl=require`, not the plain `postgres://` string the portal shows you.
- **Health check 404s but the app is up** → `AZURE_API_BASE_URL` has a trailing
  slash or already includes `/api/v1`. `/health` sits at the root.
- **Site loads, dashboard cannot reach the API** → `NEXT_PUBLIC_API_BASE_URL` was
  wrong or unset at build time. Fix the secret and re-run Web Deploy; rebuilding
  is the only way to change it.
- **Dashboard requests blocked by CORS** → add the site's origin to
  `CORS_ORIGINS` on the API.
