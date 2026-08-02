// The bundled legal documents. Plain data so the rendering screen stays dumb.
//
// TODO: have the wording reviewed (and the placeholder company/contact details
// replaced) before launch — this is a working draft, not legal advice.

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
  updated: 'Last updated: 22 July 2026',
  intro:
      'Welcome to OkadaDrop. These terms govern your use of the OkadaDrop app and '
      'services in Ghana. By creating an account or booking a delivery you '
      'agree to them, so please read them carefully.',
  sections: [
    LegalSection(
      'What OkadaDrop is',
      'OkadaDrop is a marketplace that connects people who want to send packages '
      '("senders") with independent motorbike riders who deliver them '
      '("riders"). OkadaDrop arranges and facilitates deliveries; riders are '
      'independent providers, not employees of OkadaDrop.',
    ),
    LegalSection(
      'Your account',
      'You sign in with your Ghanaian mobile number, verified by a one-time '
      'code sent by SMS. You are responsible for activity on your account and '
      'for keeping your device secure. You must be at least 18 years old to '
      'use OkadaDrop. One person may act as both a sender and a rider, but rider '
      'access may require additional verification.',
    ),
    LegalSection(
      'Booking a delivery',
      'When you book, you tell us the pickup point, drop-off point(s), what '
      'the package is, and who will receive it. You confirm that you are '
      'entitled to send the package and that the recipient details you '
      'provide are accurate. The fare is calculated up front from the route '
      'and shown before you confirm.',
    ),
    LegalSection(
      'Items you must not send',
      'You may not send anything illegal, dangerous or fragile beyond '
      'reasonable transport by motorbike — including weapons, illegal drugs, '
      'flammable or explosive materials, live animals, perishables that '
      'cannot survive the trip, cash in large amounts, or anything requiring '
      'a licence you do not hold. Riders may refuse a package that appears '
      'unsafe or prohibited, and OkadaDrop may suspend accounts that break this '
      'rule.',
    ),
    LegalSection(
      'Payments and refunds',
      'Deliveries are prepaid in the app via Mobile Money or card, processed '
      'by our payment partner Paystack. OkadaDrop does not store your full payment '
      'details. If a delivery cannot be completed for reasons within our or '
      'the rider\'s control, you may be entitled to a refund of the fare; '
      'contact support and we will review it.',
    ),
    LegalSection(
      'Riders and payouts',
      'Riders accept jobs at their own discretion, use their own vehicles, '
      'and are responsible for having the required licences and insurance. '
      'Rider earnings accrue per completed delivery and can be withdrawn to '
      'Mobile Money from the app. OkadaDrop may deduct a service fee from each '
      'fare, shown before a job is accepted.',
    ),
    LegalSection(
      'Cancellations',
      'You can cancel a delivery before a rider picks the package up. Once a '
      'package is picked up the delivery must run to completion or be '
      'resolved through support. Repeated late cancellations may attract a '
      'fee or account review.',
    ),
    LegalSection(
      'Liability',
      'OkadaDrop takes reasonable care in matching senders with riders, but the '
      'transport itself is performed by independent riders. To the maximum '
      'extent permitted by law, OkadaDrop\'s liability for loss or damage to a '
      'package is limited to the delivery fare paid, unless mandatory law '
      'provides otherwise. Do not send irreplaceable or high-value items '
      'without your own insurance.',
    ),
    LegalSection(
      'Suspension and ending your account',
      'You can delete your account at any time from the Account screen, which '
      'permanently removes your profile and delivery history. We may suspend '
      'or close accounts that break these terms, abuse riders or senders, or '
      'use the service fraudulently.',
    ),
    LegalSection(
      'Changes to these terms',
      'We may update these terms as OkadaDrop evolves. Material changes will be '
      'announced in the app, and continuing to use OkadaDrop after a change means '
      'you accept the updated terms.',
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
