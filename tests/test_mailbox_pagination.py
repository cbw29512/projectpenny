"""No live network: exercise complete bounded comment enumeration."""
import unittest
from unittest.mock import Mock

from penny.mailbox.pagination import all_comments, MAX_PAGES, PAGE_SIZE
from penny.mailbox.github import GitHub


class PaginationTests(unittest.TestCase):
    def test_two_pages_complete(self):
        first = [{"id": n} for n in range(1, PAGE_SIZE + 1)]
        second = [{"id": PAGE_SIZE + 1}]
        read = Mock(side_effect=[(first, True), (second, False)])
        self.assertEqual(all_comments(read), first + second)
        self.assertEqual([call.args for call in read.call_args_list], [(1,), (2,)])

    def test_last_page_empty(self):
        self.assertEqual(all_comments(lambda page: ([], False)), [])

    def test_duplicate_id_refuses_entire_scan(self):
        read = Mock(side_effect=[([{"id": 1}], True), ([{"id": 1}], False)])
        with self.assertRaises(ValueError):
            all_comments(read)

    def test_rollover_limit_no_partial_results(self):
        read = Mock(side_effect=lambda page: ([{"id": page}], True))
        with self.assertRaisesRegex(RuntimeError, "rollover"):
            all_comments(read)
        self.assertEqual(read.call_count, MAX_PAGES)

    def test_invalid_page_refused(self):
        for response in [([], True), ([{"id": True}], False),
                         ([{"id": 1}], "yes"), ({"id": 1}, False)]:
            with self.subTest(response=response), self.assertRaises(ValueError):
                all_comments(lambda page: response)

    def test_only_fixed_comment_routes(self):
        client = GitHub.__new__(GitHub)
        client.issue = "/issues/3"
        client._request = Mock(side_effect=[([{"id": 1}], True),
                                           ([{"id": 2}], False)])
        self.assertEqual(client.comments(), [{"id": 1}, {"id": 2}])
        self.assertEqual([c.args[0] for c in client._request.call_args_list],
            ["/issues/3/comments?per_page=100&page=1",
             "/issues/3/comments?per_page=100&page=2"])
        self.assertTrue(all(c.kwargs == {"comment_page": True}
                            for c in client._request.call_args_list))
