/// Currency formatting for the one currency this app charges in.
///
/// This lived in `booking/presentation/confirm_pay_screen.dart`, which meant
/// every screen that shows a price — four of them in the shop alone — imported
/// a *screen* to get a string formatter. A formatter has no business being
/// reachable only through a widget file.
String money(double amount) => 'GH₵ ${amount.toStringAsFixed(2)}';
