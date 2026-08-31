# B2B Pivot — Risk Register

Companion to `B2B_PIVOT_PLAN.md`. Researched 2026-08-31. Severity is my read of
*impact × likelihood* for a solo founder with no local entity.

> **Not legal or tax advice.** Every item in §A and §B is a question for
> Ghanaian counsel, not a conclusion. Sources are listed at the end.

**The four that would change the plan:**

1. **C1 — the unit economics are negative as priced.** Twilio SMS to Ghana is
   ~$0.147/message and Google Maps Places Details is $17/1,000. At ~$0.33
   variable cost per delivery against $0.05–0.15 of revenue, every plan in the
   pivot doc loses money on every dispatch.
2. **B1 — Ghanaian cards routinely cannot pay foreign SaaS.** Banks disable
   international online payments by default and the setting resets. Stripe
   card-on-file billing to a Ghanaian SME will fail repeatedly.
3. **A1 — "foreign data controller" may drag you into an external company
   registration**, which requires a Ghana-resident local manager — the local
   presence the pivot was meant to avoid.
4. **A4 — Ghana VAT on non-resident digital services has a zero threshold.**
   You are expected to register with the GRA, charge VAT on B2B sales, and issue
   e-invoices through a certified system, from your first cedi.

---

## A. Ghana regulatory

### A1 · DPC registration may force an external company · **HIGH**
The Data Protection Commission's own registration guidance covers data
processors and foreign companies, and states that **a data controller not
incorporated in Ghana must register as an external company**. Foreign companies
collecting or processing personal data originating from Ghana, or using
processors/equipment in Ghana, are caught. Registering an external company in
Ghana requires a **local manager resident in Ghana** (not necessarily Ghanaian)
plus a power of attorney, and GIPC/GIPA registration for any enterprise with
foreign participation.

*Why it matters:* this is the local-presence problem coming back through a side
door. The whole pivot rests on never needing a person on the ground.

*Mitigations:* (a) be scrupulously a **processor**, not a controller — the fleet
decides purposes and means, you act on documented instructions, and the DPA says
so; (b) confirm with counsel whether processor-only, non-resident status still
triggers registration; (c) if it does, a **resident manager** is a far weaker
requirement than a co-founder or shareholder — a lawyer or corporate services
firm can hold that role; (d) certificates are valid 2 years and must be renewed.

*Silver lining:* the GIPA Bill 2026 reportedly **removes** the minimum-capital
requirement for non-trading wholly foreign-owned entities (previously
$500,000). If you ever do need a Ghanaian entity, that barrier has just fallen.

### A2 · Pending legislation extends jurisdiction and may require a local representative · **HIGH**
Government is developing a new Data Protection Bill covering AI, automated
decision-making and cross-border transfers. Commentary on the DPC (Amendment)
Bill says it **extends jurisdiction to foreign controllers who offer services to
Ghanaians or monitor their behaviour, requiring local representatives for
large-scale or sensitive processing**.

*Why it matters:* continuous rider GPS is textbook behaviour monitoring, and a
fleet-wide platform is large-scale by any reading. Consultation closed October
2025, so this may land mid-build.

*Mitigation:* track the bill; budget for a local representative; design so that
the *fleet* is the one monitoring its own riders and you merely host.

### A3 · Cross-border transfer restrictions · **MEDIUM**
Act 843 permits transfer only to countries the DPC assesses as providing
adequate protection; otherwise you need consent or contractual mechanisms. Your
production data is presumably on a droplet outside Ghana.

*Mitigation:* transfer clauses in the DPA with each tenant; document the basis;
consider a Ghana or nearby region if a tenant demands it — but do not promise
data residency you cannot deliver on one droplet.

### A4 · Ghana VAT on non-resident digital services — zero threshold · **HIGH**
Ghana removed the registration threshold for non-resident providers of
electronic services. Registration is via the GRA digital services portal (no
physical presence needed), VAT is charged on **both B2B and B2C**, and
registrants fall under the full E-VAT mandate including electronic invoices
through a certified invoicing system. The effective VAT rate dropped from ~21.9%
to **20%** on 1 January 2026 under the VAT Act 2025 (Act 1151).

*Why it matters:* your $249 list price becomes ~$299 to the fleet, and you
acquire a filing obligation in a country where you have no accountant. It is
administratively real, not theoretical.

*Mitigation:* price VAT-inclusive so the fleet sees one number; budget for a
Ghanaian tax agent to file; or push the whole problem to a local reseller (A7).

### A5 · Withholding tax, and which bucket you fall in · **MEDIUM**
Royalties to non-residents are withheld at **15%**; services provided by
non-residents at **20%**. Whether a SaaS subscription is a royalty (right to use
software) or a service fee is genuinely arguable and decides a 5-point swing.
Assume **no US–Ghana double tax treaty** relief unless counsel confirms
otherwise — Ghana's treaty network does not include the United States as far as
I can tell, so there is likely no reduced rate and no easy credit path.

*Mitigation:* a gross-up clause so withholding is the fleet's cost; collect
their withholding certificate; get the characterisation in writing before you
quote.

### A6 · Your local sales rep can create a permanent establishment · **HIGH**
This one directly undercuts the mitigation in the plan. Ghana's Income Tax Act
2015 follows the standard dependent-agent test: a non-resident has a PE where an
agent **habitually exercises authority to conclude contracts** on its behalf.
Worse, commentary notes the GRA may deem a PE where the agent lacks that
authority but is **substantially involved in negotiating** the contract. A PE
means Ghanaian corporate tax (25%) on attributable profits, filings, and the
local-presence problem all over again.

*Mitigations:* engage a genuinely **independent** agent acting in the ordinary
course of their own business (the statutory carve-out); give them no authority to
conclude; execute every contract abroad; keep them to introductions and demos,
not negotiation; document the limits in the agreement. Or accept A7 instead.

### A7 · The reseller alternative you should price out · **OPPORTUNITY**
A Ghanaian reseller buying licences wholesale and selling in cedis collapses A4
(they charge local VAT), A5 (domestic payment), A6 (they contract in their own
name), B1 (they collect locally) and much of A1 in one move.

*Cost:* 20–40% of revenue, and you lose the direct customer relationship and the
usage data. *Worth modelling seriously* — it may beat direct sales on
risk-adjusted terms for the first three customers.

### A8 · Payment handling, if you ever touch delivery money · **HIGH if triggered**
Act 987 requires a licence to carry on payment service business; doing so without
one is an offence. This is why Phase 2 is the load-bearing phase.

The "bring-your-own Paystack" idea in the plan needs care: holding a tenant's PSP
secret key may itself raise questions, and likely breaches Paystack's terms on
credential sharing. Prefer OAuth-style delegation or split-settlement subaccounts
where the tenant authorises you without handing over a secret.

### A9 · Verify your tenants are actually licensed · **MEDIUM**
PCSRC licensing requires, among other things, proof of registration or
incorporation **in Ghana**, a Social Security clearance certificate, and
published, traceable delivery procedures across Large/Medium/Small classes.

*Why it matters:* if you onboard an unlicensed operator, your "we only license
software" defence weakens considerably. Collect and diarise the licence number
and expiry on the tenant record — the plan already has the columns; make the
check a hard gate, not a form field.

---

## B. Commercial

### B1 · Your customers may be unable to pay you · **CRITICAL**
Many Ghanaian banks disable international online card payments by default, and
where enabled the setting frequently resets after a few transactions or days.
Recurring USD card billing to a Ghanaian SME is not a reliable collection
mechanism. Stripe also does not support Ghana as a *merchant* country — that
doesn't block you (US entity) but it tells you how the rails are configured.

*Why it matters:* Phase 3 of the plan is built on Stripe subscriptions. The
architecture is fine; the collection method is not.

*Mitigations, roughly in order:* annual or quarterly invoice paid by bank
transfer; a Paystack or Flutterwave **GHS** collection account for your own fees
(you being paid is not you intermediating delivery payments — but confirm with
counsel); mobile money for smaller plans; reseller (A7); Stripe as the ledger
and invoicing system even when cash arrives by another rail.

### B2 · Established competitors already sell this, globally and cheaply · **HIGH**
Onfleet runs roughly $500–$1,150/month, but Shipday, Detrack, Track-POD and
OptimoRoute (from ~$35/driver/month) sit right in your price band and are
available today. A fleet owner who googles "delivery dispatch software" finds
them first.

*Your defensible edge has to be Ghana-specific,* and should be stated on the
landing page: mobile money and **cash reconciliation** (the actual daily pain —
riders carrying cash), local geocoding that works on Ghanaian addresses, cheap
local SMS, offline and low-bandwidth behaviour, GHS pricing, and support in
local hours. "Cheaper Onfleet" is not a business.

### B3 · The market has funded incumbents who will build, not buy · **MEDIUM**
Ghana has ~90+ logistics tech startups. ShaQ Express, YomYom and Boxconn run
their own last-mile operations; **Gigmile took strategic investment from Yango**
in December 2025; **Chowdeck** launched in Accra in May 2025 and hit 1,000 daily
orders within three months.

*Read:* the fleets big enough to pay well are the most likely to have built
in-house or to be VC-funded and building. Your buyer is the mid-tier operator —
20–60 riders, running dispatch on WhatsApp, no engineering team. Confirm that
segment exists in the numbers you need *before* Phase 4.

### B4 · Willingness to pay · **HIGH**
$99–$249/month is meaningful money for a Ghanaian SME, and software subscriptions
compete against hiring another dispatcher. Expect price resistance, requests for
annual discounts in cedis, and long payment cycles.

*Mitigation:* price against a headcount they avoid or losses they stop
(pilferage, failed deliveries, disputed drops), never against competitor SaaS.
Consider a per-rider price, which maps to how they already think.

### B5 · Concentration risk · **HIGH**
With two or three tenants, losing one is a 33–50% revenue cut, and your first
two are free design partners. Do not staff up or take on fixed cost against this
revenue.

### B6 · Your customer can become your competitor · **MEDIUM**
Fleets that grow past a certain size build in-house, taking their workflow
knowledge — which you helped formalise — with them. Mitigate with contract term,
switching cost (their historical data), and by moving up-stack faster than they
can rebuild.

---

## C. Unit economics — the sharpest finding

### C1 · Every plan in the pivot doc loses money per dispatch · **CRITICAL**

Current pricing plans, against current provider costs:

| Cost per delivery | Provider | Rate | Per delivery |
|---|---|---|---|
| Recipient OTP + arrival SMS (2) | Twilio → Ghana | ~$0.1468/msg | **~$0.29** |
| Route distance | Google Distance Matrix | $5.00/1,000 elements | ~$0.005 |
| Pickup + dropoff place details | Google Places Details | $17.00/1,000 | **~$0.034** |
| | | **Total** | **~$0.33** |

Against revenue: the **Growth** plan is $249 for 5,000 included dispatches =
**$0.0498 per dispatch**. Variable cost is ~6.6× revenue. A tenant using its full
allowance costs about **$1,650** in providers against **$249** of subscription.
Even the $0.15 Starter overage rate loses money on every message sent.

*This is not a rounding error — it inverts the business.*

**Mitigations, all available:**
- **Use the free geocoding stack you already built.** The README documents a
  Photon + OSRM path ("Use a real geocoder") that removes the Google line
  entirely. Make it the default for tenants and keep Google as a paid tier.
- **Drop Twilio for Ghanaian SMS.** Local aggregators (Arkesel, Hellio and
  similar) price A2P SMS in Ghana far below $0.147, and Twilio's rate is the
  single largest cost in the table.
- **Make SMS and Maps bring-your-own-credentials per tenant.** The cost then
  sits with the fleet, where it belongs, and your margin stops depending on
  their message volume. This is the cleanest fix and fits the vendor posture.
- **Meter SMS as an explicit pass-through line item** rather than bundling it.
- **Prefer WhatsApp templates or push** over SMS where the recipient has the app.

Re-derive every price in Phase 3 *after* fixing this. Do not sign a design
partner on the current numbers.

### C2 · Masked calling has the same shape · **MEDIUM**
Twilio Proxy sessions for rider↔recipient calls carry per-minute Ghana voice
costs on your account. Same fix: per-tenant credentials or a metered
pass-through, or make it a paid add-on.

### C3 · SMS sender ID approval is a 4-week onboarding gate · **MEDIUM**
Ghanaian sender IDs need approval from the mobile networks (max 11 characters,
no names resembling a bank or a network), with roughly **4 weeks** turnaround.

*Why it matters:* you cannot send under a new tenant's brand on day one. Build
onboarding to start the sender-ID application at contract signature and fall
back to a generic ID meanwhile — and tell the fleet up front, so it isn't a
first-week disappointment.

### C4 · Infrastructure floor · **MEDIUM**
The 1GB droplet tuned in `e615dae` will not carry multi-tenant load. Managed
Postgres with RLS-capable roles, Redis, and a second worker is realistically
$100–200/month before a single tenant pays — against $0 revenue during the free
design-partner period.

---

## D. Technical — specific to this codebase

### D1 · Redis is not covered by row-level security · **CRITICAL**
`dispatch/offer_store.py` and `riders/location_store.py` keep live offers and
rider positions in Redis. **RLS protects Postgres only.** Unless every key is
tenant-namespaced, one fleet's live rider coordinates are readable through
another's session, and the database-level guarantee gives false confidence.

*Fix:* prefix every key with the tenant id, assert the prefix in the store layer,
and add an isolation test that writes as tenant A and reads as tenant B.

### D2 · Background tasks have no tenant context · **CRITICAL**
`dispatch/tasks.py`, `riders/tasks.py` and `api_keys/tasks.py` run outside a
request. With RLS on and no `app.tenant_id` set, queries return **zero rows** and
the task silently succeeds having done nothing — the dormant-rider sweep stops
sweeping, webhooks stop firing, and nothing errors.

*Fix:* every task takes an explicit `tenant_id`, sets the GUC in its own
transaction, and the beat schedule fans out per tenant. Add a test asserting a
task raises rather than no-ops when tenant context is missing.

### D3 · Connection pooling will leak tenant context · **HIGH**
With PgBouncer in transaction mode, a session-level `SET app.tenant_id` persists
on the pooled connection and the **next request inherits the previous tenant's
id**. Only `SET LOCAL`, inside an explicit transaction, is safe.

*Fix:* set it in the same transaction as the query, never on connect; add a test
that borrows a connection twice as different tenants.

### D4 · Migrations bypass RLS and will lock tables · **MEDIUM**
Alembic runs as the table owner, which bypasses RLS unless you `FORCE ROW LEVEL
SECURITY`. Separately, adding `tenant_id NOT NULL` across ~40 tables in one
migration takes heavy locks on a live database.

*Fix:* add nullable → backfill in batches → set NOT NULL → add policies, as
separate migrations. Connect the app as a non-owner role that cannot bypass RLS.

### D5 · Phone uniqueness breaks rider login · **HIGH**
`users.phone` is globally unique today. A rider working for two fleets needs a
row per tenant, so it becomes `UNIQUE (tenant_id, phone)`. But OTP login starts
from a phone number **before** a tenant is known — so the auth flow now has to
disambiguate ("which fleet are you signing in to?") or resolve tenant from the
app build. This is a real UX and code change in `modules/auth`, not a
constraint edit.

### D6 · Signed quote tokens are replayable across tenants · **MEDIUM**
`POST /partner/quotes` returns a signed `quote_token` honoured at booking. Unless
the tenant id is inside the signed payload and verified, a token minted under a
cheap tenant's rate card could be redeemed under an expensive one.

### D7 · The settings singleton is a silent money bug · **HIGH**
`platform_settings` is one row and `modules/platform` caches it. Making it
per-tenant means every service that reads settings changes, and **the cache must
be keyed by tenant**. Miss that and one fleet's rate card silently prices another
fleet's deliveries — no error, wrong money, discovered by a customer.

### D8 · Tenant-supplied webhook URLs are an SSRF vector · **MEDIUM**
Partners set `webhook_url`. Multi-tenant means untrusted URLs pointed at your
own infrastructure. Block private ranges, link-local and metadata endpoints;
resolve and pin; cap redirects.

### D9 · Noisy neighbours · **MEDIUM**
One fleet's CSV bulk import can starve dispatch for everyone else on shared
Celery queues. The current rate limiter is global, not per tenant.

*Fix:* per-tenant queues or concurrency caps, and per-tenant rate limits.

### D10 · Support impersonation is the likeliest breach path · **MEDIUM**
Your own admin console needs to cross tenants. That is the one code path that
legitimately bypasses isolation, so it is where a mistake becomes a leak. Make it
explicit, time-boxed, logged with a reason, and visible to the tenant.

### D11 · Data export and deletion on churn · **MEDIUM**
Across ~40 tables, with foreign keys, this is a real feature — and you will have
promised it contractually. Build it in Phase 6, not when the first tenant leaves
angry.

### D12 · Google Play white-label risk · **MEDIUM**
Per-fleet builds risk removal under the repetitive-content and spam policies;
Google's own guidance pushes separate developer profiles per client, and
centralised multi-app accounts are flagged for mass-suspension risk. Low-effort
template apps were a large share of 2024 removals.

*Fix:* one runtime-branded app, as the plan says. But know the trade — the
fleet's brand won't be in the store listing, and some will ask for it. Price
per-fleet builds as enterprise, publish them from the **client's** developer
account, and give each a genuinely distinct listing.

### D13 · The test suite assumes one tenant · **MEDIUM**
40-plus test files and a shared `conftest.py` all assume a single operator.
Reworking fixtures is a bigger slice of Phase 1 than the migration itself.
Budget for it explicitly or Phase 1 slips.

### D14 · Backfilling live production data · **MEDIUM**
Existing deliveries, riders and users must be assigned to tenant #1 without
downtime and without orphaning rows whose FK targets are being altered
concurrently.

---

## E. Execution

### E1 · The plan assumes about three people · **HIGH**
Ten weeks of engineering, a parallel legal workstream, a 20-account sales list,
and support for live fleets is not a solo workload. Either the timeline is 5–6
months, or scope drops.

*Mitigation:* sequence rather than parallelise — legal enquiries (cheap, slow) and
the sales list (cheap, high-information) start now; engineering starts after the
first two customer conversations, so they shape Phase 4.

### E2 · You become on-call for someone else's business · **MEDIUM**
Fleets run roughly 6am–10pm local. An outage strands parcels and reaches you at
hours you have not planned for, in a timezone you are not in. Decide the
supported hours and put them in the contract *before* the first tenant.

### E3 · Parked code rots · **LOW**
Feature-flagged consumer and marketplace modules still carry tests, migrations
and dependencies. Keep their tests running or accept they will not restart
cleanly.

---

## F. Strategic

### F1 · The pivot is still unvalidated · **HIGH**
Neither model has had a paying customer. The pivot removes a legal blocker but
does not prove anyone wants the product. The cheapest possible test costs nothing
and comes first:

**Sell the software you already have, manually, to one fleet.** Give them a
single-tenant deployment, onboard their riders by hand, and charge them
something. If nobody will pay for a hand-run version, multi-tenancy is ten weeks
spent on a hypothesis.

### F2 · Sequencing risk · **MEDIUM**
Phase 1 (tenancy) is the most expensive phase and the *least* validating. The
manual pilot in F1 orders things correctly: proof first, then the platform.

### F3 · Reversibility · **LOW / good**
Parking rather than deleting the consumer surfaces is right, and cheap. Keep it.

---

## Cheapest next tests, in order

1. **One call with a Ghanaian fleet owner.** Do they pay for software today? What
   would they stop doing? This costs an afternoon and reprices everything.
2. **One email to a Ghanaian tax/data lawyer** with three questions: does a
   non-resident *processor* register with the DPC; is a SaaS subscription a
   royalty (15%) or a service (20%); does a commission-only introducer create a
   PE. Fixed-fee opinion.
3. **Ask two fleets how they would actually pay you.** If the answer is "bank
   transfer, quarterly, in cedis", Phase 3 gets simpler and cheaper.
4. **Re-run the cost table (C1) with Photon/OSRM and a local SMS aggregator**
   before setting any price.
5. **Manually onboard one fleet onto the current single-tenant build** and charge
   them. Then build tenancy.

---

## Sources

- Ghana Data Protection Commission — registration: https://dataprotection.org.gh/registration/
- Data Protection Act, 2012 (Act 843): https://dataprotection.org.gh/wp-content/uploads/2025/05/Data-Protection-Act-2012-Act-843.pdf
- New Data Protection Bill / cross-border and AI: https://gna.org.gh/2026/03/govt-to-introduce-new-data-protection-bill-to-regulate-ai-cross-border-data-flows/
- DPC (Amendment) Bill analysis: https://apdigh.org/bills/11-data-protection-commission-amendment-bill/
- External company registration in Ghana: https://firmusadvisory.com/registering-external-company-representative-office-ghana/
- GIPA Bill 2026 / minimum capital removal: https://africandiasporagroup.org/ghana-reforms-stated-capital-requirement/
- GRA e-commerce / non-resident VAT: https://gra.gov.gh/file-and-pay-taxes/e-commerce/
- Deloitte — non-resident e-service suppliers must register for VAT: https://www.deloitte.com/gh/en/services/tax/services/non-resident-e-service-suppliers-to-register-for-vat.html
- Ghana VAT reform 2026 (Act 1151): https://www.crowe.com/gh/news/ghana-vat-reform-2026
- GRA withholding tax: https://gra.gov.gh/domestic-tax/tax-types/withholding-tax/
- Permanent establishment in Ghana: https://www.bdo.com.gh/en-gb/insights/2022/tax/when-is-your-foreign-business-taxable-in-ghana
- Payment Systems and Services Act, 2019 (Act 987): https://www.bog.gov.gh/wp-content/uploads/2019/08/Payment-Systems-and-Services-Act-2019-Act-987-.pdf
- PCSRC licensing requirements: https://pcsrc.gov.gh/licensing-requirements/
- Twilio SMS pricing, Ghana: https://www.twilio.com/en-us/sms/pricing/gh
- Google Maps Platform pricing: https://developers.google.com/maps/billing-and-pricing/pricing
- Onfleet pricing: https://onfleet.com/pricing
- Google Play white-label guidance: https://support.google.com/googleplay/android-developer/answer/15884185
- Bulk SMS / sender ID rules in Ghana: https://arkesel.com/legal-and-regulatory-policies-of-bulk-sms-in-ghana/
- Yango investment in Gigmile: https://www.ecofinagency.com/news-digital/1512-51420-yango-invests-in-ghana-s-gigmile-to-scale-last-mile-delivery-services
- Ghana logistics tech landscape: https://tracxn.com/d/explore/logistics-tech-startups-in-ghana/__Xs4Ut9pGWXfEoWGejeyC5evNvu20wJ-C2EyRHZ5TgAU/companies
