"""Printify discovery is read-only and never projects arbitrary provider fields."""
import unittest
from unittest.mock import patch, MagicMock
from penny.business import printify_discovery as api


class PrintifyDiscoveryTests(unittest.TestCase):
    def test_shop_projection(self):
        with patch.object(api, "_get", return_value=[
                {"id": 12, "title": "Test shop", "sales_channel": "example",
                 "private_field": "omit"}]) as get:
            self.assertEqual(api.discover_shops("synthetic"), [
                {"id": 12, "title": "Test shop", "sales_channel": "example"}])
            get.assert_called_once_with("synthetic", "/shops.json")

    def test_catalog_filter(self):
        with patch.object(api, "_get", return_value=[
                {"id": 12, "title": "Kiss-Cut Stickers"},
                {"id": 13, "title": "Shirt"}]):
            self.assertEqual(api.discover_stickers("synthetic"),
                             [{"id": 12, "title": "Kiss-Cut Stickers"}])

    def test_fixed_https_get_and_no_redirect(self):
        with patch.object(api, "build_opener") as build:
            opener = build.return_value
            response = opener.open.return_value.__enter__.return_value
            response.status = 200
            response.read.return_value = b"[]"
            self.assertEqual(api.discover_shops("synthetic"), [])
            request = opener.open.call_args.args[0]
            self.assertEqual(request.full_url, "https://api.printify.com/v1/shops.json")
            self.assertEqual(request.get_method(), "GET")
            self.assertEqual(request.get_header("Authorization"), "Bearer synthetic")
            self.assertIsInstance(build.call_args.args[0], api.NoRedirect)
            self.assertIsNone(api.NoRedirect().redirect_request(
                None, None, 302, "", {}, "https://elsewhere.invalid"))
            opener.open.assert_called_once()

    def test_fail_closed(self):
        for raw in ({"error": "private"}, [{"id": True, "title": "x"}],
                    [{"id": 1, "title": "x"}, {"id": 1, "title": "y"}]):
            with patch.object(api, "_get", return_value=raw):
                with self.assertRaisesRegex(RuntimeError, "catalog discovery unavailable"):
                    api.discover_stickers("synthetic")
        with patch.object(api, "build_opener") as build:
            with self.assertRaises(RuntimeError):
                api.discover_shops("bad\nvalue")
            build.assert_not_called()
