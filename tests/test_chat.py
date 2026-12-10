import os
import shutil
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

import chat  # noqa: E402
from storage_manager import StorageManager  # noqa: E402


class ChatTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = StorageManager(tmp.name)
        shutil.copy(os.path.join(ROOT, "data", "store_info.txt"), tmp.name)
        self.db.add_book(1, "Dune", "Frank Herbert", "Sci-Fi", "C", 19.99, 12, "Desert planet.", year=1965)
        self.db.add_book(2, "Foundation", "Isaac Asimov", "Sci-Fi", "G", 12.99, 8, "Galactic empire.")
        self.db.add_book(3, "Emma", "Jane Austen", "Romance", "M", 9.99, 3, "A matchmaker.")
        self.db.add_book(4, "Persuasion", "Jane Austen", "Romance", "M", 8.99, 0, "Second chances.")
        for user_id, role in (("U001", "VP"), ("U002", "MR"), ("U003", "RC")):
            self.db.upsert_user({"userID": user_id, "name": user_id, "role": role, "balance": 100.0, "suspended": False})
        self.db.checkout("U003", {1: 1})
        self.db.checkout("U001", {2: 1})

    def ask(self, question, role="VS", user_id=None, llm=None, **kw):
        self.llm_calls = []

        def fake(system, history, q):
            self.llm_calls.append(system)
            return llm

        return chat.reply(question, self.db, role, user_id, llm=fake, **kw)

    def test_finance_is_for_managers_only(self):
        self.assertIn("2 orders", self.ask("Show me the finance report", "MR", "U002")["text"])
        for role, user_id in (("VS", None), ("RC", "U003"), ("VP", "U001")):
            self.assertIn("Only managers", self.ask("Show me the finance report", role, user_id)["text"])
        self.assertEqual(self.llm_calls, [])

    def test_account_answers_grow_with_role(self):
        question = "What is my balance?"
        self.assertIn("sign in", self.ask(question)["text"])
        customer = self.ask(question, "RC", "U003")["text"]
        self.assertIn("Dune", customer)
        self.assertNotIn("saved", customer)
        self.assertIn("saved", self.ask(question, "VP", "U001")["text"])
        self.assertEqual(self.llm_calls, [])

    def test_customers_cannot_look_up_each_other(self):
        self.assertIn("Only managers", self.ask("What is the balance of U001?", "RC", "U003")["text"])
        self.assertIn("balance", self.ask("What is the balance of U001?", "MR", "U002")["text"])

    def test_store_question_uses_files_with_and_without_model(self):
        question = "How do I become a VIP?"
        offline = self.ask(question)
        self.assertIn("more than 3 purchases", offline["text"])
        self.assertEqual(offline["source"], chat.FILES)
        online = self.ask(question, llm="Buy more than 3 times.")
        self.assertEqual((online["text"], online["source"]), ("Buy more than 3 times.", chat.FILES_LLM))
        self.assertIn("more than 3 purchases", self.llm_calls[0])

    def test_manager_notes_are_hidden_from_others(self):
        titles = lambda role: [t for t, _ in chat.load_sections(self.db.store_info_file, role)]
        self.assertIn("Order lists for managers", titles("MR"))
        self.assertNotIn("Order lists for managers", titles("VP"))

    def test_other_questions_go_to_the_model(self):
        answer = self.ask("What is the capital of France?", llm="Paris.")
        self.assertEqual((answer["text"], answer["source"]), ("Paris.", chat.LLM))
        self.assertEqual(self.ask("What is the capital of France?")["source"], chat.OFFLINE)

    def test_policy_question_is_not_an_account_lookup(self):
        self.assertIn("$1 fine", self.ask("What happens if I go over my balance?", "RC", "U003")["text"].replace("\\", ""))

    def test_unknown_title_is_not_sent_to_the_model(self):
        self.assertIn("couldn't find", self.ask("Do you sell Harry Potter?", llm="Yes!")["text"])

    def test_book_questions(self):
        answer = self.ask("How much is Dune?")
        self.assertEqual(answer["books"], [1])
        self.assertIn("19.99", answer["text"])
        self.assertEqual(self.ask("Recommend a science fiction book")["books"], [1, 2])
        self.assertEqual(self.ask("Anything by Austen?")["books"], [3])  # Persuasion is sold out
        self.assertEqual(self.ask("books under $10")["books"], [3])
        self.assertEqual(self.ask("Something like Dune")["books"], [2])

    def test_follow_ups_refer_to_the_last_books(self):
        self.assertEqual(self.ask("Tell me about the second one", last_books=[1, 2])["books"], [2])
        self.assertEqual(self.ask("How much is it?", last_books=[1, 2])["books"], [1])

    def test_unreachable_model_returns_none(self):
        original, chat.OLLAMA_URL = chat.OLLAMA_URL, "http://127.0.0.1:9/api/chat"
        self.addCleanup(setattr, chat, "OLLAMA_URL", original)
        self.assertIsNone(chat.ask_llm("s", [], "q"))


if __name__ == "__main__":
    unittest.main()
