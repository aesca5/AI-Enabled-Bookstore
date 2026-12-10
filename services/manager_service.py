"""Catalog and customer changes (UC-011, UC-014). Every call checks that the actor is a manager."""
import io
import os
from datetime import date

from PIL import Image, UnidentifiedImageError

DENIED = "Only managers can do this."
REQUIRED = ("title", "author", "genre", "publisher", "summary")


def is_manager(db, actor_id):
    actor = db.get_user(actor_id) if actor_id else None
    return bool(actor and actor.get("role") == "MR" and not actor.get("suspended"))


def save_book(db, actor_id, fields, book_id=None, cover=None):
    """Add a book, or update `book_id`. `cover` is image bytes. Returns (ok, message)."""
    if not is_manager(db, actor_id):
        return False, DENIED

    record = {f: " ".join(str(fields.get(f) or "").split()) for f in REQUIRED}
    missing = [f for f in REQUIRED if not record[f]]
    if missing:
        return False, f"Please fill in: {', '.join(missing)}."
    try:
        record["price"] = round(float(fields["price"]), 2)
        record["quantity"] = int(fields["quantity"])
        record["year"] = int(fields["year"]) if fields.get("year") not in (None, "") else None
    except (KeyError, TypeError, ValueError):
        return False, "Price, stock and year must be numbers."
    if not 0 < record["price"] < 10000:
        return False, "Price must be more than $0 and less than $10,000."
    if record["quantity"] < 0:
        return False, "Stock cannot be negative."
    if record["year"] is not None and record["year"] > date.today().year:
        return False, "The publication year cannot be in the future."

    books = db.get_all_books()
    same = next((
        b for b in books if str(b["bookID"]) != str(book_id)
        and (b["title"].lower(), b["author"].lower()) == (record["title"].lower(), record["author"].lower())
    ), None)
    if same:
        return False, f"{same['title']} by {same['author']} is already in the catalog."

    if book_id is None:
        book = {"bookID": db.next_book_id(), "rating": 0.0, "review_count": 0, "cover": ""}
        books.append(book)
    else:
        book = next((b for b in books if str(b["bookID"]) == str(book_id)), None)
        if book is None:
            return False, "Book not found."

    if cover:
        try:
            with Image.open(io.BytesIO(cover)) as image:
                image = image.convert("RGB")
        except (UnidentifiedImageError, OSError):
            return False, "The cover could not be read. Please upload a PNG or JPG picture."
        image.thumbnail((600, 900))
        os.makedirs(db.covers_dir, exist_ok=True)
        record["cover"] = f"B{int(book['bookID']):03d}.jpg"
        image.save(os.path.join(db.covers_dir, record["cover"]), "JPEG", quality=85)

    book.update(record)
    db._write_json(db.books_file, books)
    return True, f"{record['title']} was {'added' if book_id is None else 'updated'}."


def remove_book(db, actor_id, book_id):
    if not is_manager(db, actor_id):
        return False, DENIED
    books = db.get_all_books()
    book = next((b for b in books if str(b["bookID"]) == str(book_id)), None)
    if book is None:
        return False, "Book not found."
    books.remove(book)
    db._write_json(db.books_file, books)
    return True, f"{book['title']} was removed."


def update_customer(db, actor_id, user_id, balance, role, suspended):
    if not is_manager(db, actor_id):
        return False, DENIED
    user = db.get_user(user_id)
    if user is None or user["role"] not in ("RC", "VP"):
        return False, "Customer account not found."
    if role not in ("RC", "VP"):
        return False, "Customers are either registered or VIP."
    if balance < 0:
        return False, "The balance cannot be negative."
    if user.get("suspended") and not suspended:
        if balance == 0:
            return False, "Deposit money before reopening this account."
        user["warnings"] = 0
    if user["role"] == "VP" and role == "RC":
        user["vipBaseline"] = {"orders": len(db.get_user_orders(user_id)), "spent": user.get("totalSpent", 0)}
    user.update(balance=round(balance, 2), role=role, suspended=bool(suspended))
    db.upsert_user(user)
    return True, f"{user['name']}'s account was updated."
