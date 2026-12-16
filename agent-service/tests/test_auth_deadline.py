import unittest

from auth_deadline import calculate_socket_deadline


class SocketDeadlineTests(unittest.TestCase):
    def test_jwt_expiry_shortens_socket_lifetime(self):
        self.assertEqual(calculate_socket_deadline({"exp": 1050}, 1800, now=1000), 1050.0)

    def test_configured_cap_shortens_socket_lifetime(self):
        self.assertEqual(calculate_socket_deadline({"exp": 5000}, 1800, now=1000), 2800.0)

    def test_expired_token_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_socket_deadline({"exp": 999}, 1800, now=1000)

    def test_missing_expiry_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_socket_deadline({}, 1800, now=1000)

    def test_non_finite_expiry_is_rejected(self):
        for expiry in (float("nan"), float("inf"), float("-inf")):
            with self.subTest(expiry=expiry), self.assertRaises(ValueError):
                calculate_socket_deadline({"exp": expiry}, 1800, now=1000)

    def test_boolean_expiry_is_rejected(self):
        with self.assertRaises(ValueError):
            calculate_socket_deadline({"exp": True}, 1800, now=1000)

    def test_non_positive_lifetime_is_rejected(self):
        for lifetime in (0, -1, True):
            with self.subTest(lifetime=lifetime), self.assertRaises(ValueError):
                calculate_socket_deadline({"exp": 5000}, lifetime, now=1000)


if __name__ == "__main__":
    unittest.main()
