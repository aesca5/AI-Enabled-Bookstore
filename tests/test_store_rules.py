import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from storage_manager import StorageManager  # noqa: E402


class StoreCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = StorageManager(tmp.name)
        self.db.add_book(1, "Dune", "Frank Herbert", "Sci-Fi", "Chilton", 20, 50)
        self.db.add_book(2, "Dune Messiah", "Frank Herbert", "Sci-Fi", "Putnam", 10, 50)
        self.db.add_book(3, "Foundation", "Isaac Asimov", "Sci-Fi", "Gnome", 10, 50)
        self.db.add_book(4, "Emma", "Jane Austen", "Romance", "Murray", 10, 50)
        self.db.add_book(5, "Persuasion", "Jane Austen", "Romance", "Murray", 10, 50)
        self.add_user("RC1", "RC")
        self.add_user("VP1", "VP")
        self.add_user("MR1", "MR")

    def add_user(self, user_id, role, balance=1000.0):
        self.db.upsert_user({"userID": user_id, "name": user_id, "role": role, "balance": balance, "suspended": False})

    def set(self, user_id, **fields):
        self.db.upsert_user({**self.db.get_user(user_id), **fields})

    def picks(self, user_id=None, **kw):
        return [b["bookID"] for b, _ in self.db.get_recommendations(user_id, **kw)]


class RecommendationTest(StoreCase):
    def test_guest_and_manager_see_most_purchased_and_browsed(self):
        self.db.checkout("RC1", {4: 2})
        self.db.record_view(3)
        self.assertEqual(self.picks(), [4, 3, 1])
        self.assertEqual(self.picks("MR1"), [4, 3, 1])

    def test_different_histories_give_different_picks(self):
        self.db.checkout("RC1", {1: 1})
        self.db.checkout("VP1", {4: 1})
        self.assertEqual(self.picks("RC1")[:2], [2, 3])  # same author before same genre
        self.assertEqual(self.picks("VP1")[0], 5)

    def test_reason_names_the_purchase(self):
        self.db.checkout("RC1", {1: 1})
        self.assertEqual(self.db.get_recommendations("RC1")[0][1], "Because you bought Dune")

    def test_search_and_view_history_are_used(self):
        self.db.record_search("RC1", "  Austen ")
        self.assertEqual(self.picks("RC1", limit=2), [4, 5])
        self.db.record_view(3, "VP1")
        self.assertEqual(self.picks("VP1")[0], 3)

    def test_new_customer_falls_back_to_popular(self):
        self.assertEqual(self.picks("RC1"), self.picks())

    def test_sold_out_and_purchased_books_are_skipped(self):
        self.db.checkout("RC1", {1: 1})
        self.db.update_inventory(2, -50)
        self.assertEqual(self.picks("RC1", limit=9), [3, 4, 5, 1])  # owned book only as a last resort

    def test_repeatable(self):
        self.db.checkout("RC1", {1: 1})
        self.assertEqual(self.picks("RC1"), self.picks("RC1"))

    def test_history_has_no_duplicates_and_is_capped(self):
        for i in range(60):
            self.db.record_search("RC1", f"q{i}")
        self.db.record_search("RC1", "q59")
        history = self.db.get_user("RC1")["searchHistory"]
        self.assertEqual((len(history), history[-1], history.count("q59")), (50, "q59", 1))


class CheckoutRulesTest(StoreCase):
    def test_affordable_vip_order_is_not_fined(self):
        self.set("VP1", balance=9.80)  # 10.00 - 10% + 8.75% tax = 9.79
        _, _, order = self.db.checkout("VP1", {2: 1})
        self.assertEqual((order["fine"], order["total"]), (0.0, 9.79))
        self.assertFalse(self.db.get_user("VP1")["suspended"])

    def test_tax_counts_toward_the_balance(self):
        self.set("RC1", balance=10.50)  # 10.00 + tax = 10.88
        _, _, order = self.db.checkout("RC1", {2: 1})
        self.assertEqual(order["fine"], 1.0)
        self.assertTrue(self.db.get_user("RC1")["suspended"])

    def test_fourth_purchase_promotes(self):
        for _ in range(3):
            self.db.checkout("RC1", {2: 1})
        self.assertEqual(self.db.get_user("RC1")["role"], "RC")
        self.db.checkout("RC1", {2: 1})
        self.assertEqual(self.db.get_user("RC1")["role"], "VP")

    def test_spending_over_200_promotes(self):
        self.db.checkout("RC1", {1: 10})
        self.assertEqual(self.db.get_user("RC1")["role"], "RC")
        self.db.checkout("RC1", {2: 1})
        self.assertEqual(self.db.get_user("RC1")["role"], "VP")

    def test_demoted_vip_must_qualify_again(self):
        for _ in range(4):
            self.db.checkout("VP1", {1: 3})
        for _ in range(3):
            self.db.submit_review("VP1", 1, 1, "spam spam spam spam")
        self.assertEqual(self.db.get_user("VP1")["role"], "RC")
        self.db.checkout("VP1", {2: 1})
        self.assertEqual(self.db.get_user("VP1")["role"], "RC")

    def test_older_orders_stay_in_history(self):
        self.db.checkout("RC1", {2: 1})
        self.set("RC1", purchaseHistory=[])
        self.db.checkout("RC1", {2: 1})
        self.assertEqual(len(self.db.get_user_orders("RC1")), 2)


class ManagerToolsTest(StoreCase):
    def rate(self, book_id, ratings):
        for i, rating in enumerate(ratings):
            self.assertTrue(self.db.submit_review(f"VS-{i}", book_id, rating, "ok")[0])

    def test_order_lists_need_more_than_three_ratings(self):
        self.rate(1, [5, 5, 5])
        self.rate(2, [5, 5, 4, 5])
        self.rate(3, [1, 2, 1, 2])
        self.rate(4, [4, 4, 4, 4])
        to_order, no_order = self.db.get_order_lists()
        self.assertEqual([b["bookID"] for b in to_order], [2])
        self.assertEqual([b["bookID"] for b in no_order], [3])

    def test_reopen_needs_positive_balance(self):
        self.set("RC1", balance=-5.0, suspended=True, warnings=3)
        self.assertFalse(self.db.reopen_account("RC1", 5)[0])
        self.assertTrue(self.db.reopen_account("RC1", 25)[0])
        user = self.db.get_user("RC1")
        self.assertEqual((user["balance"], user["suspended"], user["warnings"]), (20.0, False, 0))
        self.assertFalse(self.db.reopen_account("RC1", 5)[0])

    def test_prohibited_words_round_trip(self):
        self.assertEqual(self.db.set_prohibited_words(["Darn ", "", "darn", "rats"]), ["darn", "rats"])
        self.db.submit_review("RC1", 1, 3, "darn good spam")
        self.assertEqual(self.db.get_book_reviews(1)[0]["text"], "**** good spam")

    def test_finance_summary(self):
        self.db.checkout("RC1", {2: 2})
        self.db.checkout("VP1", {2: 1})
        f = self.db.get_finance_summary()
        self.assertEqual((f["orders"], f["books_sold"], f["sales"], f["discounts"]), (2, 3, 30.0, 1.0))
        self.assertEqual(f["charged"], round(f["sales"] - f["discounts"] + f["tax"] + f["fines"], 2))

    def test_book_ids(self):
        self.assertEqual(self.db.next_book_id(), 6)
        self.assertFalse(self.db.add_book("5", "New", "Author", "G", "P", 1, 1)[0])
        self.assertTrue(self.db.update_inventory("1", -1)[0])


if __name__ == "__main__":
    unittest.main()
