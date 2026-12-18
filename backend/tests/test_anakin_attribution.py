import unittest
from app.anakin_prices import _product_quote, _extract_quote

class AttributionTests(unittest.TestCase):
    def test_coupon_amount_before_listing_is_not_the_product_price(self):
        raw = {"title": "Amul Gold Milk 1L", "snippet": "₹ 1 off\nAmul Gold Milk 1L\n₹86"}
        self.assertEqual(_product_quote("Amul Milk 1L", raw), (86, "₹86"))

    def quote(self, snippet, title='Tomato', name='Tomato 1kg (Pack of 1)', url='https://shop.example/tomato'):
        return _product_quote(name, {'title':title,'snippet':snippet,'url':url})
    def test_delivery_fee_is_not_product_price(self):
        text = '₹49 delivery charge on orders under ₹500\nTomato\nSize\n500g ₹39.00\n1kg ₹78.00'
        self.assertEqual(self.quote(text)[0], 78)
    def test_market_table_selects_tomato_not_onion(self):
        text = '* Onion Big | ₹52 | ₹57 - 68 | 1kg\n* Tomato | ₹30 | ₹33 - 39 | 1kg'
        self.assertEqual(self.quote(text, title='Hyderabad vegetable market')[0], 30)
    def test_variant_price_matches_one_kg_not_default_250g(self):
        text = 'Tomato\nSale price ₹25.00\n250 Gm\nPrice: ₹25\n1 Kg\nPrice: ₹100\nRelated products\nOnion ₹5'
        self.assertEqual(self.quote(text)[0], 100)
    def test_related_prices_are_not_used_for_unpriced_product(self):
        text = 'Tomato\n1 kg\nOut of stock\nWhy shop from us?\nSimilar products\nCandy Tomato ₹94'
        self.assertIsNone(self.quote(text))
    def test_declared_pack_of_two_needs_two_kg_not_one_kg(self):
        self.assertIsNone(self.quote('Tomato 1kg\n₹75', title='Tomato 1kg', name='Tomato 1kg (Pack of 2)'))
    def test_two_500g_variant_is_a_real_total_one_kg_quote(self):
        self.assertEqual(self.quote('Tomato\n500 g\n₹25\n2 x 500 g\n₹49')[0],49)
    def test_ambiguous_unpriced_variants_do_not_use_default(self):
        self.assertIsNone(self.quote('Classic Tomato\n₹1138\n500gm 1Kg\nQuantity: Add 500 g', title='Buy Classic Tomato'))
    def test_wrong_product_never_uses_any_price(self):
        self.assertIsNone(self.quote('Onion\n1kg ₹50', title='Onion 1kg'))
    def test_current_sale_price_is_preferred_to_regular_price(self):
        self.assertEqual(self.quote('Tomato\nRegular price Rs. 42\nSale price Rs. 34', title='Tomato 1kg')[0],34)
    def test_infinite_currency_string_is_rejected(self):
        self.assertIsNone(_extract_quote('₹' + '9' * 400))

if __name__ == '__main__': unittest.main()
