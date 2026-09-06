# Risk ledger: what we avoided, and whether it stayed avoided

The pivot from OkadaDrop to Fleet OS existed to remove three exposures: courier
licensing, sitting in the money path, and a cost base that lost money on every
delivery. This file records, for each risk, **what the circumvention was, how
it was closed in code, and whether it actually holds.**

It is the honest companion to [`GO_LIVE.md`](GO_LIVE.md). That file lists what a
person still has to do; this one lists what the software already does and where
it stops.

Status vocabulary, used strictly:

| | Meaning |
|---|---|
| **Closed** | Implemented, verified against a real cluster, and guarded by a test that was deliberately broken to prove it fails |
| **Closed, contractual** | The code does its part; a document you have not written yet does the rest |
| **Open** | Named, understood, not solved |
| **Accepted** | A cost we decided to carry rather than avoid |

---

## The three findings the pivot turned on

### C1 — every plan lost money on every dispatch · **Closed**

**The problem.** A delivery cost roughly **$0.33** in provider calls — two
Twilio SMS to Ghana at ~$0.147 each, plus Google Places Details for pickup and
dropoff — against $0.05–0.15 of revenue. Six and a half times upside down. No
amount of pricing work fixes a variable cost larger than the price.

**The circumvention.** Not a discount — a different supply chain.

| Line | Was | Is | How |
|---|---|---|---|
| SMS ×2 | Twilio, ~$0.294 | **~$0.004** | `app/providers/sms/arkesel.py` — a Ghanaian aggregator at GHS 0.0219–0.031, ~65× cheaper for the same message to the same handset |
| Geocode ×2 | Google, ~$0.034 | **$0** | Photon + OSRM, already in the repo, now the default rather than the accident |
| Escalation | — | **$0** | LocationIQ, only on a low-confidence miss, free to 5,000/day |
| Repeats | full price each time | **$0** | `geocode_cache`, tenant-scoped — a fleet delivers to the same pharmacy every week and pays once |

**~$0.33 → ~$0.004.** The inversion becomes a rounding error.

**How it is held closed.** `tests/test_provider_cost.py` — and the names are
the specification:

- `test_booking_a_delivery_constructs_nothing_expensive` — a full delivery on
  default settings must never *construct* the Google or Twilio provider. Not
  "must not call" — must not exist. If someone later makes either the default,
  this fails.
- `test_with_every_credential_available_the_default_path_still_picks_the_cheap_one`
  — the harder case: even with every key configured, default is still cheap.
- `test_an_unkeyed_aggregator_does_not_silently_fall_back_to_paying_twilio` —
  the failure mode that would have quietly restored the old cost base.
- `test_two_fleets_get_two_different_providers_in_one_process` — per-tenant
  selection genuinely per-tenant.

**Verified by hand**, not only by test: a delivery run end to end with
`PROVIDERS_LIVE=true` and no Google or Twilio credentials configured anywhere
completes — Photon geocodes, OSRM routes, FCM carries the rider's offer, and
the recipient's handover code goes out through the aggregator.

**What remains:** §2 of `GO_LIVE.md` — whether Arkesel opens an account to a
non-Ghanaian entity. If not, the *managed* SMS tier disappears and every tenant
brings their own credentials. The code already supports that path fully, so it
is a pricing change, not a code change.

---

### B1 — the customer may be unable to pay us · **Closed**

**The problem.** Ghanaian banks disable international online card payments by
default and the setting resets after a few transactions. Recurring foreign card
billing to a Ghanaian SME fails repeatedly.

**The circumvention that does not work, and why it matters.** The obvious fix
is "collect locally through Paystack or Flutterwave in GHS." Researching it
killed it:

- **Paystack Ghana** requires a business registered with Ghanaian regulators,
  settles Ghana merchants in **GHS only**, and offers no USD payout.
- **Flutterwave Ghana** requires incorporation documents, directors' IDs, a
  **Ghana corporate bank account**, an operational Ghanaian address, and a
  **resident permit** where the owner's nationality differs from the country of
  the account.
- **MTN MoMo merchant** requires a Ghanaian business certificate, a Ghana Card
  and a **physical premises inspection**.

So **the constraint is entity, not vendor.** Switching payment provider does
not dodge the local-presence problem; it just moves where you hit it.

**The circumvention that does work.** Do not use a local rail at all. Invoice
in GHS, VAT-inclusive, and collect by international bank transfer; the fleet
does the FX on their side under Bank of Ghana documentation. No card, no reset
setting, no local entity, no PSP anywhere in the path.

**How it is held closed.** The schema separates **what is owed** from **how it
arrived**, so the three postures in `GO_LIVE.md` §0 are a config change and an
adapter, never a refactor:

- `payments_received.rail` — `BANK_TRANSFER | PAYSTACK_GHS | MOBILE_MONEY |
  CARD | RESELLER`. Bank transfer is the default and always available.
- `plans.billing_interval` — quarterly and annual are first-class, not a
  discount tier. Fewer collection events against an unreliable rail is the
  point.
- `tenants.billing_mode = RESELLER` short-circuits invoicing entirely
  (`billing/service.py:96`), because a reseller tenant is billed by nobody here.
- `tests/test_billing_rails.py` asserts an invoice reaches `PAID` through
  `BANK_TRANSFER` **with no PSP object at all**. If that ever needs one, B1 is
  back.

**The subtle part — `PART_PAID` is a first-class state.** A Ghanaian company
paying a non-resident withholds tax at source, so an invoice can be **settled
in full while less than face value arrives**. The shortfall is not a debt; it is
tax paid on your behalf, evidenced by a certificate. `record_payment` treats
`amount + wht_amount_minor` as settled when a `wht_certificate_ref` is present,
and the *same* payment without the certificate stays `PART_PAID`, because then
it is a real shortfall.

**Dunning never strands a package.** `PAST_DUE` makes the console read-only and
shows a banner, but dispatch and tracking keep working for a 14-day grace
period; suspension after that blocks *new* bookings only. A test asserts an
in-flight delivery on a `SUSPENDED` tenant still completes. Collection is
manual by design, so dunning is a reminder workflow — a fleet that has not yet
made a transfer is not a fleet refusing to pay, and treating it as one is how a
small market hears about you.

---

### A9 — we were signing our own name on the fleet's deliveries · **Closed**

**The problem, found during verification rather than planning.**
`deliveries/proof.py` was texting *"Your **OkadaDrop** delivery is on the way.
Track it live: https://okadadrop.com/track?id=…"* to the fleet's customer's
customer, and `calls/service.py` announced *"Your OkadaDrop rider"* on a masked
call. A white-label product that signs its own name on every delivery is not
white-label — and our own marketing copy is evidence of what kind of company we
are, which is the whole of the courier-licensing risk.

**How it is closed.**

- `app/modules/tenants/presentation.py` — one place decides how a fleet
  introduces itself to a stranger. The recipient SMS names the **fleet** and
  links to the **fleet's own host** (`acme.<base>/track/{id}`).
- The tracking payload carries a `fleet` block, read under the tenant the route
  has already bound — no second request, no slug in the URL, so old apex links
  get branded too.
- `web/app/(marketing)/` route group. This was the half that is easy to miss:
  `grep OkadaDrop` on the recipient's rendered page returned **40 hits**, none
  in the body — all in the root layout's metadata, JSON-LD and social links,
  inherited by every route. Moving the apex pages into a route group leaves the
  tracking page outside it with a minimal layout of its own.
- `web/lib/white-label.test.ts` is an import-graph guard: it fails if the
  tracking page ever re-enters the marketing module graph.
- Emails stay ours, deliberately — they go to *fleet operators*, who are our
  customers and know exactly who we are. Only recipient-facing copy is
  white-labelled.

**Verified live:** the SMS reads *"Your Acme Couriers delivery is on the way…"*
and that link opens with no cookie, in the fleet's colours, with no redirect to
a sign-in form. A second fleet gets a different name and a different host.

**What remains:** the rider app still names us in 15 files under `mobile/lib`
(`GO_LIVE.md` §6.3), and the login OTP is generic rather than fleet-named
(§6.5). Both are the same defect one audience over.

---

## The licensing exposure the whole pivot was for

### The money path · **Closed**

Migration `0038_drop_marketplace` deleted the `payouts` table outright. Its own
docstring says why: it moved money out of *our* Paystack balance into a rider's
Mobile Money wallet, and that is *"the single most licence-triggering thing in
the repository: it is what made us the rider's payer and therefore, in
substance, the courier."*

Rider earnings became a report the fleet reads and settles from its own
payroll (`GET /fleet/riders/earnings`, JSON and CSV, plus a `mark-paid` flag
the fleet sets for its own reconciliation). **No money moves through us at any
point.** The launch hourly-pay incentive, which used to be our spend, became a
per-tenant setting describing *their* pay policy.

`payments` survives, parked behind `FEATURE_PLATFORM_PAYMENTS` (off by
default), because a cash amount collected at the door is a bookkeeping fact the
fleet needs.

### The paper trail · **Closed, contractual**

`tenants` carries `courier_licence_ref`, `licence_expires_at` and
`insurance_ref` — the evidence that the *fleet* is the licensed operator. The
columns exist and the console writes them. **Collecting the documents at
onboarding is yours** (`GO_LIVE.md` §5.7).

---

## Tax and data protection

### A4 — VAT · **Accepted, and charged**

Not circumvented, deliberately. Ghana removed the registration threshold for
non-resident suppliers of electronic services and it applies to B2B. We charge
it rather than pretend it away.

The invoice itemises **three lines** — VAT 15%, NHIL 2.5%, GETFund 2.5%, all on
the same base since the 2026 reform ended cascading. That is not decoration:
the reform made NHIL and GETFund **reclaimable as input tax** for the first
time, so a fleet handed a single blended "20%" line cannot reclaim the 5%, and
the first finance person to read one of our invoices will say so.

Rates are **stored on the invoice row at issue, not derived at read time** — an
invoice is a historical document, and recomputing tax from a current rate means
an issued invoice silently changes when the rate does.

**Registration is remote** — no local entity (`GO_LIVE.md` §1.1).

### E-VAT · **Open — and it moved**

`invoices.evat_reference` was carried but not integrated, on the reasoning that
GRA integration needed credentials we did not have. **That reasoning is now
wrong.** Ghana's E-VAT mandate is a clearance model: every invoice must be
transmitted to the GRA's Virtual Sales Data Controller and approved *before* it
is issued. Once VAT-registered, an uncleared invoice is not a valid invoice.

The schema is ready — the field is on the row, no migration needed — but the
integration is unbuilt, and it is now a **blocker on issuing the first
compliant invoice** rather than a later refinement. See `GO_LIVE.md` §1.2.

### A5 — withholding tax · **Accepted, modelled, uncharacterised**

The fleet's obligation, not ours; it requires nothing of us structurally. But it
takes 15–25% off every payment. Whether SaaS revenue is a royalty (15%), a
service (20%) or a technical fee (25%) is genuinely arguable, so
`plans.wht_rate_bps` is per-plan data and `plans.gross_up` decides whose cost it
is. **The code refuses to guess; you need counsel to set it** (`GO_LIVE.md`
§1.3).

### A6 — permanent establishment · **Closed by construction**

No servers, no staff, no agents in Ghana. Note the trade-off: the reseller
posture would collapse B1, A4 and A5 in one move at 20–40% of revenue, but a
reseller acting on your behalf can create *agency* permanent establishment.
`BillingMode.RESELLER` exists so the option is open without being taken.

### A1 — data protection · **Open. This is the one that did not yield**

Ghana's DPC takes the position that a controller not incorporated in Ghana must
register as an **external company** first, and s.53 of Act 843 prohibits an
unregistered controller from processing personal data at all. Fleet OS
unavoidably processes Ghanaian personal data.

The pivot **improves** the position without solving it: you are now arguably a
*processor* acting on the fleet's documented instructions, with the fleet as
controller — a much better place to stand than being the controller yourself.
But that framing only holds if the contract says so, and sources indicate
processors may be required to register too.

**No code fixes this.** It is the single item most likely to force a Ghanaian
presence, and it is the first thing to put to counsel — `GO_LIVE.md` §0 sets
out the three postures and the exact question to ask.

---

## Differentiation, and the things that cost money per use

### B2 — "cheaper Onfleet" is not a business · **Closed, in product**

Onfleet, Shipday, Detrack and OptimoRoute already sell dispatch software
globally and cheaply. The defensible edge has to be Ghana-specific, and the
code carries it rather than the marketing page merely claiming it:

- **GhanaPostGPS digital addresses** (`GA-183-9812`) — the addressing scheme
  Ghanaians actually use, which neither Google nor Photon resolves. Detected by
  pattern in `app/providers/maps/cascade.py`, cached permanently. Shipped as
  **interface and detection only, with no built-in resolver**: there is no
  official public API, only reverse-engineered ones, and putting an unofficial
  government endpoint on the critical path would make its going dark our
  outage. A tenant configures a resolver URL if they have one.
- **The fleet's own address book first.** `saved_places` is tenant-scoped and
  console-created jobs book as the fleet's service account, so that user's saved
  places *are* the fleet's address book — free, and more accurate than any
  provider for the places they deliver to weekly.
- **Cash reconciliation, GHS pricing, local SMS rates, low-bandwidth
  behaviour, support in local hours.** Stated explicitly on the pricing and
  landing pages rather than implied.

### C2 — masked calling · **Closed, by tier**

Twilio Proxy per-minute Ghana voice cost is the clearest per-use spend in the
system, and the fleet supplies its own riders and often already has a way for a
rider to reach a recipient. So it is **off by default**, gated by
`require_feature("masked_calls")` on the upper tiers, or enabled with the
tenant's own Twilio credentials. `tests/test_entitlements.py` asserts a Starter
tenant calling a masked-call endpoint gets a clean **402 naming the tier** —
not a Twilio charge, which is the failure the guard exists to prevent.

402 rather than 403 is deliberate: 403 means "you lack the role, ask your
owner"; 402 means "your plan lacks the feature, upgrade". Two different
remedies, and collapsing them makes both messages useless.

### C3 — sender-ID approval · **Closed, with a correction**

`tenants.sms_sender_id_status` (`NONE | PENDING | APPROVED | REJECTED`) plus
`sms_sender_id_applied_at`; messages fall back to a generic ID meanwhile and
Settings → Comms shows the status.

**Correction from checking rather than assuming:** the plan treated this as a
~four-week onboarding gate. Arkesel's documentation says approval is an
operator-level step taking **a few business days**, and that the NCA does not
require the business to register a sender ID with the regulator. The lifecycle
modelling is right either way; the onboarding copy promising four weeks is not.

### The spend cap · **Closed**

`tenants.monthly_provider_budget_minor` — warn at 80%, hard stop on
non-essential sends at 100%. One tenant importing 5,000 jobs must not spend four
figures of our money overnight.

**The cap degrades comms policy; it never strands a package.** A recipient's
handover OTP and tracking link on a live delivery are essential and always send;
a bulk announcement is not. There is a test in **both** directions — budget
exhausted, announcement suppressed, OTP still delivered.

`usage_events.provider_cost_minor` attributes every SMS, geocode and call
minute to a tenant, so negative margin is visible before the provider invoice
arrives. One meter, two readers — the cap and the invoice can never disagree
about what a fleet used.

---

## Tenancy: the risks where getting it wrong ends the company

A cross-tenant leak between two competing Ghanaian fleets is unrecoverable, so
isolation was built as **two independent layers**, and the weaker one is the
convenient one.

| | Hazard | Closed by |
|---|---|---|
| **D3** | A session-level `SET` persists on a pooled connection, so with PgBouncer the next request inherits the previous tenant's id | `set_config('app.tenant_id', :tid, true)` in an `after_begin` event — **transaction-local**. A test borrows a connection twice as two tenants |
| **D1** | Redis holds live offers and rider positions outside Postgres entirely | Every key prefixed `t:{tenant}:`, asserted in the store layer so a missing tenant crashes rather than writing a global key |
| **D2** | With RLS on and no tenant set, a Celery task matches zero rows and **succeeds having done nothing** | Every task takes an explicit `tenant_id`; beat entries fan out per tenant. A test asserts a task **raises** rather than no-ops |
| **D6** | A quote token minted under a cheap tenant's rate card, redeemed under an expensive one | `tid` inside the signed payload, verified at booking |
| **D9** | Rate limits keyed globally | Key includes the tenant |
| **D10** | Support impersonation is the one path that legitimately crosses tenants | Time-boxed 30 minutes, typed reason required, audited, and **visible to the tenant**. The audit row *authorises* the switch — no live row means the `X-Tenant` header does nothing |

Layer 2 is PostgreSQL row-level security with **`FORCE`** — without it the table
owner bypasses its own policies, and Alembic connects as the owner. That makes
the deployment requirement checkable rather than a document nobody reads:
`main.py`'s lifespan queries `pg_roles` and **refuses to boot in production** if
the connecting role is a superuser or holds `BYPASSRLS`. A silent bypass is the
failure that looks exactly like everything working.

Two pre-existing holes were closed along the way: `WS /track/{delivery_id}`
accepted any valid user JWT plus a delivery id and streamed it without checking
ownership, and `/docs` was unauthenticated in production.

`tests/test_tenant_isolation.py` asserts that for every `/fleet` route, tenant
B gets **404, not 403**, on tenant A's row — 403 confirms the row exists.

---

## What the ledger says overall

Of the exposures the pivot set out to remove:

- **Courier licensing (A9)** — closed in code, contractual on evidence.
- **Sitting in the money path (B1)** — closed completely. No local entity, no
  PSP, and the rail is a data column so the other postures stay one config
  change away.
- **Cost inversion (C1)** — closed, ~80× improvement, guarded by tests that
  fail if anyone reverses it.

Of the exposures that were never going to be removed by code:

- **VAT (A4)** — accepted and charged correctly; registration is remote.
- **E-VAT** — reclassified from "later" to **blocker**. See `GO_LIVE.md` §1.2.
- **Withholding tax (A5)** — modelled, awaiting characterisation.
- **Data protection (A1)** — **the one that did not yield.** It is the item most
  likely to require a Ghanaian registration, and no amount of engineering
  changes that.
