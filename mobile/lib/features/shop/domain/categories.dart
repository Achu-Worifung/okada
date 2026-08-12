/// The fixed marketplace taxonomy — wire values mirror the backend's
/// `StoreCategory` enum. Used by the search filter and category chips.
class ShopCategory {
  const ShopCategory(this.value, this.label);

  final String value;
  final String label;
}

const shopCategories = <ShopCategory>[
  ShopCategory('restaurant', 'Food'),
  ShopCategory('grocery', 'Grocery'),
  ShopCategory('pharmacy', 'Pharmacy'),
  ShopCategory('electronics', 'Electronics'),
  ShopCategory('fashion', 'Fashion'),
  ShopCategory('home', 'Home'),
  ShopCategory('other', 'Other'),
];
