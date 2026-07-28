// Ghana phone number helpers.
//
// Input fields collect the local number next to a fixed "+233" prefix, but
// people habitually type it with the leading trunk zero ("020 987 6543") or
// paste a full international number — naive concatenation then produces
// invalid numbers like "+2330209876543". Normalise here, in one place.

/// Converts free-form input into E.164. Accepts "20 987 6543", "020 987 6543",
/// "+233 20 987 6543" and "233209876543" — all become "+233209876543".
String ghPhoneToE164(String raw) => '+233${ghPhoneLocalDigits(raw)}';

/// The bare local digits (no country code, no trunk zero) — what belongs in an
/// input field that renders its own "+233" prefix.
String ghPhoneLocalDigits(String raw) {
  var digits = raw.replaceAll(RegExp(r'\D'), '');
  // Only treat a leading 233 as the country code when there are more digits
  // than a local number holds — local numbers are 9 digits and 23x prefixes
  // (e.g. 233 456 789) are themselves valid local numbers.
  if (digits.length > 9 && digits.startsWith('233')) {
    digits = digits.substring(3);
  }
  if (digits.startsWith('0')) digits = digits.substring(1);
  return digits;
}
