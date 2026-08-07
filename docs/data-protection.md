# Data Protection — Ghana DPC registration readiness

> **Status: working reference, not legal advice.** This document prepares the
> facts you need to register OkadaDrop as a **data controller** with Ghana's
> **Data Protection Commission (DPC)** under the **Data Protection Act, 2012
> (Act 843)**. Have it reviewed by a Ghanaian data-protection lawyer, and fill
> in every `⟨…⟩` placeholder with real details, before you file or publish.

The registration itself is an administrative filing on the DPC portal
(<https://www.dataprotection.org.gh>) — it needs your certificate of
incorporation, the controller's contact details, a Data Protection Supervisor
(officer), and a description of your processing, plus the registration fee.
Registration must be **renewed every two years**. This repo can't submit that
for you; what it *does* give you is a system that already implements most of
what the application declares, plus the completed Record of Processing below.

---

## 1. Who is registering (fill in before filing)

| Field | Value |
| --- | --- |
| Registered entity name | ⟨legal company name, as incorporated⟩ |
| Company registration no. | ⟨RGD number⟩ |
| Registered address | ⟨registered office address⟩ |
| Data Protection Supervisor (officer) | ⟨name / title⟩ |
| Data protection contact email | ⟨e.g. privacy@okadadrop.com — currently the policies point at support⟩ |
| DPC registration no. | ⟨assigned by the DPC on approval — publish it in the privacy policy once issued⟩ |

These map directly to code that still says only "OkadaDrop":

- `web/app/privacy/page.tsx` — no controller entity, DPO, or DPC number.
- `mobile/lib/features/support/domain/legal_content.dart` — same, and its own
  `TODO` already flags that placeholder company/contact details must be replaced
  and the wording lawyer-reviewed before launch.

Once you provide the entity name, DPO contact, and (later) the DPC number, these
can be wired into both privacy policies.

---

## 2. Record of Processing Activities (RoPA)

The DPC application asks what personal data you process, why, who receives it,
and how long you keep it. The following is derived from the actual data model —
keep it in step with the schema.

### Categories of data subjects
- **Senders** — people booking deliveries.
- **Riders** — independent motorbike couriers.
- **Recipients** — third parties a sender enters for a delivery (name + phone).

### Categories of personal data

| Data | Where it lives | Notes |
| --- | --- | --- |
| Phone number (sign-in identifier) | `users.phone` | Verified by SMS OTP. |
| Name, avatar initial | `users.name`, `users.avatar_initial` | Optional profile. |
| Role, ban/moderation state | `users.role`, `users.is_banned`, `ban_reason`, `banned_at` | |
| Terms acceptance (version + timestamp) | `users.terms_accepted_version/_at` | Consent audit trail (migration `0018`). |
| Delivery details — pickup/drop-off addresses, package, fare, status timestamps | deliveries tables | The record of the job. |
| **Recipient** name + phone | delivery record | Sender attests they have the recipient's consent (Terms → "Booking a delivery"). |
| Device **location** | rider location store / traces | Rider location only while a delivery is active; public map is **coarsened to a ~200 m grid** (`backend/app/modules/riders/privacy.py`). |
| **Rider verification documents** — Ghana Card, licence, plate, selfie, expiry dates | `rider_documents` (`type`, `file_path`, `expires_at`) | Special-category / identity data — highest sensitivity. Files stored by path, cascade-deleted with the user. |
| Payment references | via Paystack | Full card/MoMo PIN **never** stored (Terms + policy). |
| Push notification token | device token | For delivery status pushes (FCM). |

### Purposes of processing
Matching a delivery to a nearby rider and pricing by distance; live tracking;
payment settlement and rider payouts; rider identity verification; safety, fraud
and abuse prevention; support and dispute handling. **No selling of personal
data; no advertising use** (stated in both policies).

### Recipients / processors
| Processor | Purpose | Location |
| --- | --- | --- |
| Paystack | Payment processing | ⟨confirm data-processing terms & location⟩ |
| Firebase Cloud Messaging (Google) | Push notifications | Outside Ghana |
| Hosting provider | Application hosting | ⟨confirm region⟩ |
| Mapping provider | Geocoding / routing | ⟨confirm⟩ |

### Retention
- Delivery records: **7 years** (financial records).
- Live location traces: **90 days**, then deleted.
- On account deletion: profile + delivery history removed, except records
  legally required to be kept. Enforced by `DELETE /users/me`
  (`backend/app/modules/users/{router,service}.py`); rider documents
  cascade-delete via the `rider_documents.user_id` FK `ondelete="CASCADE"`.

### Cross-border transfers
FCM and possibly hosting/mapping/Paystack process data **outside Ghana**. Act 843
restricts foreign transfers of personal data. **Action:** confirm each
processor's region, put a data-processing agreement in place with each, and
disclose the transfer explicitly in the privacy policy.

---

## 3. Compliance checklist

| Requirement (Act 843) | Status | Evidence / gap |
| --- | --- | --- |
| Register as data controller with the DPC | ☐ **To do** | External filing — see §1. |
| Lawful basis + purpose specification | ✅ In place | Purposes stated in both policies. |
| Consent captured and recorded | ✅ In place | Signup consent gate + `terms_accepted_version/_at`. |
| Privacy policy published (app + web) | ✅ In place | `/privacy`, `legal_content.dart`. Needs controller identity added. |
| Controller identity + DPO published | ☐ **Gap** | No entity name / DPO / DPC number in policies — §1. |
| Right of access (data subject request) | ⚠️ Partial | Promised via email; **no self-serve export** — currently a manual process. |
| Right to rectification | ✅ In place | Profile edit in-app; `PATCH` on user. |
| Right to erasure | ✅ In place | `DELETE /users/me` + document cascade. |
| Data minimisation | ✅ In place | Masked recipient phone to rider; location fuzzing. |
| Security safeguards | ✅ In place | TLS in transit, OTP auth, least-privilege access (stated). |
| Retention limits | ✅ In place | 7 yr / 90 d, enforced on deletion. |
| Cross-border transfer safeguards | ☐ **Gap** | Processors abroad; needs DPAs + disclosure — §2. |
| Data-breach notification process | ☐ **Gap** | Not documented — see §4. |

---

## 4. Data-breach notification (to be written)

Act 843 requires the controller to notify the DPC (and affected data subjects)
of a breach. Define and document, before launch:
- Who is notified internally and how a breach is triaged.
- The DPC notification path and timeline.
- How affected users are told.
- Where breaches are logged.

---

## 5. Outstanding decisions (need input to finish)

1. **Legal entity name + registered address** — to publish as the controller.
2. **Data Protection Supervisor** — name/title + a dedicated privacy contact
   (the policies currently route everything through support).
3. **DPC registration number** — publish once issued.
4. **Processor regions + DPAs** — Paystack, hosting, mapping, FCM.
5. **Self-serve data export** — decide whether to build a subject-access export
   endpoint or keep it a manual, logged process.
6. **Breach process** — §4.

Provide items 1–3 and the code-side wiring (controller identity, DPO contact,
DPC-number slot in `web/app/privacy/page.tsx` and `legal_content.dart`, plus a
cross-border-transfer clause) can be completed.
