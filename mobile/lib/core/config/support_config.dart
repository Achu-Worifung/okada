/// Support contact channels shown on the Help & Support screen.
///
/// Support is written-only: WhatsApp and email. There is no tap-to-call line,
/// because a phone number is a promise to answer it — an unstaffed one rings
/// out during exactly the delivery that went wrong, and both channels here
/// leave a thread an operator can pick up later.
///
/// TODO: replace the placeholder details below with the real WhatsApp number
/// and inbox before launch — they are wired but fake.
class SupportConfig {
  /// WhatsApp support number (E.164, digits used for the wa.me link).
  static const whatsapp = '+233200000000';

  /// Support inbox — opened with a pre-filled subject.
  static const email = 'support@okadadrop.com';
}
