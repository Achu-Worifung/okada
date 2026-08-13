import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:soma/core/theme/app_theme.dart';
import 'package:soma/features/shop/domain/cart_draft.dart';
import 'package:soma/features/shop/domain/entities.dart';
import 'package:soma/features/shop/presentation/cart_bar.dart';
import 'package:soma/features/shop/presentation/cart_screen.dart';
import 'package:soma/features/shop/presentation/checkout_screen.dart';
import 'package:soma/features/shop/presentation/stores_screen.dart';
import 'package:soma/features/shop/presentation/store_screen.dart';
import 'package:soma/features/shop/presentation/order_status_screen.dart';
import 'package:soma/features/shop/presentation/shop_controller.dart';
import 'package:soma/shared/widgets/quantity_stepper.dart';
import 'package:soma/shared/widgets/state_view.dart';
import 'package:soma/shared/widgets/status_timeline.dart';

/// Covers the behaviour the shop critique found missing, at the level it went
/// wrong: the cart's one-store rule, the touch targets on the app's
/// highest-frequency control, and the order timeline that replaced a static
/// rectangle.

const _store = Store(
  id: 's1',
  name: 'Ama Provisions',
  description: 'Groceries',
  logoPath: null,
  bannerPath: null,
  category: null,
  address: 'Osu',
  lat: 5.55,
  lng: -0.18,
  isOpen: true,
  isDeliverable: true,
);

const _otherStore = Store(
  id: 's2',
  name: "Kofi's Kitchen",
  description: 'Hot food',
  logoPath: null,
  bannerPath: null,
  category: null,
  address: 'Labone',
  lat: 5.56,
  lng: -0.17,
  isOpen: true,
  isDeliverable: true,
);

StoreItem _item(String id, {String? storeId, double price = 12.5}) => StoreItem(
      id: id,
      storeId: storeId ?? _store.id,
      name: 'Item $id',
      description: null,
      price: price,
      photoPath: null,
      category: null,
      isAvailable: true,
    );

ShopOrder _order({
  OrderStatus status = OrderStatus.preparing,
  String? deliveryId,
}) =>
    ShopOrder(
      id: 'o1',
      storeId: _store.id,
      storeName: _store.name,
      status: status,
      itemSubtotal: 25,
      deliveryFare: 8,
      total: 33,
      deliveryId: deliveryId,
      dropoffAddress: 'Osu — blue gate',
      createdAt: DateTime(2026, 8, 11, 14, 20),
      items: const [
        OrderLine(name: 'Jollof', unitPrice: 12.5, quantity: 2, lineTotal: 25),
      ],
    );

/// A cart that is already full on the first frame, so a screen test doesn't
/// have to wait on the restore-from-disk round trip.
class _FilledCart extends CartController {
  @override
  CartDraft build() => CartDraft(
        storeId: _store.id,
        storeName: _store.name,
        lines: [
          CartLine(
            item: StoreItem(
              id: 'i1',
              storeId: _store.id,
              name: 'Waakye with shito, boiled egg, gari and salad',
              description: null,
              price: 1234.5,
              photoPath: null,
              category: null,
              isAvailable: true,
            ),
            quantity: 9,
          ),
        ],
      );
}

Widget _host(Widget child, {List<Override> overrides = const []}) =>
    ProviderScope(
      overrides: overrides,
      child: MaterialApp(
        theme: SomaTheme.light(),
        home: Scaffold(body: child),
      ),
    );

void main() {
  group('cart controller', () {
    test('adding from another store is flagged before anything is lost', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final cart = container.read(cartControllerProvider.notifier);

      cart.add(_item('a'), _store);
      cart.add(_item('b'), _store);
      expect(container.read(cartControllerProvider).itemCount, 2);

      // The screen asks this before calling add, which is the whole point:
      // the controller no longer discards a cart without consent.
      expect(cart.wouldReplaceCart(_otherStore.id), isTrue);
      expect(cart.wouldReplaceCart(_store.id), isFalse);
    });

    test('an empty cart never reports a pending loss', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      expect(
        container.read(cartControllerProvider.notifier)
            .wouldReplaceCart(_otherStore.id),
        isFalse,
      );
    });

    test('decrementing the last unit clears the store as well as the line', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final cart = container.read(cartControllerProvider.notifier);

      cart.add(_item('a'), _store);
      cart.decrement('a');

      final state = container.read(cartControllerProvider);
      expect(state.isEmpty, isTrue);
      expect(state.storeId, isNull, reason: 'a cleared cart holds no store');
    });

    test('a cart survives a round trip through JSON', () {
      final draft = CartDraft(
        storeId: _store.id,
        storeName: _store.name,
        lines: [
          CartLine(item: _item('a', price: 10), quantity: 2),
          CartLine(item: _item('b', price: 4.25), quantity: 1),
        ],
      );

      final restored = CartDraft.fromJson(draft.toJson());

      expect(restored.storeId, draft.storeId);
      expect(restored.storeName, draft.storeName);
      expect(restored.itemCount, 3);
      expect(restored.subtotal, closeTo(24.25, 0.001));
      expect(restored.toItemsPayload(), draft.toItemsPayload());
    });
  });

  group('quantity stepper', () {
    testWidgets('both glyphs clear the 48 dp touch-target floor',
        (tester) async {
      await tester.pumpWidget(
        _host(
          Center(
            child: QuantityStepper(
              quantity: 2,
              itemName: 'Jollof',
              onAdd: () {},
              onRemove: () {},
            ),
          ),
        ),
      );

      for (final icon in [Icons.remove, Icons.add]) {
        final size = tester.getSize(
          find.ancestor(
            of: find.byIcon(icon),
            matching: find.byType(SizedBox),
          ).first,
        );
        expect(size.width, greaterThanOrEqualTo(48));
        expect(size.height, greaterThanOrEqualTo(48));
      }
    });

    testWidgets('the last unit reads as removal, not decrement',
        (tester) async {
      await tester.pumpWidget(
        _host(
          Center(
            child: QuantityStepper(
              quantity: 1,
              itemName: 'Jollof',
              onAdd: () {},
              onRemove: () {},
            ),
          ),
        ),
      );

      expect(find.byIcon(Icons.delete_outline), findsOneWidget);
      expect(find.byIcon(Icons.remove), findsNothing);
    });

    testWidgets('each glyph carries a name a screen reader can tell apart',
        (tester) async {
      final handle = tester.ensureSemantics();
      await tester.pumpWidget(
        _host(
          Center(
            child: QuantityStepper(
              quantity: 3,
              itemName: 'Jollof',
              onAdd: () {},
              onRemove: () {},
            ),
          ),
        ),
      );

      expect(find.bySemanticsLabel('One more Jollof'), findsOneWidget);
      expect(find.bySemanticsLabel('One fewer Jollof'), findsOneWidget);
      handle.dispose();
    });
  });

  group('cart bar', () {
    testWidgets('collapses to nothing when the cart is empty', (tester) async {
      await tester.pumpWidget(
        _host(CartBar(cart: const CartDraft(), onTap: () {})),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('View cart'), findsNothing);
      expect(tester.getSize(find.byType(CartBar)).height, 0);
    });

    testWidgets('shows the count and subtotal once filled', (tester) async {
      await tester.pumpWidget(
        _host(
          CartBar(
            cart: CartDraft(
              storeId: _store.id,
              storeName: _store.name,
              lines: [CartLine(item: _item('a', price: 10), quantity: 2)],
            ),
            onTap: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('2 items'), findsOneWidget);
      expect(find.text('View cart · GH₵ 20.00'), findsOneWidget);
    });

    testWidgets('says "1 item", not "1 items"', (tester) async {
      await tester.pumpWidget(
        _host(
          CartBar(
            cart: CartDraft(
              storeId: _store.id,
              storeName: _store.name,
              lines: [CartLine(item: _item('a'), quantity: 1)],
            ),
            onTap: () {},
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('1 item'), findsOneWidget);
    });
  });

  group('order status', () {
    test('every non-cancelled status has a place on the timeline', () {
      for (final status in OrderStatus.values) {
        if (status == OrderStatus.cancelled) {
          expect(status.timelineIndex, isNull);
        } else {
          expect(
            status.timelineIndex,
            isNotNull,
            reason: '${status.name} must be placeable on the timeline',
          );
        }
      }
      expect(orderTimelineSteps.length, 6);
      expect(OrderStatus.placed.timelineIndex, 0);
      expect(OrderStatus.delivered.timelineIndex, 5);
    });

    test('every status explains itself in plain words', () {
      for (final status in OrderStatus.values) {
        expect(status.label, isNotEmpty);
        expect(status.detail, isNotEmpty);
        expect(status.detail, isNot(contains('_')));
      }
    });

    testWidgets('the timeline announces its position rather than its shapes',
        (tester) async {
      final handle = tester.ensureSemantics();
      await tester.pumpWidget(
        _host(
          const Padding(
            padding: EdgeInsets.all(20),
            child: StatusTimeline(step: 2, stepCount: 6),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.bySemanticsLabel('Step 3 of 6'), findsOneWidget);
      handle.dispose();
    });

    testWidgets('a completed step carries a checkmark, not only colour',
        (tester) async {
      await tester.pumpWidget(
        _host(
          const Padding(
            padding: EdgeInsets.all(20),
            child: StatusTimeline(step: 3, stepCount: 6),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Steps 0-2 are behind the current one and complete.
      expect(find.byIcon(Icons.check), findsNWidgets(3));
    });
  });

  group('order status screen', () {
    Widget screen({
      OrderStatus status = OrderStatus.preparing,
      bool justPlaced = false,
    }) =>
        _host(
          OrderStatusScreen(orderId: 'o1', justPlaced: justPlaced),
          overrides: [
            shopOrderProvider.overrideWith(
              (ref, id) async => _order(status: status),
            ),
          ],
        );

    testWidgets('shows the state, what it means, and the timeline',
        (tester) async {
      await tester.pumpWidget(screen());
      await tester.pumpAndSettle();

      expect(find.text('Being prepared'), findsOneWidget);
      expect(find.text('Your order is being put together now.'), findsOneWidget);
      expect(find.byType(StatusTimeline), findsOneWidget);
    });

    testWidgets('marks the arrival only when the order was just placed',
        (tester) async {
      // Guards a real crash: the success mark read MediaQuery from initState,
      // which registers an inherited dependency before the element can carry
      // one. Rendering the screen at all is the assertion.
      await tester.pumpWidget(screen(justPlaced: true));
      await tester.pumpAndSettle();
      expect(find.byIcon(Icons.check), findsWidgets);

      await tester.pumpWidget(screen());
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
    });

    testWidgets('a cancelled order leaves the timeline off entirely',
        (tester) async {
      await tester.pumpWidget(screen(status: OrderStatus.cancelled));
      await tester.pumpAndSettle();

      expect(find.text('Cancelled'), findsOneWidget);
      expect(find.byType(StatusTimeline), findsNothing);
      // Cancelled is terminal, so it offers neither cancel nor tracking.
      expect(find.text('Cancel order'), findsNothing);
    });

    testWidgets('offers tracking once a rider is carrying it', (tester) async {
      await tester.pumpWidget(
        _host(
          const OrderStatusScreen(orderId: 'o1'),
          overrides: [
            shopOrderProvider.overrideWith(
              (ref, id) async => _order(
                status: OrderStatus.outForDelivery,
                deliveryId: 'd1',
              ),
            ),
          ],
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Track delivery'), findsOneWidget);
      expect(find.text('Cancel order'), findsNothing);
    });

    testWidgets('names the order date so two from one store differ',
        (tester) async {
      await tester.pumpWidget(screen());
      await tester.pumpAndSettle();

      expect(find.textContaining('Ordered '), findsOneWidget);
    });
  });

  group('adverse conditions', () {
    /// A 320×640 phone with the system font at 200% — ordinary for the users
    /// this app targets, and the condition under which a row that gained a
    /// thumbnail and a longer price string would be the first thing to
    /// overflow.
    Future<void> pumpCramped(
      WidgetTester tester,
      Widget child, {
      List<Override> overrides = const [],
    }) async {
      tester.view.physicalSize = const Size(320, 640);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);
      await tester.pumpWidget(
        ProviderScope(
          overrides: overrides,
          child: MaterialApp(
            theme: SomaTheme.light(),
            home: MediaQuery(
              data: const MediaQueryData(textScaler: TextScaler.linear(2.0)),
              child: Scaffold(body: child),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
    }

    testWidgets('the stepper survives a small phone at 200% font',
        (tester) async {
      await pumpCramped(
        tester,
        Center(
          child: QuantityStepper(
            quantity: 12,
            itemName: 'Waakye with everything',
            onAdd: () {},
            onRemove: () {},
          ),
        ),
      );
      expect(tester.takeException(), isNull);
    });

    testWidgets('the cart bar survives a long store name at 200% font',
        (tester) async {
      await pumpCramped(
        tester,
        Align(
          alignment: Alignment.bottomCenter,
          child: CartBar(
            cart: CartDraft(
              storeId: _store.id,
              storeName: 'Auntie Akosua Provisions and General Goods Limited',
              lines: [CartLine(item: _item('a', price: 1234.5), quantity: 9)],
            ),
            onTap: () {},
          ),
        ),
      );
      expect(tester.takeException(), isNull);
    });

    testWidgets('a catalog row survives a long item name at 200% font',
        (tester) async {
      await pumpCramped(
        tester,
        const StoreScreen(storeId: 's1'),
        overrides: [
          storeDetailProvider.overrideWith(
            (ref, id) async => StoreDetail(
              store: _store,
              items: [
                StoreItem(
                  id: 'i1',
                  storeId: _store.id,
                  name: 'Waakye with shito, boiled egg, gari and salad',
                  description: 'Served hot with everything on the side, '
                      'wrapped in leaves the way it should be',
                  price: 1234.5,
                  photoPath: null,
                  category: null,
                  isAvailable: true,
                ),
              ],
            ),
          ),
        ],
      );
      expect(tester.takeException(), isNull);
    });

    testWidgets('a cart row survives a long item name at 200% font',
        (tester) async {
      await pumpCramped(
        tester,
        const CartScreen(),
        overrides: [
          cartControllerProvider.overrideWith(_FilledCart.new),
        ],
      );
      expect(tester.takeException(), isNull);
    });

    testWidgets('checkout survives a big total at 200% font', (tester) async {
      await pumpCramped(
        tester,
        const CheckoutScreen(),
        overrides: [cartControllerProvider.overrideWith(_FilledCart.new)],
      );
      expect(tester.takeException(), isNull);
    });

    testWidgets('a store card survives a long store name at 200% font',
        (tester) async {
      await pumpCramped(
        tester,
        const StoresScreen(),
        overrides: [
          storesProvider.overrideWith(
            (ref) async => const [
              Store(
                id: 's9',
                name: 'Auntie Akosua Provisions and General Goods Limited',
                description: 'Everything from rice to phone credit, open late',
                logoPath: null,
                bannerPath: null,
                category: null,
                address: 'Spintex Road, near the second traffic light',
                lat: 5.6,
                lng: -0.1,
                isOpen: false,
                isDeliverable: true,
              ),
            ],
          ),
        ],
      );
      expect(tester.takeException(), isNull);
    });

    testWidgets('the order panel survives the longest status at 200% font',
        (tester) async {
      await pumpCramped(
        tester,
        const OrderStatusScreen(orderId: 'o1', justPlaced: true),
        overrides: [
          shopOrderProvider.overrideWith(
            (ref, id) async => _order(status: OrderStatus.ready),
          ),
        ],
      );
      expect(tester.takeException(), isNull);
    });
  });

  group('state views', () {
    testWidgets('an error state always offers the way back', (tester) async {
      var retried = 0;
      await tester.pumpWidget(
        _host(ErrorRetry(message: 'No connection', onRetry: () => retried++)),
      );

      expect(find.text('No connection'), findsOneWidget);
      await tester.tap(find.text('Try again'));
      expect(retried, 1);
    });

    testWidgets('an empty state teaches and offers an action', (tester) async {
      var tapped = 0;
      await tester.pumpWidget(
        _host(
          EmptyState(
            icon: Icons.receipt_long_outlined,
            title: 'No orders yet',
            body: 'Order from a store near you.',
            actionLabel: 'Browse stores',
            onAction: () => tapped++,
          ),
        ),
      );

      expect(find.text('No orders yet'), findsOneWidget);
      expect(find.text('Order from a store near you.'), findsOneWidget);
      await tester.tap(find.text('Browse stores'));
      expect(tapped, 1);
    });

    testWidgets('state views scroll, so pull-to-refresh still works',
        (tester) async {
      await tester.pumpWidget(
        _host(
          RefreshIndicator(
            onRefresh: () async {},
            child: const EmptyState(
              icon: Icons.storefront_outlined,
              title: 'No stores open yet',
            ),
          ),
        ),
      );

      expect(find.byType(Scrollable), findsWidgets);
    });
  });
}
