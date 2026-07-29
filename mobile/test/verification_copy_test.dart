// The sender picks how the handover is confirmed several screens before it
// happens. These pin the wording and the reminder, because the whole point of
// the choice is that the recipient knows what to expect at the door.
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/features/booking/domain/entities.dart';

void main() {
  test('the PIN option is named the way people name it', () {
    // "Code (OTP)" assumed prior knowledge. The icon was already a PIN, the
    // SMS now says PIN, and so does the label.
    expect(DeliveryVerification.otp.label, 'PIN code');
    expect(DeliveryVerification.otp.label, isNot(contains('OTP')));
  });

  test('every option explains itself', () {
    for (final method in DeliveryVerification.values) {
      expect(method.hint, isNotEmpty, reason: '${method.name} needs a hint');
    }
  });

  test('a confirmed handover tells the sender what will happen', () {
    expect(
      DeliveryVerification.otp.handoverNote,
      contains('PIN'),
    );
    expect(
      DeliveryVerification.photo.handoverNote,
      contains('photo'),
    );
    // Nothing was asked for, so there is nothing to warn about.
    expect(DeliveryVerification.none.handoverNote, isEmpty);
    expect(DeliveryVerification.none.isRequired, isFalse);
    expect(DeliveryVerification.otp.isRequired, isTrue);
    expect(DeliveryVerification.photo.isRequired, isTrue);
  });

  test('the wire values are untouched by the relabelling', () {
    // Copy is the client's business; these strings are a contract with the
    // backend and renaming the label must not have moved them.
    expect(DeliveryVerification.fromWire('otp'), DeliveryVerification.otp);
    expect(DeliveryVerification.fromWire('photo'), DeliveryVerification.photo);
    expect(DeliveryVerification.fromWire('none'), DeliveryVerification.none);
    expect(DeliveryVerification.fromWire(null), DeliveryVerification.none);
    expect(DeliveryVerification.otp.name, 'otp');
  });
}
