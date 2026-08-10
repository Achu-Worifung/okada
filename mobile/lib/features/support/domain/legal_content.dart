// The bundled legal documents. Plain data so the rendering screen stays dumb.
//
// TODO: have the wording reviewed by a Ghanaian lawyer (and the placeholder
// company/contact details replaced) before launch — this is a working draft
// written to shift risk onto the parties actually performing the transport,
// not legal advice, and some protections (e.g. excluding liability for death
// or personal injury caused by negligence, or overriding a consumer's
// non-excludable statutory rights) are not enforceable however they are
// worded.

/// Version identifier for the current [termsOfService]. Acceptance is recorded
/// against this exact string — server-side on the user's profile and used by
/// the sign-up consent gate — so bump it whenever the terms change materially.
/// Every user is then re-prompted to read and accept the new version at their
/// next sign-in, which is what keeps the acceptance record honest. Keep it in
/// step with [termsOfService.updated].
const termsVersion = '2026-08-09';

class LegalSection {
  const LegalSection(this.heading, this.body);

  final String heading;
  final String body;
}

class LegalDoc {
  const LegalDoc({
    required this.title,
    required this.updated,
    required this.intro,
    required this.sections,
  });

  final String title;
  final String updated;
  final String intro;
  final List<LegalSection> sections;
}

const termsOfService = LegalDoc(
  title: 'Terms of Service',
  updated: 'Last updated: 9 August 2026',
  intro:
      'Welcome to OkadaDrop. These terms are a binding agreement between you and '
      'OkadaDrop, the operator of the OkadaDrop app and platform in Ghana. They '
      'govern how you use the service, and — importantly — they set out who is '
      'responsible when a delivery goes wrong. By creating an account, booking '
      'a delivery, or accepting jobs as a rider you agree to every section '
      'below, so please read them in full before you continue.',
  sections: [
    LegalSection(
      'What OkadaDrop is — and is not',
      'OkadaDrop is a technology platform: it introduces people who want to send '
      'packages ("senders") to independent motorbike riders who choose to '
      'deliver them ("riders"), prices the fare, and passes messages and '
      'payments between them.\n\n'
      'OkadaDrop is not a courier, carrier, transport or logistics company, and '
      'does not itself collect, carry, or deliver any package. The delivery '
      'itself is a contract directly between the sender and the rider who '
      'accepts the job. OkadaDrop is not a party to that contract and does not '
      'take custody of, or responsibility for, any package at any point.',
    ),
    LegalSection(
      'Riders are independent — not our agents',
      'Riders are independent, self-employed providers. They are not employees, '
      'agents, partners or representatives of OkadaDrop, and nothing in these '
      'terms creates an employment, agency, partnership or joint-venture '
      'relationship. OkadaDrop does not direct or control how, when or by what '
      'route a rider performs a delivery. Riders use their own vehicles and are '
      'solely responsible for holding a valid licence, roadworthy vehicle, and '
      'any insurance the law requires. OkadaDrop is not responsible for the acts, '
      'omissions, conduct, delays, or negligence of any rider or sender.',
    ),
    LegalSection(
      'Your account',
      'You sign in with your Ghanaian mobile number, verified by a one-time '
      'code sent by SMS. You are responsible for all activity on your account '
      'and for keeping your device and number secure. You must be at least 18 '
      'years old to use OkadaDrop. One person may act as both a sender and a '
      'rider, but rider access may require additional verification.',
    ),
    LegalSection(
      'Booking a delivery',
      'When you book, you tell us the pickup point, drop-off point(s), what '
      'the package is, and who will receive it. You confirm that the package is '
      'lawfully yours to send, that its contents are described accurately, and '
      'that the recipient details you provide are correct and shared with the '
      'recipient\'s consent. The fare is calculated up front from the route '
      'and shown before you confirm. You are responsible for packaging your '
      'item so it can withstand ordinary transport by motorbike.',
    ),
    LegalSection(
      'Items you must not send',
      'You may not send anything illegal, stolen, dangerous, or fragile beyond '
      'reasonable transport by motorbike — including weapons, illegal drugs, '
      'flammable or explosive materials, live animals, perishables that '
      'cannot survive the trip, cash or bearer instruments, jewellery or other '
      'high-value valuables, or anything requiring a licence or permit you do '
      'not hold. You are fully responsible for anything you send in breach of '
      'this rule and for any loss, fine, injury or damage it causes. Riders may '
      'refuse a package that appears unsafe or prohibited, and OkadaDrop may '
      'suspend or close accounts that break this rule and report unlawful '
      'activity to the authorities.',
    ),
    LegalSection(
      'Assumption of risk',
      'Delivery by motorbike carries inherent risks — traffic, weather, road '
      'conditions, theft, and handling — that no platform can remove. By '
      'sending or carrying a package you accept those risks. Do not send '
      'irreplaceable, sentimental, or high-value items through OkadaDrop; if you '
      'do, you do so entirely at your own risk and are responsible for '
      'arranging your own insurance cover.',
    ),
    LegalSection(
      'Payments and refunds',
      'Deliveries are prepaid in the app via Mobile Money or card, processed '
      'by our payment partner Paystack. OkadaDrop does not store your full payment '
      'details. If a delivery cannot be completed, you may request a refund of '
      'the fare through support; refunds are made at OkadaDrop\'s reasonable '
      'discretion or where the law requires, and a refund of the fare is not an '
      'admission of liability for the value of the package.\n\n'
      'If you report a problem with a completed delivery (see "Reporting a '
      'problem" below) and we decide in your favour, the fare is returned to '
      'the payment method you paid with. Refunds are issued through Paystack '
      'and can take several working days to appear, depending on your bank or '
      'network. A delivery paid in cash cannot be refunded through the app.',
    ),
    LegalSection(
      'Riders and payouts',
      'Riders accept jobs at their own discretion, use their own vehicles, '
      'and are responsible for having the required licences and insurance. '
      'Rider earnings accrue per completed delivery and can be withdrawn to '
      'Mobile Money from the app. OkadaDrop may deduct a service fee from each '
      'fare, shown before a job is accepted. As independent providers, riders '
      'are responsible for their own taxes and statutory contributions.\n\n'
      'A fare is earned when the delivery is completed, but it does not become '
      'withdrawable straight away: it clears after a short holding period, '
      'shown in the app, during which the sender can report a problem. If a '
      'sender reports one, that fare is frozen until we have reviewed it — you '
      'will be told when this happens and when it is settled. If we find in '
      'your favour the fare is released to you; if we find in the sender\'s '
      'favour it is refunded to them and is not paid to you. Where a fare has '
      'already been withdrawn before a report is upheld, the amount is set '
      'against your future earnings.',
    ),
    LegalSection(
      'Cancellations',
      'You can cancel a delivery before a rider picks the package up. Once a '
      'package is picked up the delivery must run to completion or be '
      'resolved through support. Repeated late cancellations may attract a '
      'fee or account review.',
    ),
    LegalSection(
      'The service is provided "as is"',
      'OkadaDrop is provided on an "as is" and "as available" basis. To the '
      'fullest extent permitted by law, we make no warranties or guarantees — '
      'express or implied — that the service will be uninterrupted, error-free, '
      'or that a rider will be available, that any delivery will be picked up '
      'or completed within a given time, or that a package will arrive intact. '
      'Estimated times and fares are indicative, not promises.',
    ),
    LegalSection(
      'Limitation of liability',
      'The transport is performed by independent riders, so responsibility for '
      'loss of, damage to, or delay of a package — and for anything that '
      'happens during a delivery — rests with the rider and sender who are '
      'party to it, not with OkadaDrop.\n\n'
      'To the maximum extent permitted by law, OkadaDrop is not liable for any '
      'indirect, incidental, special, consequential, or punitive loss, or for '
      'loss of profit, data, goodwill, or the value of any package, however it '
      'arises. Where OkadaDrop is found liable despite the above, its total '
      'liability to you for all claims connected with a delivery is limited to '
      'the amount of the fare you paid for that delivery.\n\n'
      'Nothing in these terms excludes or limits liability that cannot lawfully '
      'be excluded — including liability for death or personal injury caused by '
      'our own negligence, for fraud, or for any right you have under mandatory '
      'Ghanaian consumer law.',
    ),
    LegalSection(
      'Your responsibilities and indemnity',
      'You agree to indemnify and hold OkadaDrop, and the person who operates it, '
      'harmless from any claim, demand, loss, fine, or cost (including '
      'reasonable legal fees) arising out of a package you send or carry, '
      'information you provide about a recipient, your breach of these terms, '
      'or your breach of any law. This section survives the closing of your '
      'account.',
    ),
    LegalSection(
      'Reporting a problem with a delivery',
      'A sender can report a problem with a completed delivery — damage, loss, '
      'non-delivery, conduct, or being overcharged — from the delivery in the '
      'app, within the reporting window shown there. Reports made after that '
      'window can still be raised with support, but the fare may already have '
      'been paid out.\n\n'
      'Filing a report freezes that delivery\'s fare while we review it. We '
      'look at what both parties tell us and decide one of two things: the fare '
      'is released to the rider, or it is refunded to the sender. We aim to '
      'decide promptly, and we tell both of you the result. Our decision '
      'concerns the fare only — it is not a judgment on the value of the '
      'package, and it does not stop either of you pursuing the other.',
    ),
    LegalSection(
      'Disputes between senders and riders',
      'Because the delivery is between the sender and the rider, any dispute '
      'about a package — its condition, delay, loss, or the conduct of either '
      'party — is primarily between them. OkadaDrop may, at its discretion, help '
      'the two of you resolve it and may act on our safety rules, but we are '
      'not obliged to intervene and are not responsible for the outcome. '
      'Reviewing a report under "Reporting a problem" decides who the fare '
      'belongs to and nothing more. You release OkadaDrop from claims arising '
      'out of disputes with other users.',
    ),
    LegalSection(
      'Events outside our control',
      'OkadaDrop is not liable for any failure or delay caused by events beyond '
      'its reasonable control — including network or power outages, failures of '
      'payment or mapping partners, accidents, theft, strikes, extreme weather, '
      'or acts of government.',
    ),
    LegalSection(
      'Suspension and ending your account',
      'You can delete your account at any time from the Account screen, which '
      'permanently removes your profile and delivery history. We may suspend '
      'or close accounts that break these terms, abuse riders or senders, or '
      'use the service fraudulently, without liability to you for doing so.',
    ),
    LegalSection(
      'Governing law and disputes',
      'These terms are governed by the laws of the Republic of Ghana, and the '
      'courts of Ghana have jurisdiction over any dispute — without affecting '
      'any mandatory consumer protection you have where you live. Before going '
      'to court, you agree to first raise the issue with us through Help & '
      'Support so we can try to resolve it in good faith.',
    ),
    LegalSection(
      'If part of these terms cannot be enforced',
      'If any part of these terms is held to be invalid or unenforceable, that '
      'part is limited or removed to the least extent necessary and the rest '
      'stays in full force. A delay in enforcing a term is not a waiver of it.',
    ),
    LegalSection(
      'Changes to these terms',
      'We may update these terms as OkadaDrop evolves. When we make a material '
      'change we update the version and ask you to read and accept the new '
      'terms in the app before you continue. Continuing to use OkadaDrop after a '
      'change means you accept the updated terms.',
    ),
    LegalSection(
      'Contact',
      'Questions about these terms? Reach us through Help & Support in the '
      'app.',
    ),
  ],
);

const privacyPolicy = LegalDoc(
  title: 'Privacy Policy',
  updated: 'Last updated: 22 July 2026',
  intro:
      'This policy explains what information OkadaDrop collects, why, and the '
      'choices you have. We collect only what the service needs to move your '
      'package from A to B safely.',
  sections: [
    LegalSection(
      'What we collect',
      'Account details: your phone number (used to sign in) and the name you '
      'give us.\n\n'
      'Delivery details: pickup and drop-off addresses, package description '
      'and size, and the recipient\'s name and phone number that you provide.\n\n'
      'Location: your device location, when you allow it — to set your pickup '
      'point, and, for riders, to match nearby jobs and show live progress to '
      'the sender while a delivery is active.\n\n'
      'Payments: Mobile Money account references and payment status from our '
      'payment partner. We never see or store your full card details or '
      'wallet PIN.\n\n'
      'Device: a push notification token so we can tell you when your '
      'delivery moves.',
    ),
    LegalSection(
      'How we use it',
      'To operate deliveries (matching riders, tracking, notifications), to '
      'process payments and rider payouts, to keep the marketplace safe '
      '(fraud and abuse prevention), and to provide support. We do not sell '
      'your personal information.',
    ),
    LegalSection(
      'Who sees what',
      'Your rider sees the pickup and drop-off addresses, the package '
      'details, and the recipient\'s name and phone number — that is what '
      'lets them deliver and reach the person receiving it. The sender sees '
      'the rider\'s live position during an active delivery. Payment '
      'processing is handled by Paystack under their own privacy policy, and '
      'push notifications are delivered via Firebase Cloud Messaging.',
    ),
    LegalSection(
      'Recipients\' information',
      'When you enter a recipient\'s name and phone number, you confirm you '
      'have their permission to share it with us and the rider for the '
      'purpose of the delivery. We use it only for that delivery and support '
      'around it.',
    ),
    LegalSection(
      'Location choices',
      'Location access is optional and controlled by your device settings. '
      'Without it you can still book by searching for addresses; riders, '
      'however, need location on while online to receive jobs.',
    ),
    LegalSection(
      'How long we keep it',
      'We keep your account and delivery history while your account is '
      'active. Deleting your account from the Account screen permanently '
      'removes your profile and delivery history, except records we must '
      'keep for legal, tax or fraud-prevention reasons, which are kept only '
      'as long as required.',
    ),
    LegalSection(
      'Security',
      'Data is encrypted in transit, access is limited to what each part of '
      'the service needs, and sign-in requires a one-time code to your phone. '
      'No system is perfectly secure, but we work to protect your '
      'information.',
    ),
    LegalSection(
      'Your rights',
      'You can view and edit your profile in the app, delete your account at '
      'any time, and contact us to access or correct information we hold '
      'about you. You may also lodge a complaint with the Data Protection '
      'Commission of Ghana.',
    ),
    LegalSection(
      'Changes to this policy',
      'If we change how we handle your data in a meaningful way, we will '
      'tell you in the app before the change takes effect.',
    ),
    LegalSection(
      'Contact',
      'Privacy questions? Reach us through Help & Support in the app.',
    ),
  ],
);
