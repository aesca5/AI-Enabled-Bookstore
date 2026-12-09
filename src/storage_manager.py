import json
import os
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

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

    def add_book(self, book_id, title, author, genre, publisher, price, quantity, summary="", cover=""):
        books = self.get_all_books()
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
            "cover": cover
        })
        self._write_json(self.books_file, books)
        return True, "Book successfully added."

    def update_inventory(self, book_id, delta):
        books = self.get_all_books()
        for b in books:
            if b["bookID"] == book_id:
                if b["quantity"] + delta < 0:
                    return False, "Insufficient inventory."
                b["quantity"] += delta
                self._write_json(self.books_file, books)
                return True, f"Inventory updated to {b['quantity']}."
        return False, "Book not found."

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

    def _has_verified_purchase(self, user_id, book_id):
        """Check whether the customer has completed an order containing this book."""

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

    def _validate_review(self, rating, text):
        """Validate rating and moderate review text."""

        if (
            not isinstance(rating, (int, float))
            or isinstance(rating, bool)
            or not 1 <= rating <= 5
        ):
            return False, "Rating must be between 1 and 5."

        if not isinstance(text, str):
            return False, "Review must be text."

        text = text.strip()

        if not text:
            return False, "Review cannot be empty."

        with open(self.prohibited_file, "r", encoding="utf-8") as f:
            bad_words = [
                word.strip().lower()
                for word in f
                if word.strip()
            ]

        words = text.split()
        bad_count = 0
        cleaned_words = []

        for word in words:
            stripped = word.strip(".,!?").lower()

            if stripped in bad_words:
                bad_count += 1
                cleaned_words.append("*" * len(word))
            else:
                cleaned_words.append(word)

        if bad_count > 3:
            return False, (
                "Review blocked: exceeds maximum "
                "of 3 prohibited words."
            )

        processed_text = " ".join(cleaned_words)

        return True, processed_text

    def submit_review(self, user_id, book_id, rating, text):
        """Submit one review per customer per book."""

        valid, result = self._validate_review(rating, text)

        if not valid:
            return False, result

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

        # Prevent duplicate reviews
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

        return True, "Review approved and published."

    def edit_review(self, user_id, book_id, rating, text):
        """Edit an existing review without creating another record."""

        valid, result = self._validate_review(rating, text)

        if not valid:
            return False, result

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

        existing["rating"] = rating
        existing["text"] = result
        existing["timestamp"] = datetime.now().isoformat()

        existing["verifiedPurchase"] = (
            self._has_verified_purchase(user_id, book_id)
        )

        self._write_json(self.reviews_file, reviews)

        self._recalculate_book_rating(book_id, reviews)

        return True, "Your review has been updated."

    def get_book_reviews(self, book_id):
        """Return reviews for a book with current purchase verification."""

        reviews = self._read_json(self.reviews_file)

        book_reviews = [
            review for review in reviews
            if str(review["bookID"]) == str(book_id)
        ]

        # Refresh verification status using completed order history
        changed = False

        for review in book_reviews:
            verified = self._has_verified_purchase(
                review["userID"],
                book_id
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
        user = self.get_user(user_id)

        if user is None:
            return []

        orders = self.get_all_orders()

        purchase_history = user.get("purchaseHistory", [])

        # Use the customer's saved order references
        if purchase_history:
            return [
                order for order in orders
                if order["orderID"] in purchase_history
            ]

        # Backward compatibility for older order records
        return [
            order for order in orders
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

        # Preserve existing insufficient-balance fine rule
        balance = money(user.get("balance", 0))

        fine = (
            Decimal("1.00")
            if subtotal > balance
            else Decimal("0.00")
        )

        # Calculate final amount
        total = money(
            subtotal - discount + tax + fine
        )

        new_balance = money(balance - total)

        # Update customer spending
        previous_spending = money(user.get("totalSpent", 0))
        new_spending = money(previous_spending + subtotal)

        user["balance"] = float(new_balance)
        user["totalSpent"] = float(new_spending)

        # Preserve purchase history
        user.setdefault("purchaseHistory", [])

        # Promote regular customers after spending over $200
        promoted = False

        if (
            user.get("role") == "RC"
            and new_spending > VIP_SPENDING_THRESHOLD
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