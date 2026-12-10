import json
import os
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from recommend import recommend
from search import filter_books, image_matches

class StorageManager:
    """Unified local file-storage manager for Libjaras AI-Enabled Bookstore (SR-02)."""

    def __init__(self, data_dir="data"):
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self.books_file = os.path.join(self.data_dir, "books.txt")
        self.users_file = os.path.join(self.data_dir, "users.txt")
        self.reviews_file = os.path.join(self.data_dir, "reviews.txt")
        self.orders_file = os.path.join(self.data_dir, "orders.txt")
        self.prohibited_file = os.path.join(self.data_dir, "prohibited_words.txt")
        self.covers_dir = os.path.join(self.data_dir, "covers")
        self.store_info_file = os.path.join(self.data_dir, "store_info.txt")
        self._init_files()

    def _init_files(self):
        defaults = {
            self.books_file: [],
            self.users_file: [],
            self.reviews_file: [],
            self.orders_file: [],
        }
        for path, default_val in defaults.items():
            if not os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(default_val, f, indent=2)
        if not os.path.exists(self.prohibited_file):
            with open(self.prohibited_file, "w", encoding="utf-8") as f:
                f.write("spam\nscam\nfake\n垃圾\n")

    def _read_json(self, path):
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _write_json(self, path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

    # --- Book Catalog Operations (UC-001, UC-002, UC-003, UC-011) ---
    def get_all_books(self):
        return self._read_json(self.books_file)

    def search_books(self, keyword="", genre="", author="", image=None):
        """UC-001. `image` is a path or file object; raises ValueError if unreadable."""
        books = self.get_all_books()
        if image is None:
            return filter_books(books, keyword, genre, author)
        # Closest cover first; keywords and filters only narrow the matches.
        return filter_books(image_matches(image, books, self.covers_dir), keyword, genre, author, rank=False)

    def add_book(self, book_id, title, author, genre, publisher, price, quantity, summary="", cover="", year=None):
        books = self.get_all_books()
        if any(str(b["bookID"]) == str(book_id) for b in books):
            return False, f"Book ID {book_id} is already in use."
        if any(b["title"].lower() == title.lower() and b["author"].lower() == author.lower() for b in books):
            return False, "Duplicate book already exists in catalog."
        books.append({
            "bookID": book_id,
            "title": title,
            "author": author,
            "genre": genre,
            "publisher": publisher,
            "price": float(price),
            "quantity": int(quantity),
            "rating": 0.0,
            "review_count": 0,
            "summary": summary,
            "cover": cover,
            "year": year
        })
        self._write_json(self.books_file, books)
        return True, "Book successfully added."

    def next_book_id(self):
        """Never reuse an ID that an old order or review still points to."""
        used = [b["bookID"] for b in self.get_all_books()]
        used += [r["bookID"] for r in self._read_json(self.reviews_file)]
        used += [i["bookID"] for o in self.get_all_orders() for i in o["items"]]
        return max(map(int, used), default=0) + 1

    def update_inventory(self, book_id, delta):
        books = self.get_all_books()
        for b in books:
            if str(b["bookID"]) == str(book_id):
                if b["quantity"] + delta < 0:
                    return False, "Insufficient inventory."
                b["quantity"] += delta
                self._write_json(self.books_file, books)
                return True, f"Inventory updated to {b['quantity']}."
        return False, "Book not found."

    # --- Recommendations (UC-008) ---
    MAX_HISTORY = 50

    def get_recommendations(self, user_id=None, limit=3):
        """(book, reason) pairs: personal for customers, most popular for everyone else."""
        user = self.get_user(user_id) if user_id else None
        if user and user.get("role") not in ("RC", "VP"):
            user = None
        return recommend(self.get_all_books(), self.get_all_orders(), user, limit)

    def _add_history(self, user_id, field, value):
        user = self.get_user(user_id)
        if user is None:
            return
        history = [v for v in user.get(field, []) if v != value] + [value]
        user[field] = history[-self.MAX_HISTORY:]
        self.upsert_user(user)

    def record_search(self, user_id, query):
        query = " ".join(query.lower().split())
        if query:
            self._add_history(user_id, "searchHistory", query)

    def record_view(self, book_id, user_id=None):
        books = self.get_all_books()
        for b in books:
            if str(b["bookID"]) == str(book_id):
                b["views"] = b.get("views", 0) + 1
                self._write_json(self.books_file, books)
                if user_id:
                    self._add_history(user_id, "viewHistory", b["bookID"])
                return

    # --- Manager Tools (UC-012, UC-013, UC-014) ---
    MIN_RATINGS_FOR_ORDER = 3  # a book needs more than this many ratings

    def get_order_lists(self):
        """(to_order, no_order): more than 3 ratings averaging above 4 / below 2."""
        rated = [b for b in self.get_all_books() if b.get("review_count", 0) > self.MIN_RATINGS_FOR_ORDER]
        return [b for b in rated if b["rating"] > 4], [b for b in rated if b["rating"] < 2]

    def get_finance_summary(self):
        orders = self.get_all_orders()

        def total(field):
            return round(sum(o.get(field, 0) for o in orders), 2)

        return {
            "orders": len(orders),
            "books_sold": sum(i["quantity"] for o in orders for i in o["items"]),
            "sales": total("subtotal"),
            "discounts": total("discount"),
            "tax": total("tax"),
            "fines": total("fine"),
            "charged": total("total"),
        }

    def get_prohibited_words(self):
        return sorted(self._load_prohibited_words() or [])

    def set_prohibited_words(self, words):
        cleaned = sorted({" ".join(w.lower().split()) for w in words} - {""})
        with open(self.prohibited_file, "w", encoding="utf-8") as f:
            f.write("".join(f"{w}\n" for w in cleaned))
        return cleaned

    def reopen_account(self, user_id, deposit):
        """Add money and lift a suspension; the balance must end up positive."""
        user = self.get_user(user_id)
        if user is None:
            return False, "Customer account not found."
        if not user.get("suspended", False):
            return False, "This account is not suspended."
        balance = round(user.get("balance", 0) + deposit, 2)
        if deposit < 0 or balance <= 0:
            return False, f"Deposit more than ${max(0, -user.get('balance', 0)):.2f} to reopen this account."
        user.update(balance=balance, suspended=False, warnings=0)
        self.upsert_user(user)
        return True, f"{user['name']}'s account is open again with a balance of ${balance:.2f}."

    # --- User & VIP Operations (UC-004, UC-010, UC-014) ---
    def get_user(self, user_id):
        for u in self._read_json(self.users_file):
            if u["userID"] == user_id:
                return u
        return None

    def upsert_user(self, user_record):
        users = self._read_json(self.users_file)
        for i, u in enumerate(users):
            if u["userID"] == user_record["userID"]:
                users[i] = user_record
                self._write_json(self.users_file, users)
                return
        users.append(user_record)
        self._write_json(self.users_file, users)


    # --- Review & Moderation Operations (UC-006, UC-013) ---

    # A review with more than this many prohibited words is blocked.
    MAX_PROHIBITED_WORDS = 3
    # A customer with more than this many warnings is penalised:
    # RC -> suspended, VP -> demoted to RC (warnings reset to 0).
    MAX_WARNINGS = 2

    def _has_verified_purchase(self, user_id, book_id, orders=None):
        """Check whether the customer has completed an order containing this book.

        Pass `orders` to reuse an already-loaded order list.
        """

        if orders is None:
            orders = self.get_all_orders()

        for order in orders:
            if (
                str(order.get("userID")) != str(user_id)
                or order.get("status") != "Completed"
            ):
                continue

            for item in order.get("items", []):
                if str(item.get("bookID")) == str(book_id):
                    return True

        return False

    def has_verified_purchase(self, user_id, book_id):
        """Public wrapper used by the UI (verified buyers' reviews weigh more)."""
        return self._has_verified_purchase(user_id, book_id)

    def _load_prohibited_words(self):
        """Return the prohibited-word list, or None if it cannot be read."""

        try:
            with open(self.prohibited_file, "r", encoding="utf-8") as f:
                words = {line.strip().lower() for line in f if line.strip()}
        except (OSError, UnicodeDecodeError):
            return None

        # Longest first so "bad word" is matched before "bad".
        return sorted(words, key=len, reverse=True)

    def _censor_text(self, text):
        """Replace prohibited words with asterisks.

        Returns (censored_text, number_of_prohibited_words_found), or None when
        the word list cannot be read (the review must then not be published).
        Latin words match whole words only, case-insensitively, so "spam" is
        caught in 'Spam!' or '(spam)' but not in 'spammer'. Words in other
        scripts (e.g. Chinese, written without spaces) match anywhere.
        """

        words = self._load_prohibited_words()

        if words is None:
            return None

        count = 0

        def censor(match):
            nonlocal count
            count += 1
            return "*" * len(match.group(0))

        for word in words:
            pattern = re.escape(word)

            if word.isascii():
                pattern = (
                    r"(?<![A-Za-z0-9_])" + pattern + r"(?![A-Za-z0-9_])"
                )

            text = re.sub(pattern, censor, text, flags=re.IGNORECASE)

        return text, count

    def _check_review(self, rating, text):
        """Validate and moderate a review.

        Returns (status, payload, count):
          "invalid" - bad rating/text; payload is a message, no penalty
          "error"   - moderation could not run; nothing is published, no penalty
          "blocked" - too many prohibited words; payload is a message
          "ok"      - payload is the text to publish (prohibited words starred)
        """

        if (
            not isinstance(rating, (int, float))
            or isinstance(rating, bool)
            or not 1 <= rating <= 5
        ):
            return "invalid", "Rating must be between 1 and 5.", 0

        if not isinstance(text, str):
            return "invalid", "Review must be text.", 0

        text = text.strip()

        if not text:
            return "invalid", "Review cannot be empty.", 0

        moderated = self._censor_text(text)

        if moderated is None:
            return "error", (
                "Your review could not be checked right now, so it has not "
                "been published. Please try again later."
            ), 0

        censored, count = moderated

        if count > self.MAX_PROHIBITED_WORDS:
            return "blocked", (
                f"Review blocked: it contains {count} prohibited words "
                f"(the maximum allowed is {self.MAX_PROHIBITED_WORDS})."
            ), count

        return "ok", censored, count

    def _apply_review_penalty(self, user_id):
        """Give a customer one warning for a blocked review (UC-013 steps 7-8).

        RC: suspended once warnings exceed MAX_WARNINGS.
        VP: demoted to RC once warnings exceed MAX_WARNINGS, warnings reset to 0
            (so a further MAX_WARNINGS + 1 warnings suspend them as an RC).
        Returns {"warnings": int, "action": None | "suspended" | "demoted"}.
        """

        users = self._read_json(self.users_file)

        user = next(
            (u for u in users if str(u.get("userID")) == str(user_id)),
            None
        )

        if user is None or user.get("role") not in ("RC", "VP"):
            return {"warnings": 0, "action": None}

        warnings = int(user.get("warnings", 0)) + 1
        action = None

        if warnings > self.MAX_WARNINGS:
            if user["role"] == "VP":
                user["role"] = "RC"
                # Earlier purchases no longer count toward the next promotion.
                user["vipBaseline"] = {
                    "orders": len(self.get_user_orders(user_id)),
                    "spent": user.get("totalSpent", 0),
                }
                warnings = 0
                action = "demoted"
            else:
                user["suspended"] = True
                action = "suspended"

        user["warnings"] = warnings
        self._write_json(self.users_file, users)

        return {"warnings": warnings, "action": action}

    def _penalty_message(self, outcome):
        limit = self.MAX_WARNINGS + 1

        if outcome["action"] == "suspended":
            return (
                f"That was warning {limit} of {limit}, so your account has "
                "been suspended. Please contact a manager."
            )

        if outcome["action"] == "demoted":
            return (
                f"You have reached {limit} warnings, so your VIP status has "
                "been removed and you are now a Regular Customer. Your "
                "warnings have been reset to 0."
            )

        if outcome["warnings"]:
            return (
                f"You have received a warning ({outcome['warnings']} of "
                f"{limit})."
            )

        return ""

    def _screen_review(self, user_id, rating, text):
        """Validate and moderate; penalise the author if the review is blocked.

        Returns (True, text_to_publish, censored_word_count) or
        (False, message, 0).
        """

        status, payload, count = self._check_review(rating, text)

        if status == "ok":
            return True, payload, count

        if status == "blocked":
            outcome = self._apply_review_penalty(user_id)
            return False, f"{payload} {self._penalty_message(outcome)}".strip(), 0

        return False, payload, 0

    @staticmethod
    def _censor_note(count):
        if not count:
            return ""

        noun = "word was" if count == 1 else "words were"
        return f" {count} prohibited {noun} replaced with asterisks."

    def submit_review(self, user_id, book_id, rating, text):
        """Submit one review per customer per book."""

        books = self.get_all_books()

        book = next(
            (
                b for b in books
                if str(b["bookID"]) == str(book_id)
            ),
            None
        )

        if book is None:
            return False, "Book not found."

        reviews = self._read_json(self.reviews_file)

        # Prevent duplicate reviews (checked before moderation so a request
        # that would be rejected anyway can never cost the customer a warning)
        existing = next(
            (
                r for r in reviews
                if str(r["userID"]) == str(user_id)
                and str(r["bookID"]) == str(book_id)
            ),
            None
        )

        if existing:
            return False, (
                "You have already reviewed this book. "
                "You can edit your existing review instead."
            )

        valid, result, censored = self._screen_review(user_id, rating, text)

        if not valid:
            return False, result

        verified = self._has_verified_purchase(
            user_id, book_id
        )

        reviews.append({
            "userID": user_id,
            "bookID": book_id,
            "rating": rating,
            "text": result,
            "verifiedPurchase": verified,
            "timestamp": datetime.now().isoformat()
        })

        self._write_json(self.reviews_file, reviews)

        self._recalculate_book_rating(book_id, reviews)

        return True, (
            "Review approved and published."
            + self._censor_note(censored)
        )

    def edit_review(self, user_id, book_id, rating, text):
        """Edit an existing review without creating another record.

        A blocked edit leaves the existing review untouched (and still
        counts as a warning for the author).
        """

        reviews = self._read_json(self.reviews_file)

        existing = next(
            (
                r for r in reviews
                if str(r["userID"]) == str(user_id)
                and str(r["bookID"]) == str(book_id)
            ),
            None
        )

        if existing is None:
            return False, "No existing review was found."

        valid, result, censored = self._screen_review(user_id, rating, text)

        if not valid:
            return False, result

        existing["rating"] = rating
        existing["text"] = result
        existing["timestamp"] = datetime.now().isoformat()

        existing["verifiedPurchase"] = (
            self._has_verified_purchase(user_id, book_id)
        )

        self._write_json(self.reviews_file, reviews)

        self._recalculate_book_rating(book_id, reviews)

        return True, (
            "Your review has been updated."
            + self._censor_note(censored)
        )

    def get_book_reviews(self, book_id):
        """Return reviews for a book with current purchase verification."""

        reviews = self._read_json(self.reviews_file)

        book_reviews = [
            review for review in reviews
            if str(review["bookID"]) == str(book_id)
        ]

        # Refresh verification status using completed order history
        orders = self.get_all_orders()
        changed = False

        for review in book_reviews:
            verified = self._has_verified_purchase(
                review["userID"],
                book_id,
                orders
            )

            if review.get("verifiedPurchase") != verified:
                review["verifiedPurchase"] = verified
                changed = True

        if changed:
            self._write_json(self.reviews_file, reviews)

            self._recalculate_book_rating(book_id, reviews)

        return book_reviews

    def get_user_book_review(self, user_id, book_id):
        """Find a customer's existing review for a particular book."""

        reviews = self.get_book_reviews(book_id)

        return next(
            (
                review for review in reviews
                if str(review["userID"]) == str(user_id)
            ),
            None
        )

    def _recalculate_book_rating(self, book_id, reviews):
        """Recalculate weighted average and unique review count."""

        book_reviews = [
            r for r in reviews
            if str(r["bookID"]) == str(book_id)
        ]

        if not book_reviews:
            average = 0.0
        else:
            weighted_total = 0
            total_weight = 0

            for review in book_reviews:
                weight = (
                    2 if review.get("verifiedPurchase", False)
                    else 1
                )

                weighted_total += review["rating"] * weight
                total_weight += weight

            average = round(
                weighted_total / total_weight, 2
            )

        books = self.get_all_books()

        for book in books:
            if str(book["bookID"]) == str(book_id):
                book["rating"] = average
                book["review_count"] = len(book_reviews)
                break

        self._write_json(self.books_file, books)

    # --- Order and Checkout Operations ---
    def get_all_users(self):
        return self._read_json(self.users_file)

    def get_all_orders(self):
        return self._read_json(self.orders_file)

    def get_user_orders(self, user_id):
        return [
            order for order in self.get_all_orders()
            if order["userID"] == user_id
        ]

    def _generate_order_id(self, orders):
        highest = 0

        for order in orders:
            order_id = order.get("orderID", "")

            if order_id.startswith("ORD-"):
                try:
                    number = int(order_id.split("-")[1])
                    highest = max(highest, number)
                except ValueError:
                    continue

        return f"ORD-{highest + 1:04d}"

    
    def checkout(self, user_id, cart):
        """Process a shopping cart, apply discounts and tax, and update VIP status."""

        CENT = Decimal("0.01")
        TAX_RATE = Decimal("0.0875")
        VIP_DISCOUNT_RATE = Decimal("0.10")
        VIP_SPENDING_THRESHOLD = Decimal("200.00")
        VIP_ORDER_THRESHOLD = 3

        def money(value):
            return Decimal(str(value)).quantize(
                CENT, rounding=ROUND_HALF_UP
            )

        # Validate customer
        users = self.get_all_users()

        user = next(
            (u for u in users if u["userID"] == user_id),
            None
        )

        if user is None:
            return False, "Customer account not found.", None

        if user.get("role") not in ("RC", "VP"):
            return False, "Only RC and VP customers can purchase.", None

        if user.get("suspended", False):
            return False, "Your account is suspended.", None

        if not cart:
            return False, "Your shopping cart is empty.", None

        # Load catalog and orders
        books = self.get_all_books()
        orders = self.get_all_orders()

        subtotal = Decimal("0.00")
        order_items = []
        inventory_updates = []

        # Validate all cart items before modifying anything
        for book_id, quantity in cart.items():

            if (
                not isinstance(quantity, int)
                or isinstance(quantity, bool)
                or quantity <= 0
            ):
                return False, "Invalid book quantity.", None

            book = next(
                (
                    b for b in books
                    if str(b["bookID"]) == str(book_id)
                ),
                None
            )

            if book is None:
                return False, f"Book {book_id} not found.", None

            stock = int(book.get("quantity", 0))

            if stock < quantity:
                return False, (
                    f"Insufficient stock for {book['title']}. "
                    f"Only {stock} copies remain."
                ), None

            try:
                price = money(book["price"])
            except Exception:
                return False, "Invalid book price.", None

            if not price.is_finite() or price < 0:
                return False, "Invalid book price.", None

            item_total = price * quantity
            subtotal += item_total

            order_items.append({
                "bookID": book["bookID"],
                "title": book["title"],
                "quantity": quantity,
                "unitPrice": float(price)
            })

            inventory_updates.append((book, quantity))

        subtotal = money(subtotal)

        # Calculate VIP discount
        is_vip = user.get("role") == "VP"

        discount_rate = (
            VIP_DISCOUNT_RATE if is_vip else Decimal("0.00")
        )

        discount = money(subtotal * discount_rate)

        # Calculate tax after discount
        taxable_amount = subtotal - discount
        tax = money(taxable_amount * TAX_RATE)

        # Fine customers whose order costs more than their balance
        balance = money(user.get("balance", 0))
        charge = money(subtotal - discount + tax)

        fine = (
            Decimal("1.00")
            if charge > balance
            else Decimal("0.00")
        )

        total = money(charge + fine)

        new_balance = money(balance - total)

        # Update customer spending
        previous_spending = money(user.get("totalSpent", 0))
        new_spending = money(previous_spending + subtotal)

        user["balance"] = float(new_balance)
        user["totalSpent"] = float(new_spending)

        # Preserve purchase history
        user.setdefault("purchaseHistory", [])

        # Promote regular customers after more than 3 orders or $200 spent
        promoted = False
        baseline = user.get("vipBaseline", {"orders": 0, "spent": 0})
        order_count = len(self.get_user_orders(user_id)) + 1 - baseline["orders"]
        counted_spending = new_spending - money(baseline["spent"])

        if user.get("role") == "RC" and (
            order_count > VIP_ORDER_THRESHOLD
            or counted_spending > VIP_SPENDING_THRESHOLD
        ):
            user["role"] = "VP"
            promoted = True

        # Suspend account if balance becomes negative
        if new_balance < 0:
            user["suspended"] = True

        # Generate order
        order_id = self._generate_order_id(orders)

        order = {
            "orderID": order_id,
            "userID": user_id,
            "items": order_items,
            "subtotal": float(subtotal),
            "discountRate": float(discount_rate),
            "discount": float(discount),
            "taxRate": float(TAX_RATE),
            "tax": float(tax),
            "fine": float(fine),
            "total": float(total),
            "timestamp": datetime.now().isoformat(),
            "status": "Completed"
        }

        user["purchaseHistory"].append(order_id)

        # Update inventory
        for book, quantity in inventory_updates:
            book["quantity"] = int(book.get("quantity", 0)) - quantity

        # Persist changes
        self._write_json(self.books_file, books)
        self._write_json(self.users_file, users)

        orders.append(order)
        self._write_json(self.orders_file, orders)

        # Generate confirmation message
        message = f"Order {order_id} completed successfully!"

        if discount > 0:
            message += " Your 10% VIP discount was applied."

        if fine > 0:
            message += " A $1.00 insufficient-balance fine was applied."

        if promoted:
            message += " Congratulations! You have been promoted to VIP!"

        if new_balance < 0:
            message += " Your account is now suspended."

        return True, message, order