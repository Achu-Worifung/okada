import 'dart:async';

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
import 'package:soma/features/shop/presentation/widgets/choose_options.dart';
import 'package:soma/shared/widgets/quantity_stepper.dart';
import 'package:soma/shared/widgets/screen_header.dart';
import 'package:soma/shared/widgets/skeleton.dart';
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

/// Jollof in three portions, priced apart — one plentiful, one nearly gone,
/// one sold out. The shape every variant test needs.
ItemVariant _variant(
  String id,
  String portion, {
  double price = 35,
  int? stock = 20,
  bool isActive = true,
}) =>
    ItemVariant(
      id: id,
      sku: 'POR-${portion.toUpperCase()}',
      optionValues: {'Portion': portion},
      price: price,
      stock: stock,
      isActive: isActive,
      inStock: stock == null || stock > 0,
    );

/// A flat item carrying the one optionless variant its stock is counted on —
/// no attributes, nothing to pick, just a number on a shelf.
StoreItem _countedFlatItem({required int stock}) => StoreItem(
      id: 'i-cooker',
      storeId: _store.id,
      name: 'Rice cooker',
      description: null,
      price: 400,
      photoPath: null,
      category: null,
      isAvailable: true,
      variants: [
        ItemVariant(
          id: 'v-stock',
          sku: '__stock__',
          optionValues: const {},
          price: 400,
          stock: stock,
          isActive: true,
          inStock: stock > 0,
          isDefault: true,
        ),
      ],
    );

StoreItem _optionItem({
  List<ItemVariant>? variants,
  List<ItemOption>? options,
}) =>
    StoreItem(
      id: 'i-jollof',
      storeId: _store.id,
      name: 'Jollof rice',
      description: null,
      price: 35,
      photoPath: null,
      category: null,
      isAvailable: true,
      options: options ??
          const [
            ItemOption(name: 'Portion', values: ['Regular', 'Large', 'Family']),
          ],
      variants: variants ??
          [
            _variant('v-reg', 'Regular'),
            _variant('v-lge', 'Large', price: 50, stock: 3),
            _variant('v-fam', 'Family', price: 120, stock: 0),
          ],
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

  group('items with options', () {
    test('a variant item quotes the cheapest thing on offer, not its own price',
        () {
      final item = _optionItem();
      expect(item.hasOptions, isTrue);
      expect(item.displayPrice, 35);
      expect(item.priceVaries, isTrue,
          reason: '35 / 50 / 120 is a range, and the row should say "from"');
    });

    test('one price across every option is a price, not a range', () {
      final item = _optionItem(variants: [
        _variant('v-a', 'Regular'),
        _variant('v-b', 'Large'),
      ]);
      expect(item.priceVaries, isFalse);
      expect(item.displayPrice, 35);
    });

    test('an item whose every option is out of stock is sold out', () {
      final item = _optionItem(variants: [
        _variant('v-a', 'Regular', stock: 0),
        _variant('v-b', 'Large', stock: 0),
      ]);
      expect(item.isAvailable, isTrue, reason: 'the seller still lists it');
      expect(item.canOrder, isFalse, reason: 'but nothing can be handed over');
    });

    test('a variant the seller switched off is not offered at all', () {
      final item = _optionItem(variants: [
        _variant('v-a', 'Regular'),
        _variant('v-b', 'Large', price: 50, isActive: false),
      ]);
      expect(item.sellableVariants.map((v) => v.id), ['v-a']);
      expect(item.priceVaries, isFalse,
          reason: 'a hidden variant must not widen the advertised range');
    });

    test('an item with no variants is untouched by any of this', () {
      final flat = _item('a', price: 12.5);
      expect(flat.hasOptions, isFalse);
      expect(flat.displayPrice, 12.5);
      expect(flat.priceVaries, isFalse);
      expect(flat.canOrder, isTrue);
    });

    test('a flat item that counts its stock is still not a choice', () {
      // A phone shop tracking handsets. The variant exists to hold the number,
      // and putting a chooser over it would ask the customer to confirm the
      // only thing on the shelf.
      final counted = _countedFlatItem(stock: 4);
      expect(counted.hasOptions, isFalse);
      expect(counted.stockVariant?.id, 'v-stock');
      expect(counted.displayPrice, 400);
      expect(counted.priceVaries, isFalse,
          reason: 'one price, so the row must not hedge with "from"');
      expect(counted.canOrder, isTrue);
    });

    test('a flat item sells out when its counter empties', () {
      // `is_available` still says the seller lists it — the row greys out
      // because the count reached zero, exactly as a Large would.
      final counted = _countedFlatItem(stock: 0);
      expect(counted.hasOptions, isFalse);
      expect(counted.canOrder, isFalse);
    });

    test("a counter's line is keyed and named like the flat item it is", () {
      // The catalog stepper addresses a line by item id, so a seller switching
      // stock counting on must not be something a customer can feel.
      final counted = _countedFlatItem(stock: 4);
      final line =
          CartLine(item: counted, variant: counted.stockVariant, quantity: 2);
      expect(line.key, counted.id);
      expect(line.name, 'Rice cooker', reason: 'no dangling " · "');
      expect(line.unitPrice, 400);
      expect(line.available, 4, reason: 'the stepper caps on what is left');
    });

    test('values the seller has since deleted are not offered', () {
      // "Family" is still named in attribute_selection but no live variant
      // carries it — offering it would be offering a dead end.
      final item = _optionItem(variants: [
        _variant('v-reg', 'Regular'),
        _variant('v-lge', 'Large', price: 50),
      ]);
      final offered = optionsToOffer(item);
      expect(offered.single.name, 'Portion');
      expect(offered.single.values, ['Regular', 'Large']);
    });

    test('options are derived from the variants when none are declared', () {
      final item = _optionItem(options: const []);
      final offered = optionsToOffer(item);
      expect(offered.single.name, 'Portion');
      expect(offered.single.values, ['Regular', 'Large', 'Family']);
    });
  });

  group('cart with options', () {
    test('two portions of one dish are two lines, priced apart', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final cart = container.read(cartControllerProvider.notifier);
      final item = _optionItem();

      cart.add(item, _store, variant: item.variants[0]); // Regular, 35
      cart.add(item, _store, variant: item.variants[1]); // Large, 50

      final state = container.read(cartControllerProvider);
      expect(state.lines.length, 2,
          reason: 'the item id alone would have collapsed these into one');
      expect(state.subtotal, closeTo(85, 0.001));
      expect(state.quantityOf(item.id), 2,
          reason: 'the catalog row counts the item, not the combination');
      expect(state.quantityOfLine('${item.id}/v-lge'), 1);
    });

    test('the same portion twice is one line of two', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final cart = container.read(cartControllerProvider.notifier);
      final item = _optionItem();

      cart.add(item, _store, variant: item.variants[0]);
      cart.add(item, _store, variant: item.variants[0]);

      final state = container.read(cartControllerProvider);
      expect(state.lines.single.quantity, 2);
      expect(state.subtotal, closeTo(70, 0.001));
    });

    test('the order payload names the variant, and omits it when there is none',
        () {
      final item = _optionItem();
      final draft = CartDraft(
        storeId: _store.id,
        storeName: _store.name,
        lines: [
          CartLine(item: item, variant: item.variants[1], quantity: 2),
          CartLine(item: _item('flat'), quantity: 1),
        ],
      );

      expect(draft.toItemsPayload(), [
        {'item_id': 'i-jollof', 'variant_id': 'v-lge', 'quantity': 2},
        // Not `variant_id: null` — the backend refuses a variant on an item
        // that has none, and an absent key is what asks for the flat item.
        {'item_id': 'flat', 'quantity': 1},
      ]);
    });

    test('a cart of options survives a round trip through JSON', () {
      final item = _optionItem();
      final draft = CartDraft(
        storeId: _store.id,
        storeName: _store.name,
        lines: [CartLine(item: item, variant: item.variants[2], quantity: 1)],
      );

      final restored = CartDraft.fromJson(draft.toJson());

      expect(restored.lines.single.variant!.id, 'v-fam');
      expect(restored.subtotal, closeTo(120, 0.001),
          reason: "a restored cart must not fall back to the item's 35");
      expect(restored.toItemsPayload(), draft.toItemsPayload());
    });

    test('the stepper stops at what the store actually has', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final cart = container.read(cartControllerProvider.notifier);
      final item = _optionItem();

      // Large has three left.
      for (var i = 0; i < 6; i++) {
        cart.add(item, _store, variant: item.variants[1]);
      }
      expect(container.read(cartControllerProvider).lines.single.quantity, 3);

      cart.increment('${item.id}/v-lge');
      expect(container.read(cartControllerProvider).lines.single.quantity, 3,
          reason: 'finding out at checkout wastes the whole address flow');
    });

    test('stock the seller is not counting has no ceiling', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final cart = container.read(cartControllerProvider.notifier);
      final item = _optionItem(variants: [_variant('v-a', 'Regular', stock: null)]);

      for (var i = 0; i < 9; i++) {
        cart.add(item, _store, variant: item.variants.first);
      }
      expect(container.read(cartControllerProvider).lines.single.quantity, 9);
    });

    test('removing one portion leaves the other alone', () {
      final container = ProviderContainer();
      addTearDown(container.dispose);
      final cart = container.read(cartControllerProvider.notifier);
      final item = _optionItem();

      cart.add(item, _store, variant: item.variants[0]);
      cart.add(item, _store, variant: item.variants[1]);
      cart.decrement('${item.id}/v-reg');

      final state = container.read(cartControllerProvider);
      expect(state.lines.single.variant!.id, 'v-lge');
      expect(state.isEmpty, isFalse);
    });
  });

  group('option sheet', () {
    /// Opens the sheet the way the catalog row does, and hands back whatever
    /// it returns.
    Future<ItemVariant?> open(WidgetTester tester, StoreItem item) async {
      ItemVariant? chosen;
      await tester.pumpWidget(
        _host(
          Builder(
            builder: (context) => TextButton(
              onPressed: () async => chosen = await chooseOptions(context, item),
              child: const Text('open'),
            ),
          ),
        ),
      );
      await tester.tap(find.text('open'));
      await tester.pumpAndSettle();
      return chosen;
    }

    testWidgets('offers every value and quotes a range until one is picked',
        (tester) async {
      await open(tester, _optionItem());

      expect(find.text('Portion'), findsOneWidget);
      expect(find.text('Regular'), findsOneWidget);
      expect(find.text('Family'), findsOneWidget);
      expect(find.text('From GH₵ 35.00'), findsOneWidget,
          reason: 'quoting 35 flat would surprise whoever picks Family');
      expect(find.text('Choose an option'), findsOneWidget);
    });

    testWidgets('picking a value prices it and arms the button',
        (tester) async {
      await open(tester, _optionItem());
      await tester.tap(find.text('Large'));
      await tester.pumpAndSettle();

      expect(find.text('GH₵ 50.00'), findsOneWidget);
      expect(find.text('Add to cart · GH₵ 50.00'), findsOneWidget);
      expect(find.text('Only 3 left.'), findsOneWidget);
    });

    testWidgets('a sold-out value is struck through and refuses the tap',
        (tester) async {
      await open(tester, _optionItem());

      final family = tester.widget<Text>(find.text('Family'));
      expect(family.style?.decoration, TextDecoration.lineThrough,
          reason: 'colour alone would not survive a sunlit phone');

      await tester.tap(find.text('Family'));
      await tester.pumpAndSettle();
      expect(find.text('Add to cart · GH₵ 120.00'), findsNothing);
      expect(find.text('Choose an option'), findsOneWidget);
    });

    testWidgets('the chosen variant is what comes back', (tester) async {
      ItemVariant? chosen;
      final item = _optionItem();
      await tester.pumpWidget(
        _host(
          Builder(
            builder: (context) => TextButton(
              onPressed: () async => chosen = await chooseOptions(context, item),
              child: const Text('open'),
            ),
          ),
        ),
      );
      await tester.tap(find.text('open'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Regular'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Add to cart · GH₵ 35.00'));
      await tester.pumpAndSettle();

      expect(chosen?.id, 'v-reg');
    });

    testWidgets('an option with one value is answered in advance',
        (tester) async {
      // Nothing to decide, so the sheet opens ready rather than demanding a
      // tap with one outcome.
      await open(
        tester,
        _optionItem(
          options: const [ItemOption(name: 'Portion', values: ['Regular'])],
          variants: [_variant('v-a', 'Regular')],
        ),
      );
      expect(find.text('Add to cart · GH₵ 35.00'), findsOneWidget);
    });

    testWidgets('a second choice releases the first when they cannot combine',
        (tester) async {
      // Family comes in kente only; Regular comes in black only. Picking
      // Family after black must not strand the customer on a dead grid.
      final item = StoreItem(
        id: 'i-cloth',
        storeId: _store.id,
        name: 'Cloth',
        description: null,
        price: 40,
        photoPath: null,
        category: null,
        isAvailable: true,
        options: const [
          ItemOption(name: 'Portion', values: ['Regular', 'Family']),
          ItemOption(name: 'Colour', values: ['black', 'kente']),
        ],
        variants: const [
          ItemVariant(
            id: 'v-reg-black',
            sku: 'A',
            optionValues: {'Portion': 'Regular', 'Colour': 'black'},
            price: 40,
            stock: null,
            isActive: true,
            inStock: true,
          ),
          ItemVariant(
            id: 'v-fam-kente',
            sku: 'B',
            optionValues: {'Portion': 'Family', 'Colour': 'kente'},
            price: 90,
            stock: null,
            isActive: true,
            inStock: true,
          ),
        ],
      );

      await open(tester, item);
      await tester.tap(find.text('black'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Regular'));
      await tester.pumpAndSettle();
      expect(find.text('Add to cart · GH₵ 40.00'), findsOneWidget);

      // Family contradicts black, but it is not *sold out* — striking it
      // through would disable the one tap that can undo the contradiction,
      // and strand anyone who picked black first.
      final family = tester.widget<Text>(find.text('Family'));
      expect(family.style?.decoration, isNot(TextDecoration.lineThrough));

      // The newest tap wins and black is let go, rather than every remaining
      // chip going dead with nothing to undo.
      await tester.tap(find.text('Family'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('kente'));
      await tester.pumpAndSettle();
      expect(find.text('Add to cart · GH₵ 90.00'), findsOneWidget);
    });
  });

  group('catalog row with options', () {
    Future<void> pumpStore(WidgetTester tester, StoreItem item) async {
      await tester.pumpWidget(
        _host(
          const StoreScreen(storeId: 's1'),
          overrides: [
            storeDetailProvider.overrideWith(
              (ref, id) async => StoreDetail(store: _store, items: [item]),
            ),
            storeReviewsProvider.overrideWith((ref, id) async => const []),
            reviewEligibilityProvider.overrideWith(
              (ref, id) async => ReviewEligibility.unknown,
            ),
          ],
        ),
      );
      await tester.pumpAndSettle();
    }

    testWidgets('says "Choose", not "Add" — the tap opens a question',
        (tester) async {
      await pumpStore(tester, _optionItem());
      expect(find.text('Choose'), findsOneWidget);
      expect(find.text('From GH₵ 35.00'), findsOneWidget);
    });

    testWidgets('a flat item still just adds', (tester) async {
      await pumpStore(tester, _item('a', price: 12.5));
      expect(find.text('Add'), findsOneWidget);
      expect(find.text('GH₵ 12.50'), findsOneWidget);
      expect(find.textContaining('From'), findsNothing);
    });

    testWidgets('an item with nothing left in any option cannot be tapped',
        (tester) async {
      await pumpStore(
        tester,
        _optionItem(variants: [_variant('v-a', 'Regular', stock: 0)]),
      );
      expect(find.text('Choose'), findsNothing);
      expect(find.textContaining('Sold out'), findsWidgets);
    });
  });

  group('order receipt', () {
    test('a line names the option it was bought as', () {
      const line = OrderLine(
        name: 'Jollof rice',
        unitPrice: 50,
        quantity: 2,
        lineTotal: 100,
        optionValues: {'Portion': 'Large'},
      );
      expect(line.label, 'Jollof rice · Large');
    });

    test('a flat line is just its name', () {
      const line =
          OrderLine(name: 'Waakye', unitPrice: 25, quantity: 1, lineTotal: 25);
      expect(line.label, 'Waakye');
    });

    test('the option snapshot survives the wire', () {
      final line = OrderLine.fromJson({
        'name': 'Jollof rice',
        'unit_price': 50,
        'quantity': 1,
        'line_total': 50,
        'option_values': {'Portion': 'Large'},
      });
      expect(line.label, 'Jollof rice · Large');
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

  group('reviews are readable without sight', () {
    Widget storeRated(double avg, int count, List<Review> reviews) => _host(
          const StoreScreen(storeId: 's1'),
          overrides: [
            storeDetailProvider.overrideWith(
              (ref, id) async => StoreDetail(
                store: Store(
                  id: _store.id,
                  name: _store.name,
                  description: _store.description,
                  logoPath: null,
                  bannerPath: null,
                  category: _store.category,
                  address: _store.address,
                  lat: _store.lat,
                  lng: _store.lng,
                  isOpen: _store.isOpen,
                  isDeliverable: _store.isDeliverable,
                  ratingAvg: avg,
                  ratingCount: count,
                ),
                items: [_item('a')],
              ),
            ),
            storeReviewsProvider.overrideWith((ref, id) async => reviews),
            reviewEligibilityProvider.overrideWith(
              (ref, id) async => const ReviewEligibility(canReview: false),
            ),
          ],
        );

    testWidgets('a review announces its score instead of five silent icons',
        (tester) async {
      // Four stars and five differ by one hairline outline, and the icons said
      // nothing at all to TalkBack — the rating *is* the review, so the review
      // was silent.
      await tester.pumpWidget(storeRated(4.0, 1, [
        Review(
          id: 'r1',
          rating: 4,
          comment: 'Fast and hot.',
          authorName: 'Ama',
          createdAt: DateTime(2026, 8, 11),
        ),
      ]));
      await tester.pumpAndSettle();

      expect(find.bySemanticsLabel('4 out of 5, by Ama'), findsOneWidget);
      // And the numeral is on screen, so the score does not rest on shape.
      expect(find.text('4/5'), findsOneWidget);
    });

    testWidgets('the header rating is a control, not a caption', (tester) async {
      await tester.pumpWidget(storeRated(4.3, 12, const []));
      await tester.pumpAndSettle();

      expect(
        find.bySemanticsLabel('4.3 out of 5, 12 reviews. Show reviews.'),
        findsOneWidget,
      );
      // The heading says how many are coming before they arrive.
      expect(find.text('Reviews (12)'), findsOneWidget);
    });
  });

  group('review eligibility', () {
    /// The store screen with a catalog, no reviews yet, and whatever the
    /// server says about this customer's right to write one.
    Widget storeWith(ReviewEligibility? eligibility) => _host(
          const StoreScreen(storeId: 's1'),
          overrides: [
            storeDetailProvider.overrideWith(
              (ref, id) async => StoreDetail(store: _store, items: [_item('a')]),
            ),
            storeReviewsProvider.overrideWith((ref, id) async => <Review>[]),
            reviewEligibilityProvider.overrideWith(
              (ref, id) async =>
                  eligibility ?? const ReviewEligibility(canReview: false),
            ),
          ],
        );

    testWidgets('a customer who has never ordered here cannot write one',
        (tester) async {
      await tester.pumpWidget(
        storeWith(const ReviewEligibility(
          canReview: false,
          reason: 'no_delivered_order',
        )),
      );
      await tester.pumpAndSettle();

      expect(find.text('Write a review'), findsNothing);
      // And the rule is stated, so the absence reads as a rule rather than a
      // missing button — it is also why the reviews above can be trusted.
      expect(
        find.text('Reviews come from customers who ordered and got it delivered.'),
        findsOneWidget,
      );
    });

    testWidgets('a delivered order earns the action', (tester) async {
      await tester.pumpWidget(
        storeWith(const ReviewEligibility(canReview: true)),
      );
      await tester.pumpAndSettle();

      expect(find.text('Write a review'), findsOneWidget);
    });

    testWidgets('a review already written spends it', (tester) async {
      await tester.pumpWidget(
        storeWith(const ReviewEligibility(
          canReview: false,
          reason: 'already_reviewed',
        )),
      );
      await tester.pumpAndSettle();

      expect(find.text('Write a review'), findsNothing);
      expect(find.text("You've already reviewed your last order here."),
          findsOneWidget);
    });

    testWidgets('an unanswered eligibility call offers nothing',
        (tester) async {
      // A button that flickers in and is withdrawn is worse than one that
      // arrives a beat late, so unknown is treated as no.
      await tester.pumpWidget(
        _host(
          const StoreScreen(storeId: 's1'),
          overrides: [
            storeDetailProvider.overrideWith(
              (ref, id) async => StoreDetail(store: _store, items: [_item('a')]),
            ),
            storeReviewsProvider.overrideWith((ref, id) async => <Review>[]),
            reviewEligibilityProvider.overrideWith(
              (ref, id) async => throw Exception('offline'),
            ),
          ],
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('Write a review'), findsNothing);
      // No rule to state either — we don't know, so we don't claim.
      expect(find.textContaining('Reviews come from'), findsNothing);
    });

    Widget deliveredOrderWith(ReviewEligibility e) => _host(
          const OrderStatusScreen(orderId: 'o1'),
          overrides: [
            shopOrderProvider.overrideWith(
              (ref, id) async => _order(status: OrderStatus.delivered),
            ),
            reviewEligibilityProvider.overrideWith((ref, id) async => e),
          ],
        );

    testWidgets('a delivered order invites the rating', (tester) async {
      await tester.pumpWidget(
        deliveredOrderWith(const ReviewEligibility(canReview: true)),
      );
      await tester.pumpAndSettle();

      expect(find.text('Rate this store'), findsOneWidget);
    });

    testWidgets('a rated order thanks instead of asking again', (tester) async {
      await tester.pumpWidget(
        deliveredOrderWith(const ReviewEligibility(
          canReview: false,
          reason: 'already_reviewed',
        )),
      );
      await tester.pumpAndSettle();

      expect(find.text('Rate this store'), findsNothing);
      expect(find.text('Thanks — you rated this store.'), findsOneWidget);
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
      // A loading frame never settles — the skeleton shimmer repeats forever —
      // so a test that wants to look at one asks for a single pump instead.
      bool settle = true,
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
      if (settle) {
        await tester.pumpAndSettle();
      } else {
        await tester.pump();
      }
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

    // A merge put the store screen back on a pre-fix ancestor: hand-built
    // header, spinner, bare sentence for a failure, and a private cart bar
    // that overflowed by 218px here and took the total off-screen with it.
    // Every one of those is a shared widget the rest of the shop already
    // uses, so these four assert the *wiring* rather than the pixels — a
    // revert can't pass them by looking right.
    testWidgets('the store screen keeps the cart total on screen at 200% font',
        (tester) async {
      await pumpCramped(
        tester,
        const StoreScreen(storeId: 's1'),
        overrides: [
          cartControllerProvider.overrideWith(_FilledCart.new),
          storeDetailProvider.overrideWith(
            (ref, id) async => StoreDetail(store: _store, items: [_item('a')]),
          ),
          storeReviewsProvider.overrideWith((ref, id) async => <Review>[]),
          reviewEligibilityProvider.overrideWith(
            (ref, id) async => const ReviewEligibility(canReview: false),
          ),
        ],
      );

      expect(tester.takeException(), isNull);
      // The shared bar rather than a private one that pushed the money past
      // the right edge.
      expect(find.byType(CartBar), findsOneWidget);
      // And the amount is *legible*, not merely un-crashed: the first version
      // of this fix stopped the overflow and then ellipsized the total away,
      // which loses exactly the same fact more quietly.
      final total = tester.widget<Text>(
        find.textContaining('View cart · GH').first,
      );
      expect(total.overflow, isNot(TextOverflow.ellipsis));
      expect(tester.getSize(find.byType(CartBar)).width, lessThanOrEqualTo(320));
      // Still announced as one control with its amount.
      expect(
        find.bySemanticsLabel(RegExp(r'View cart, .* GH')),
        findsOneWidget,
      );
    });

    testWidgets('the way back is there before the catalog is', (tester) async {
      await pumpCramped(
        tester,
        const StoreScreen(storeId: 's1'),
        overrides: [
          // Never completes: this is the slow-connection frame, which is where
          // the header used to be missing entirely.
          storeDetailProvider.overrideWith(
            (ref, id) => Completer<StoreDetail>().future,
          ),
        ],
        settle: false,
      );

      expect(find.byType(ScreenHeader), findsOneWidget);
      expect(find.byType(SkeletonRows), findsOneWidget);
      expect(find.byType(CircularProgressIndicator), findsNothing);
    });

    testWidgets('a failed catalog keeps a header and offers a retry',
        (tester) async {
      await pumpCramped(
        tester,
        const StoreScreen(storeId: 's1'),
        overrides: [
          storeDetailProvider.overrideWith(
            (ref, id) async => throw Exception('no network'),
          ),
        ],
      );

      expect(find.byType(ScreenHeader), findsOneWidget);
      expect(find.byType(ErrorRetry), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
    });

    testWidgets('an empty catalog says what is missing and what to do',
        (tester) async {
      await pumpCramped(
        tester,
        const StoreScreen(storeId: 's1'),
        overrides: [
          storeDetailProvider.overrideWith(
            (ref, id) async => const StoreDetail(store: _store, items: []),
          ),
          storeReviewsProvider.overrideWith((ref, id) async => <Review>[]),
          reviewEligibilityProvider.overrideWith(
            (ref, id) async => const ReviewEligibility(canReview: false),
          ),
        ],
      );

      expect(tester.takeException(), isNull);
      expect(find.byType(EmptyState), findsOneWidget);
      expect(find.text('Nothing on the menu yet'), findsOneWidget);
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
