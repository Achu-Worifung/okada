# Go-live: what is left, and whose job it is

Written 6 September 2026, at the end of the ten-slice pivot from OkadaDrop to
Fleet OS. The software is done and verified; almost everything remaining is
paperwork, accounts and decisions that only the company's owner can make.

For **what the code does about each business risk** — the circumventions, and
which of them are actually closed — see [`RISK_LEDGER.md`](RISK_LEDGER.md).
This file is the other half: the things a person does, in the order they have
to happen.

> **This is a research summary, not legal or tax advice.** Every item marked
> **⚖️ confirm** needs a Ghanaian lawyer or tax adviser to sign off before you
> act on it. Sources are listed at the bottom; they were read on 6 September
> 2026 and fee schedules change.

---

## 0. The one decision that gates everything

The pivot was built to avoid needing a Ghanaian legal entity. On the money
path, that worked completely — see the ledger. **On the data-protection path,
it does not.**

Ghana's Data Protection Commission takes the position that a data controller
**not incorporated in Ghana must register as an external company** with the
Office of the Registrar of Companies before it may register as a controller.
And under s.53 of the Data Protection Act 2012 (Act 843), an unregistered
controller is *prohibited from processing personal data* at all — it is an
offence, not a fine-later formality.

Fleet OS unavoidably processes Ghanaian personal data: riders' names and
phone numbers, recipients' names, phone numbers and delivery addresses.

So there are three postures, and you must pick one before the first paying
tenant:

| | Posture | What it costs | What it buys |
|---|---|---|---|
| **A** | **Processor, not controller.** The fleet is the data controller; you process on their documented instructions under a data-processing agreement. Argue no separate registration is due. | A DPA in every contract, and counsel's opinion. Cheapest. | No Ghanaian registration — *if* the DPC accepts it. |
| **B** | **Register as an external company** (Act 992 s.329) and then as a data controller. | ORC registration, a Ghanaian process agent, local tax filings on Ghana-sourced income, and possibly a GIPC/GIPA capital requirement — see the conflict below. | Unambiguous compliance. Also unlocks local payment collection, `.com.gh`, and a local Arkesel account. |
| **C** | **Go through a Ghanaian reseller.** They are the controller and the merchant of record; you are their supplier. | 20–40% of revenue, and possible agency permanent-establishment exposure. | Collapses data protection, VAT, withholding tax and collection in one move. |

**⚖️ confirm — the specific question to put to counsel.** Sources conflict on
whether an external company faces a minimum capital requirement. One states
GIPC requires external companies, liaison and representative offices to invest
US$500,000 as a wholly foreign company; the GIPA Act 2026 (Act 1173) is
reported to have *eliminated* minimum capital for non-trading wholly
foreign-owned entities while halving the trading threshold to 500,000 and
requiring it in cash. Which of those applies to a software company registering
solely to satisfy the DPC is the question that decides whether posture B costs
a few thousand dollars or half a million. **Ask it before anything else on this
page.**

My recommendation: **pursue A, price B.** Get counsel's written view on the
processor argument, put the DPA in the master services agreement either way,
and know what B would cost so the answer doesn't strand you.

---

## 1. Before you can invoice anyone

### 1.1 VAT registration with the GRA — required, and doable remotely ✅

Ghana removed the revenue threshold for non-resident suppliers of electronic
services. There is no small-supplier exemption, and it applies to B2B. You must
register as soon as you commence taxable activity.

The good news: **registration is remote.** Non-residents supplying electronic
or telecommunication services for use in Ghana register through the GRA's
online portal and are issued a TIN. No local entity is needed for this step.

- **You need:** company incorporation documents from your home jurisdiction,
  director identification, a business address, contact details, and bank
  details for remittance.
- **You then owe:** monthly VAT returns, filed by the end of the following
  month, through the portal.
- **The rate the code already charges:** 15% VAT + 2.5% NHIL + 2.5% GETFund =
  20% effective, all on the same base, itemised as three separate lines.

### 1.2 E-VAT — the finding that changes the invoicing plan ⚠️

This one was not in the original risk register and it is the sharpest thing on
this page.

Ghana's E-VAT mandate, in force from January 2026 with no revenue threshold,
requires **all VAT-registered businesses including non-resident digital
platforms** to issue invoices electronically through a Certified Invoicing
System. It is a **clearance model**: every invoice must be transmitted to the
GRA's Virtual Sales Data Controller (VSDC) and approved *before* it is issued
to the customer. Sources note this is globally unusual — most countries stop at
requiring registration.

**What this means for us.** `invoices.evat_reference` exists on the schema
(`backend/app/modules/billing/models.py`) but is deliberately unwired; the plan
called it "carried but not integrated" because it needed credentials we did not
have. That reasoning is now wrong. Once you are VAT-registered, an invoice that
has not been cleared by the VSDC is not a valid invoice, so **VSDC integration
becomes a blocker on issuing the first one**, not a later refinement.

The schema is ready for it — the field is on the row and no migration is needed
— but the integration is unbuilt. Treat it as the first engineering task after
you have GRA credentials, and see §6.

### 1.3 Withholding tax characterisation ⚖️ confirm

A Ghanaian company paying a non-resident for services withholds at source and
remits to the GRA, handing you a certificate. Whether Fleet OS subscription
revenue is a **royalty (15%)**, a **service fee (20%)** or a
**management/technical fee (25%)** is genuinely arguable — a ten-point spread on
every invoice.

The code does not guess: `plans.wht_rate_bps` is per-plan data and
`plans.gross_up` decides whether the withholding is the fleet's cost or yours.
**Get the characterisation in writing from a Ghanaian tax adviser, then set the
column once.** Until then every revenue projection has a ±10% error bar.

---

## 2. Accounts and credentials

Everything here is a signup, not a registration. None of it needs a lawyer.

| # | Account | Why | Documents | Notes |
|---|---|---|---|---|
| 2.1 | **Arkesel** (or mNotify / Hellio as second quote) | The SMS aggregator that took provider cost from ~$0.33 to ~$0.004 a delivery | Business registration details for the sender ID | See the correction below |
| 2.2 | **Sender ID** on that account | So a fleet's recipients see a name, not a shortcode | Brand name ≤ 11 characters, business registration details | Operator-level approval, **days not weeks** |
| 2.3 | **LocationIQ** | The paid geocode escalation, only on a low-confidence miss | Email signup | 5,000 req/day free — free at your volume |
| 2.4 | **Twilio** | Retained for non-Ghana numbers, failover, and masked calling on Pro tiers | Existing | Must *not* be the default; a test enforces this |
| 2.5 | **Google Maps** | Optional, per-tenant, opt-in only | Billing account | Leave unset; the cascade works without it |
| 2.6 | **Firebase / FCM** | Rider push. Riders only — recipients have no app | Existing | Free at any plausible volume |
| 2.7 | **DigitalOcean** | Droplet + App Platform + Spaces + Container Registry | Existing | The web tier is now a Node service, not a static site — see §4 |
| 2.8 | **Business bank account able to receive international wires** | The whole of the payment plan (risk B1) rests on this | Existing | Confirm your bank accepts inbound wires from Ghana without extra documentation |

**⚠️ Correction to the plan, from checking rather than assuming.** The plan
said Ghanaian sender-ID approval takes roughly four weeks and treated it as an
onboarding gate. Arkesel's own documentation says approval is an
**operator-level** step taking **a few business days**, and that the NCA does
not require the business to register a sender ID with the regulator. The
four-week figure appears to be wrong. The tenant record still carries
`sms_sender_id_status` (`NONE | PENDING | APPROVED | REJECTED`) and the console
still shows it, which is right either way — but onboarding copy promising four
weeks should be softened.

**⚖️ the one genuinely open question here.** Whether **Arkesel will open an
account to a non-Ghanaian entity**, and whether the networks will approve a
sender ID for one, is unverified. It matters because it decides whether the
Growth/Pro "managed SMS allowance" tiers can exist at all:

- If **yes** — everything ships as designed.
- If **no** — bring-your-own credentials becomes the *only* model. Every tenant
  uses their own Arkesel account under their own Ghanaian registration. The
  code already supports this fully (encrypted per-tenant credentials in
  `tenant_settings`), so it is a **pricing change, not a code change**: the
  managed-SMS line comes out of Growth and Pro.

This is one phone call or support ticket to Arkesel. Make it early — it is the
cheapest unknown on this page and it changes the pricing table.

---

## 3. Domains

**Buy a generic TLD, not `.com.gh`.** Sources conflict on whether `.com.gh`
accepts a business registration from any country or requires the domain
administrator to be located in Ghana with a Ghanaian company registration. It
is not worth resolving: a `.gh` domain is marketing polish, and taking a
dependency on Ghanaian registration for it would put a second local-presence
requirement in the path for no operational gain. If you later take posture B,
register `.com.gh` then as a redirect.

What you need:

| Domain | Purpose | Notes |
|---|---|---|
| **Apex** (e.g. `fleetos.app`) | Marketing site, pricing, `/admin` ops console | `/admin` is deliberately on the apex, not a subdomain, so no tenant slug can ever collide with it |
| **Wildcard** `*.<apex>` | Every tenant console and branded tracking link — `acme.<apex>/console`, `acme.<apex>/track/{id}` | **Required.** The whole white-label story depends on it |
| **Wildcard TLS certificate** | Same | Let's Encrypt DNS-01 challenge, or App Platform's managed certificate |

Then set `CONSOLE_BASE_DOMAIN` (web) and `console_base_domain` (backend). The
backend falls back to today's single-domain `?id=` tracking links when it is
empty, so nothing breaks before you set it — but until you do, recipients get
links on the apex rather than the fleet's own subdomain, and A9 is only half
closed.

**Also still to change:** `web/content/site.ts` has `site.url` pointing at
`okadadrop.com`. It is one line and it is in §6.

---

## 4. Deployment

The web tier changed shape in Slice 8 and the deployment config knows it, but
the resources do not exist yet.

- `.do/app.yaml` moved from `static_sites:` to `services:` with
  `run_command: npm start`, `http_port: 3000` and a health check. **This is the
  one irreversible cost of the pivot's web plan**: a free CDN tier with nothing
  to patch becomes a Node process you pay for and maintain. It buys subdomain
  tenancy, server-side branding and a session token JavaScript cannot read.
- Add the wildcard domain to the app spec.
- Set the runtime variables: `API_BASE_URL` (may be the cluster-internal
  address, so proxy traffic never leaves the VPC), `CONSOLE_BASE_DOMAIN`,
  `SESSION_SECRET`.
- Set `CREDENTIALS_KEY` on the backend. The app **refuses to start in
  production** if it is unset while any encrypted tenant credential holds a
  value — that is deliberate, and it is the failure mode you want.
- Confirm the app connects to Postgres as a **non-superuser**. Row-level
  security is `FORCE`d, but superusers and `BYPASSRLS` roles still bypass it.
  `main.py`'s lifespan already queries `pg_roles` and refuses to boot in
  production if the connecting role is either. Do not work around it.
- Set `DO_DEPLOY_ENABLED = true` (repository variable) when you actually want
  the workflows to fire. See [`DEPLOYMENT.md`](DEPLOYMENT.md).

---

## 5. Contracts and pricing, before the first tenant

| # | Item | Why |
|---|---|---|
| 5.1 | **Master services agreement** | The document that makes you the software vendor and the fleet the courier. It is also evidence: risk A9 is about what kind of company you appear to be |
| 5.2 | **Data-processing agreement**, inside the MSA | Names the fleet as controller and you as processor. Required for posture A; good practice under B and C anyway |
| 5.3 | **The quarterly FX re-index clause** | Prices are GHS-native, so cedi depreciation cuts your real revenue directly. `plans.fx_reference_rate` and `fx_reviewed_at` exist so a re-index is a data change plus a contractual notice. Name the published Bank of Ghana rate and the review cadence in the contract, or you cannot use them |
| 5.4 | **Supported hours** | Ghanaian fleets run roughly 6am–10pm local, in a timezone you are not in (risk E2). Put the hours you actually support in the contract before the first tenant, not after the first 5am call |
| 5.5 | **Re-derive every price** | The seeded GH₵600 / 1,500 / 4,000 / 9,000 are **placeholders**. Re-run them against your signed Arkesel rate, the real cost of the Node tier, and the WHT characterisation from §1.3. Do not sign a design partner on placeholder numbers |
| 5.6 | **Design-partner terms** | Two slots, free for 90 days in exchange for weekly calls and a named reference, then a paid tier. **Charge from day 91** — a free pilot that never converts taught you nothing |
| 5.7 | **Courier licence and insurance evidence** | `tenants.courier_licence_ref`, `licence_expires_at` and `insurance_ref` exist to hold it. Collect it at onboarding — it is the paper trail that the *fleet* is the licensed operator |

---

## 6. Engineering that is left

Small, and none of it blocks a demo. In the order I would take it:

| # | Item | Why it matters |
|---|---|---|
| 6.1 | **Open a pull request so CI runs** | `.github/workflows/ci.yml` triggers only on `pull_request` and pushes to `master`. None of the 20 commits on this branch has ever been checked by CI. Everything was verified locally against real PostgreSQL 16 — but that is not the same guarantee, and the branch has a known latent issue: CI's `migrations` job downgrades to base, and `0038` deliberately raises `NotImplementedError`. The fix (downgrade to the pivot floor, not base) is specified but the job has never run to prove it |
| 6.2 | **E-VAT / VSDC integration** | Per §1.2 this is now a blocker on issuing a compliant invoice, not a nice-to-have. Needs GRA credentials first |
| 6.3 | **The rider app still names us** — 15 files under `mobile/lib` | Slice 10 closed the recipient's leak. A rider opening a white-labelled fleet's app and seeing *OkadaDrop* is the same defect (A9), just one audience over. Out of scope on this branch by decision, not by oversight |
| 6.4 | **`site.url` is still `okadadrop.com`** and prices are placeholders | One line and one seed file, but both are wrong in production |
| 6.5 | **The login SMS should name the fleet** | The delivery SMS now does; the OTP still says a generic *"Your login code is…"*. Better than naming us, but not white-label |
| 6.6 | **One Playwright smoke test** | Login → board → create a job → see it on the map. 687 tests cover units and isolation; nothing covers the click-path a demo takes |

---

## 7. Consolidated document checklist

Everything you will be asked for, in one place:

**From your existing company**
- Certificate of incorporation
- Company constitution / articles (certified copy, in English, for an external
  company registration)
- Director identification (passport)
- Proof of business address
- Bank account details able to receive international wires

**Ghana-specific, per posture**
- *Posture A:* counsel's written opinion on the processor argument; a DPA in
  every MSA
- *Posture B:* everything above, plus a **Ghanaian process agent** — a named
  person with a Ghanaian address authorised to accept service of process — plus
  the ORC external-company filing within 28 days of establishing a local
  presence, plus DPC controller registration (certificate valid **two years**,
  renewable)
- *Posture C:* a reseller agreement, and counsel's view on agency permanent
  establishment

**Tax**
- GRA non-resident VAT registration → TIN
- Monthly VAT returns thereafter
- A place to file the WHT certificates tenants send you —
  `payments_received.wht_certificate_ref` records the reference, but you keep
  the paper

**Per tenant, at onboarding**
- Courier licence reference and expiry
- Insurance reference
- Signed MSA + DPA
- Their Arkesel account and sender ID (on Starter, or if §2's open question
  resolves badly, on every tier)

---

## Sources

Read 6 September 2026. Fee schedules and legislation change; re-check before
acting.

- [Ghana Data Protection Commission — Registration](https://dataprotection.org.gh/registration/)
- [DLA Piper — Registration in Ghana](https://www.dlapiperdataprotection.com/index.html?t=registration&c=GH)
- [Data Protection Act, 2012 (Act 843)](https://www.dataprotection.org.gh/data-protection-act)
- [Companies Act, 2019 (Act 992)](https://gipc.gov.gh/wp-content/uploads/2023/04/COMPANIES-ACT-2019-ACT-992.pdf)
- [Registering an External Company, Liaison or Representative Office in Ghana](https://firmusadvisory.com/registering-external-company-representative-office-ghana/)
- [The new GIPA Act, 2026 (Act 1173) — FAQ for foreign investors](https://www.mondaq.com/corporate-and-company-law/1830782/the-new-ghana-investment-promotion-authority-gipa-act-2026-act-1173-the-complete-faq-guide-for-foreign-investors-and-ghanaian-businesses)
- [Deloitte Ghana — Non-resident e-service suppliers to register for VAT](https://www.deloitte.com/gh/en/services/tax/services/non-resident-e-service-suppliers-to-register-for-vat.html)
- [Fonoa — Ghana VAT rules for digital businesses: e-invoicing now required](https://www.fonoa.com/resources/blog/ghana-e-vat-e-invoicing-2026)
- [VATupdate — Ghana E-Invoicing 2026: key E-VAT mandate rules for local and non-resident businesses](https://www.vatupdate.com/2025/12/17/ghana-e-invoicing-2026-key-e-vat-mandate-rules-for-local-and-non-resident-businesses/)
- [Arkesel — How to send bulk SMS with your sender ID](https://arkesel.com/how-to-send-bulk-sms-with-your-sender-id/)
- [Arkesel — Is bulk SMS legal in Ghana? Requirements & NCA compliance](https://arkesel.com/legal-and-regulatory-policies-of-bulk-sms-in-ghana/)
- [GHNIC — .gh domain registration](https://www.ghana.com/ghnic/)
