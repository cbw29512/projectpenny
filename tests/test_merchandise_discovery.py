"""Read-only catalog candidates; no real API, product writes or purchases."""
import unittest
from unittest.mock import patch

from penny.business import printify_discovery as api


class MerchandiseDiscoveryTests(unittest.TestCase):
    def test_one_request_all_four_product_types(self):
        fixture = [
            {"id": 1, "title": "Ceramic Mug", "private": "discard"},
            {"id": 2, "title": "Unisex T-Shirt"},
            {"id": 3, "title": "Pullover Hoodie"},
            {"id": 4, "title": "Kiss-Cut Stickers"},
            {"id": 5, "title": "Notebook"},
            {"id": 6, "title": "Mugshot Poster"},
        ]
        with patch.object(api, "_get", return_value=fixture) as get:
            self.assertEqual(api.discover_merchandise("synthetic"), {
                "mug": [{"id": 1, "title": "Ceramic Mug"}],
                "shirt": [{"id": 2, "title": "Unisex T-Shirt"}],
                "hoodie": [{"id": 3, "title": "Pullover Hoodie"}],
                "sticker": [{"id": 4, "title": "Kiss-Cut Stickers"}],
            })
            get.assert_called_once_with("synthetic", "/catalog/blueprints.json")

    def test_missing_category_is_empty_not_fabricated(self):
        with patch.object(api, "_get", return_value=[]):
            self.assertEqual(api.discover_merchandise("synthetic"), {
                "mug": [], "shirt": [], "hoodie": [], "sticker": []})

    def test_invalid_catalog_refused(self):
        with patch.object(api, "_get", return_value=[{"id": True, "title": "Mug"}]):
            with self.assertRaisesRegex(RuntimeError, "discovery unavailable"):
                api.discover_merchandise("synthetic")
