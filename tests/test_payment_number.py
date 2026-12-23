import unittest

from admin_pay import normalize_payment_number


class PaymentNumberTests(unittest.TestCase):
    def test_card_number_with_spaces_is_normalized(self):
        self.assertEqual(normalize_payment_number("8600 1234 5678 9012"), "8600123456789012")

    def test_uzbek_phone_number_with_plus_is_accepted(self):
        self.assertEqual(normalize_payment_number("+998 (90) 123-45-67"), "+998901234567")

    def test_invalid_or_too_short_number_is_rejected(self):
        self.assertIsNone(normalize_payment_number("12 34 ABC"))
        self.assertIsNone(normalize_payment_number("1234567"))


if __name__ == "__main__":
    unittest.main()
