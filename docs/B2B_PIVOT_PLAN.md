# OkadaDrop → Fleet OS: B2B SaaS Pivot Plan

**Status:** draft for decision
**Author:** planning doc, `claude/b2b-project-strategy-4tjwxm`
**Date:** 2026-08-31

---

## 0. The decision in one paragraph

Today OkadaDrop is a **two-sided consumer marketplace**: it recruits riders,
sets the fare, collects the customer's money through *our* Paystack account, and
pays riders out of it. That makes us the courier in everything but name, which
is exactly what triggers the licensing/nationality problem. The pivot is to stop
being the operator and become the **software the operator runs on**: a licensed
Ghanaian delivery fleet signs up as a tenant, brings its own riders, its own
licence, its own customers, and its own money; we charge that company a USD
subscription plus per-dispatch usage, billed from a US entity through Stripe.

**The honest trade:** this removes a *legal* blocker and replaces it with a
*distribution* blocker. We stop needing a Ghanaian co-founder/nominee to exist
legally, and start needing Ghanaian fleet owners to take our sales calls. That
is a much easier problem — a commission-only local rep can solve it, and it
doesn't require giving anyone equity or control — but it is not zero, and any
plan that pretends the pivot makes Ghana-specific work disappear is wrong.

**What is genuinely eliminated:** courier/PCSRC licensing exposure, cargo
liability for lost packages, rider employment classification risk, payment
intermediation risk (once we stop touching delivery money), and the need for a
local shareholder to hold a licence.

**What is *not* eliminated** (see §6): Ghana Data Protection Act obligations as
a processor, withholding tax on fees paid to a non-resident vendor, and the
purely commercial need for local credibility.

---

## 1. Where the codebase stands today

The good news: the hard part — dispatch, tracking, proof of delivery, a rider
app, a partner API with keys and signed webhooks — is built and tested. The
pivot is mostly **re-pointing** it, not rewriting it.

| Asset | State | Fate in the pivot |
|---|---|---|
| Dispatch engine (`modules/dispatch`) | Built, Redis offer store, tested | **Keep — this is the product** |
| Live tracking (`modules/tracking`, WS) | Built | **Keep — headline feature** |
| Rider app (Flutter `mobile/`) | Built | **Keep, white-label it** |
| Proof of delivery (OTP / photo) | Built | **Keep — fleets pay for this** |
| Public tracking page (`web/app/track`) | Built | **Keep, per-tenant branding** |
| Partner API + keys + webhooks (`modules/api_keys`) | Built, tested | **Keep, re-aim (see below)** |
| Developer portal (`web/app/developers`) | Built | **Becomes the fleet admin console** |
| Demand heatmap (`modules/demand`) | Built | Keep — upsell/analytics tier |
| Admin console (`modules/admin`, `web/app/admin`) | Built | Becomes **our** tenant-ops console |
| Consumer sender flow (book/pay/track) | Built | **Park behind a flag** |
| Marketplace (`stores`, `orders`, `sellers`, `discovery`, `reviews`) | Built | **Park behind a flag** |
| Payments — we collect fares (`modules/payments`) | Built | **Remove from the critical path** |
| Payouts — we pay riders (`modules/payouts`) | Built | **Remove — this is the liability** |
| Rider hourly wage/shifts (`rider_shifts`) | Built | Becomes a *report for the fleet*, not our wage bill |
| Region rider caps, waitlist | Built | Becomes per-tenant capacity config |

### The three structural problems

1. **The database is single-tenant.** All 40 tables assume one operator.
   `platform_settings` is a *singleton row* — one rate card, one dispatch tuning,
   one distance cap for the entire deployment. `riders`, `deliveries`, `regions`
   have no owner column. A second fleet cannot exist without cross-contaminating
   the first.
2. **We are in the money path.** `payments.provider_ref` is a Paystack
   transaction in *our* account; `payouts` sends Paystack transfers *from* it.
   That is the single most licence-triggering thing in the repo.
3. **The Partner API is aimed at the wrong customer.** Read
   `api_keys/partner_router.py`: a "partner" is a *shipper* who books a delivery
   **onto our rider fleet** and prepays us for it. In the B2B model, the partner
   is a *fleet* that brings its **own riders** and we never see the fare. Same
   endpoints, inverted economics. This is the conceptual core of the pivot.

---

## 2. Target architecture

```
                 ┌─────────────────────────────────────────┐
   US entity  →  │  Stripe Billing (USD)   ← our only money │
                 └─────────────────────────────────────────┘
                                  │ invoices
                 ┌────────────────┴────────────────────────┐
                 │        Fleet OS (multi-tenant)          │
                 │  tenant = one licensed Ghanaian fleet   │
                 ├─────────────────────────────────────────┤
                 │ Dispatch · Tracking · POD · Analytics    │
                 │ Rider app (white-label) · Fleet console  │
                 │ Public tracking page (fleet-branded)     │
                 └───┬──────────────┬──────────────┬────────┘
        tenant A ────┘   tenant B ──┘   tenant C ──┘
        (their riders, their licence, their customers,
         their money — collected in their own account)
```

**Tenant** = one fleet operator company. Everything operational hangs off it.
**We** hold: the code, the tenant registry, aggregate usage counts, and support
access (audited impersonation). **We do not hold:** fare money, rider wages,
package liability, or a courier licence.

---

## 3. Engineering plan

Six phases. Phases 1–3 are the load-bearing ones; nothing else can ship first.

### Phase 1 — Multi-tenancy (the big one) · ~3–4 weeks

This is the only phase where getting it wrong is unrecoverable: a cross-tenant
data leak between two competing Ghanaian fleets ends the company. Build it with
two independent layers so a forgotten `WHERE` clause is not a breach.

**1.1 Tenant model**

New module `app/modules/tenants/`:

```python
class Tenant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "tenants"
    name, slug (unique, → subdomain), legal_name
    country_code, currency, timezone
    status: TRIAL | ACTIVE | PAST_DUE | SUSPENDED | CHURNED
    plan_id  → plans
    stripe_customer_id, stripe_subscription_id
    branding: logo_url, primary_color, app_display_name, support_phone
    # compliance record — the paper trail that we are not the carrier
    courier_licence_ref, licence_expires_at, insurance_ref
```

**1.2 Add `tenant_id` to every operational table**

Tables that get `tenant_id NOT NULL` (one Alembic migration, `0038_tenancy`):

`users`, `riders`, `rider_shifts`, `rider_documents`, `rider_disputes`,
`rider_moderation_log`, `deliveries`, `delivery_events`, `delivery_stops`,
`regions`, `saved_places`, `notifications`, `announcements`, `device_tokens`,
`call_sessions`, `call_events`, `demand_cells`, `api_keys`,
`developer_accounts`, `payment_methods`, `payments`, `payouts`,
`waitlist_entries`, `email_verifications`, and the marketplace tables if kept.

`platform_settings` → **`tenant_settings`**, one row *per tenant*, not a
singleton. This is a real refactor: `modules/platform/service.py` currently
caches a single settings row and every service reads it. It becomes
`settings_for(tenant_id)` with a per-tenant cache keyed on tenant. The audit
table (`platform_settings_audit`) follows.

Backfill: create one `tenants` row for the existing data, set every
`tenant_id` to it, then `ALTER … SET NOT NULL`. Nothing is lost.

**1.3 Two enforcement layers — do not skip the second**

*Layer 1 (application):* a `ContextVar` `current_tenant_id` set by middleware,
plus a SQLAlchemy `do_orm_execute` event applying `with_loader_criteria` to
every model inheriting a new `TenantScoped` mixin. Repositories stop needing to
remember.

*Layer 2 (database, the real guarantee):* Postgres **Row-Level Security**. Each
tenant table gets `ENABLE ROW LEVEL SECURITY` and a policy
`USING (tenant_id = current_setting('app.tenant_id')::uuid)`. The request-scoped
session issues `SET LOCAL app.tenant_id = …` inside the transaction. The app
connects as a non-superuser role that cannot bypass RLS. A bug in Layer 1 then
returns *zero rows*, not another fleet's rows.

*Guard rail:* a CI test that reflects the schema and **fails** if any table
outside an explicit allowlist (`tenants`, `plans`, alembic version) lacks
`tenant_id` and an RLS policy. This is what stops the next 20 tables from
silently reintroducing the hole.

**1.4 Tenant resolution**

| Caller | Resolved from |
|---|---|
| Fleet console (web) | subdomain `acme.okadadrop.app` → slug, verified against JWT `tid` |
| Rider app | `tid` claim in the JWT, set from `users.tenant_id` at login |
| Partner/API key | `api_keys.tenant_id` |
| Tracking WS / public link | opaque token → delivery → tenant |
| Our admin console | explicit tenant switch, **written to an impersonation audit log** |

Phone numbers are no longer globally unique — a rider can work for two fleets.
Change `users` uniqueness to `UNIQUE (tenant_id, phone)`. This one will bite in
`modules/auth` if missed.

**1.5 Tests**

Extend `tests/conftest.py` with a two-tenant fixture. Add
`tests/test_tenant_isolation.py`: for every list/read endpoint, tenant B's token
must not see tenant A's row (expect 404, not 403 — don't leak existence). Add
isolation assertions to the existing `test_deliveries`, `test_dispatch`,
`test_partner_api`, `test_riders`, `test_payouts` suites.

---

### Phase 2 — Get out of the money path · ~1–2 weeks

This is the phase that actually removes the legal exposure. Until it ships, the
pivot is cosmetic.

**2.1 Stop collecting fares.** `PaymentMethod.CASH` becomes the only
first-class flow: the rider marks cash collected, the amount is recorded as a
**bookkeeping fact for the fleet**, and no money moves through us. The Paystack
*collection* path (`modules/payments`, `payments_webhook_router`) goes behind
`FEATURE_PLATFORM_PAYMENTS=false`, off by default.

**2.2 Stop paying riders.** `modules/payouts` — Paystack transfers out of our
balance — is disabled entirely. It is replaced by **earnings reports**: per-rider
totals over a date range, exportable as CSV, with a "mark as paid" flag the
*fleet* sets. `rider_shifts` stays and becomes the fleet's wage ledger, not ours.
The launch hourly-pay incentive (currently *our* spend) becomes a per-tenant
setting describing *their* pay policy.

**2.3 Optional module: bring-your-own Paystack.** Later, sell online
collection as a feature where the tenant stores **their own** Paystack secret
key (encrypted at rest, `pgcrypto` or app-level envelope encryption with a KMS
key). Funds settle to *their* account; we never take custody. Ship only after
counsel confirms holding a tenant's PSP credentials doesn't itself constitute
payment services — if in doubt, use Paystack OAuth/Connect-style delegation
instead of storing raw keys.

**2.4 Delete the fare authority.** Pricing stops being "our rate card" and
becomes "the tenant's rate card" — `pricing` reads `tenant_settings`. We never
set a price a Ghanaian consumer pays; the fleet does.

---

### Phase 3 — Billing: how we actually get paid · ~1–2 weeks

**3.1 Stripe Billing**, USD, invoiced to the fleet company.

```
plans:        id, name, monthly_price_usd, included_dispatches,
              overage_per_dispatch_usd, max_active_riders, features (jsonb)
usage_events: id, tenant_id, kind (DISPATCH_COMPLETED), delivery_id,
              occurred_at, billed_at, stripe_event_id
```

A dispatch is metered **on completion**, not on creation — never bill a fleet
for a job that failed. Nightly Celery beat task aggregates unbilled
`usage_events` → Stripe meter events → monthly invoice. `stripe_event_id` +
a unique index on `delivery_id` per kind gives idempotency.

**3.2 Entitlements.** A `require_feature("api_access")` /
`require_capacity("active_riders")` dependency reads the tenant's plan. Do this
now, not later — retrofitting entitlement checks into 30 routers is miserable.

**3.3 Dunning that never strands a package.** `PAST_DUE` → console goes
read-only and a banner appears, **but dispatch and tracking keep working** for a
14-day grace period. Suspension after that blocks *new* bookings only; deliveries
already in flight always complete. A fleet whose customers' parcels are stranded
because of an invoice dispute will never renew, and word travels fast in a small
market.

**3.4 Pricing to launch with** (revisit after 3 tenants):
- **Starter** — $99/mo, up to 10 active riders, 1,000 dispatches, then $0.15
- **Growth** — $249/mo, up to 40 riders, 5,000 dispatches, then $0.10, API access
- **Design partner** — $0 for 90 days in exchange for weekly feedback + a
  named reference. Cap at two fleets.

USD prices to a Ghanaian SME are a real objection — see §6.3 on FX and
withholding tax before quoting anyone.

---

### Phase 4 — The product a fleet owner actually buys · ~3–4 weeks

Nobody buys "a dispatch API". They buy *"I can see where all my riders are and
stop phoning them."* Build the console around that sentence.

**4.1 Fleet console** (`web/app/console`, evolved from `web/app/developers/dashboard`):
- **Live board** — map of every online rider + every open job; drag a job onto a
  rider to assign manually; auto-dispatch toggle per region.
- **Job intake** — manual create, CSV bulk import (their current workflow is a
  WhatsApp list; meet it), and the API for the ones with an e-commerce backend.
- **Exceptions first** — late, failed, unassigned and stuck jobs at the top. The
  console's job is to show what's *wrong*, not to list everything.
- **Riders** — roster, documents/verification (`modules/verification` already
  does this), online history, earnings export (§2.2).
- **Customer comms** — SMS templates on dispatch/arrival, sent under the
  *fleet's* sender ID, not ours.
- **Settings** — their rate card, their service regions, their POD policy,
  their branding.

**4.2 White-label the rider app.** On login, fetch tenant branding (name, logo,
colour) and theme at runtime — `mobile/lib/core/theme` is already tokenised, so
this is a provider that overrides tokens, not a rewrite. The rider sees *their
employer's* brand. Ship as **one** app on Play Store under our US developer
account (a fleet-management tool, which needs no courier licence), with
per-tenant branding at runtime; do per-fleet white-label builds only as a paid
enterprise add-on later. Android first — that's the market.

**4.3 Fleet-branded public tracking.** The link the fleet's customer opens shows
the *fleet's* logo. This is the cheapest, most visible thing we sell; it makes a
small courier look like DHL. Already 80% built in `web/app/track`.

**4.4 Park the consumer surfaces.** Behind `FEATURE_CONSUMER_MARKETPLACE=false`:
the sender booking flow, `stores`, `orders`, `sellers`, `discovery`, `reviews`,
`waitlist`. **Park, don't delete** — the code is an asset if a licensed local
partner ever appears, and deleting it costs a week we don't have. Exclude the
routers from the OpenAPI schema so the public surface reflects what we sell.

---

### Phase 5 — Repositioning the surface · ~1 week

- Rename in product and docs: OkadaDrop (consumer) → **Fleet OS** (or similar).
  The consumer name works against us in a B2B sale.
- Landing page rewritten for a fleet owner: "Dispatch, track and prove every
  delivery. Your riders, your brand, your licence."
- `/developers` docs re-scoped from "book a delivery on our fleet" to "integrate
  your storefront with your own dispatch".
- Every UI string that says "we deliver" → "your fleet delivers". This matters
  legally, not just for tone: our own marketing copy is evidence of what we are.

---

### Phase 6 — Hardening for someone else's business · ~1 week

Once fleets depend on us, an outage is *their* customers' parcels.
- Per-tenant rate limits (`app/core/ratelimit` currently global).
- Audit log for support impersonation — who looked at which tenant, when, why.
- Per-tenant data export (they own their data; say so in the contract and mean
  it) and hard-delete on churn after a retention window.
- Backups with a tested restore, and an uptime page. Enterprise buyers ask.
- The current 1GB droplet (`e615dae`) will not survive multi-tenant load.
  Budget for a managed Postgres with RLS-capable roles and a second worker.

---

## 4. Sequencing

| Weeks | Work | Milestone |
|---|---|---|
| 1–4 | Phase 1 — tenancy + RLS + isolation tests | Two fleets coexist safely |
| 4–5 | Phase 2 — out of the money path | Legal exposure actually removed |
| 5–7 | Phase 3 — Stripe billing + entitlements | We can charge someone |
| 6–9 | Phase 4 — console + white-label + parking | Something a fleet will pay for |
| 9–10 | Phases 5–6 — repositioning + hardening | Ready for design partner #1 |
| parallel | §6 legal work — get counsel started in week 1 | Contracts ready before the first signature |

Phases 4 and 3 overlap; Phase 1 blocks everything. Legal review runs in parallel
from day one because turnaround, not effort, is its bottleneck.

---

## 5. What to cut

Scope discipline matters more than speed here. Explicitly **not** in the pivot:
marketplace/storefront, consumer reviews, rider hourly-wage funding by us,
platform-collected payments, iOS (Android first), multi-country (Ghana only —
`currency`/`timezone` columns exist so we *can*, not so we do), and any AI
features. If a fleet asks for something not on the Phase 4 list, it goes on a
backlog until three fleets have asked for it.

---

## 6. Legal & commercial — where the "zero exposure" claim needs qualifying

The advice in the screenshot is directionally right and the structure is sound.
Three things it overstates. **None of this is legal advice; budget one paid
session with a Ghanaian commercial lawyer and one with a US one.**

**6.1 Data protection does not vanish.** Ghana's Data Protection Act 2012
(Act 843) applies to processing personal data of people in Ghana — riders'
locations and recipients' names and phone numbers are exactly that — and it
reaches foreign entities processing data of Ghanaian data subjects. Structure it
correctly: **the fleet is the data controller, we are the processor**, acting
only on their documented instructions. Sign a DPA saying so with every tenant.
Then ask counsel specifically whether a non-resident processor must register
with the Data Protection Commission; assume yes until told otherwise, and budget
for it. This is an administrative cost, not a blocker — but it is not zero.

**6.2 The contract has to do real work.** The MSA + Order Form must state,
unambiguously:
- We licence software. We do not transport, handle, or take custody of goods.
- The fleet is the **carrier of record**, holds all required licences and
  insurance, and engages the riders (employee or contractor — their call, their
  liability).
- The fleet **indemnifies** us against claims for lost/damaged goods, road
  accidents, rider employment status, and their own regulatory breaches.
- Our liability is capped at fees paid in the prior 12 months; no liability for
  lost cargo, lost profit, or the fleet's regulatory failures.
- The fleet's customers contract with **the fleet**. The rider app displays the
  *fleet's* terms, not ours.
- We may suspend for non-payment (with the grace period from §3.3) and may use
  aggregated, anonymised operational data.
Have the fleet supply its licence number and insurance certificate at onboarding
and store them on the tenant record (§1.1) — that record is the evidence that we
verified who the operator is.

**6.3 Getting paid across the border is a real friction.** A Ghanaian company
paying a US software vendor in USD faces (a) Bank of Ghana FX documentation for
the remittance, (b) **withholding tax on payments to non-residents** for
technology/royalty-type fees — commonly ~15%, meaning a $249 invoice may net us
~$212, and (c) genuine FX scarcity for small firms. Practical answers: price in
USD but let them pay in GHS at a stated rate; write a gross-up clause so WHT is
their cost, not ours; collect their WHT certificate (they need it, we may need
it for foreign tax credit); and consider a Paystack/Flutterwave GHS collection
account for *our fees only* — that is us being paid, not us intermediating
delivery payments, which is a materially different regulatory question but still
worth asking counsel about.

**6.4 The distribution problem is now the main problem.** Being non-Ghanaian
with no local partner stops blocking the *company* and starts blocking the
*sale*. Fleet owners buy operational software from people they trust. Mitigations
that don't cost equity or control:
- **Two design partners, free for 90 days**, in exchange for weekly calls and a
  named reference. The reference is the asset, not the revenue.
- **A commission-only local sales/ops rep** on a contractor agreement — 10–20%
  of first-year contract value. This buys local presence and trust without a
  nominee shareholder, without ceding the licence, and is reversible.
- **Start where fleets already exist**: sub-fleets serving Bolt Food/Glovo,
  pharmacy chains with own riders, FMCG distributors, e-commerce 3PLs, and
  courier SMEs running dispatch on WhatsApp today. They have the licence, the
  riders and the customers, and the pain.
- **Lead with the public tracking link and the live map.** The demo that sells
  is a fleet owner watching their own riders move on a screen for the first
  time.
- Charge from day 91. A free pilot that never converts taught us nothing.

**6.5 Insurance.** Swap the mental model: we need **tech E&O / professional
liability**, not cargo or motor insurance. Cheap from a US broker, and asking
for it signals to counsel and customers what kind of company this is.

---

## 7. Success criteria

The pivot has worked when, 6 months out:
1. Two or more separate fleets run production dispatch on the platform with
   verified isolation.
2. No delivery fare and no rider wage has passed through any account we control.
3. At least one fleet has paid a real invoice, in full, twice.
4. **Dispatches per tenant per month** is growing — the only metric that
   predicts renewal. Signups do not.
5. A signed MSA + DPA exists with every tenant, and every tenant record carries
   a licence and insurance reference.

---

## 8. Immediate next actions

1. **Decide** on this direction and the name change (§5).
2. **Book the two legal calls** this week — Ghanaian commercial/data counsel and
   a US one for the MSA. They are the long pole.
3. **Start Phase 1.1–1.2**: `tenants` table, `tenant_id` migration, the RLS
   policies, and the CI schema guard. Nothing else is worth building first.
4. **Write the target list**: 20 named Ghanaian fleets, with the owner's name
   and how we reach them. Do this before the console is finished, not after —
   they should shape what gets built in Phase 4.
5. **Park, don't delete**, the consumer surfaces behind feature flags.
