import io
import os
import sys
import tempfile
import unittest

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "src")]

from services.manager_service import DENIED, remove_book, save_book, update_customer  # noqa: E402
from storage_manager import StorageManager  # noqa: E402

BOOK = {"title": "Emma", "author": "Jane Austen", "genre": "Romance", "publisher": "Murray",
        "price": 9.99, "quantity": 3, "year": 1815, "summary": "A matchmaker."}


class ManagerServiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = StorageManager(tmp.name)
        for user_id, role in (("MR1", "MR"), ("RC1", "RC"), ("VP1", "VP")):
            self.db.upsert_user({"userID": user_id, "name": user_id, "role": role, "balance": 50.0, "suspended": False})

    def test_only_managers(self):
        save_book(self.db, "MR1", BOOK)
        for actor in ("RC1", "VP1", None, "NOPE"):
            self.assertEqual(save_book(self.db, actor, {**BOOK, "title": "X"}), (False, DENIED))
            self.assertEqual(remove_book(self.db, actor, 1), (False, DENIED))
            self.assertEqual(update_customer(self.db, actor, "RC1", 999, "VP", False), (False, DENIED))

    def test_added_book_is_searchable_and_sellable(self):
        self.assertTrue(save_book(self.db, "MR1", BOOK)[0])
        self.assertEqual(len(self.db.search_books("emma")), 1)
        self.assertTrue(self.db.checkout("RC1", {1: 1})[0])

    def test_uploaded_cover_works_for_picture_search(self):
        image = Image.linear_gradient("L").resize((300, 400))
        data = io.BytesIO()
        image.save(data, "PNG")
        self.assertTrue(save_book(self.db, "MR1", BOOK, cover=data.getvalue())[0])
        self.assertEqual(self.db.search_books(image=io.BytesIO(data.getvalue()))[0]["title"], "Emma")
        self.assertFalse(save_book(self.db, "MR1", {**BOOK, "title": "Y"}, cover=b"nope")[0])
        self.assertEqual(len(self.db.get_all_books()), 1)

    def test_invalid_books_are_rejected(self):
        save_book(self.db, "MR1", BOOK)
        for bad in ({}, {"title": " "}, {"title": "N", "price": 0}, {"title": "N", "price": "x"},
                    {"title": "N", "quantity": -1}, {"title": "N", "year": 2999}, {"title": "N", "genre": None}):
            self.assertFalse(save_book(self.db, "MR1", {**BOOK, **bad})[0], bad)
        self.assertEqual(len(self.db.get_all_books()), 1)

    def test_update_keeps_rating_and_changes_stock(self):
        save_book(self.db, "MR1", BOOK)
        self.db.submit_review("RC1", 1, 4, "ok")
        self.assertTrue(save_book(self.db, "MR1", {**BOOK, "quantity": 0}, 1)[0])
        book = self.db.get_all_books()[0]
        self.assertEqual((book["quantity"], book["rating"]), (0, 4.0))
        self.assertFalse(self.db.checkout("RC1", {1: 1})[0])

    def test_removed_id_is_not_reused_after_a_sale(self):
        save_book(self.db, "MR1", BOOK)
        self.db.checkout("RC1", {1: 1})
        self.assertTrue(remove_book(self.db, "MR1", 1)[0])
        self.assertEqual(self.db.next_book_id(), 2)

    def test_update_customer(self):
        self.assertTrue(update_customer(self.db, "MR1", "RC1", 75, "VP", False)[0])
        user = self.db.get_user("RC1")
        self.assertEqual((user["balance"], user["role"]), (75, "VP"))
        self.assertFalse(update_customer(self.db, "MR1", "RC1", -1, "VP", False)[0])
        self.assertFalse(update_customer(self.db, "MR1", "MR1", 5, "RC", False)[0])
        update_customer(self.db, "MR1", "RC1", 0, "VP", True)
        self.assertFalse(update_customer(self.db, "MR1", "RC1", 0, "VP", False)[0])
        self.assertTrue(update_customer(self.db, "MR1", "RC1", 10, "VP", False)[0])


if __name__ == "__main__":
    unittest.main()
