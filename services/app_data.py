import os
import sys
import streamlit as st

from models import Book

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(BASE_DIR, "data")
COVERS_DIR = os.path.join(DATA_DIR, "covers")
SRC_DIR = os.path.join(BASE_DIR, "src")

if SRC_DIR not in sys.path:
    sys.path.insert(0, SRC_DIR)

from storage_manager import StorageManager


@st.cache_resource
def get_db():
    return StorageManager(DATA_DIR)


def load_books():
    db = get_db()
    records = db.get_all_books()

    books = []

    for record in records:

        cover_filename = record.get("cover", "")
        # in case of external covers(?)
        if cover_filename.startswith(("http://", "https://")):
            cover_path = cover_filename

        elif cover_filename:
            cover_path = os.path.join(
                COVERS_DIR,
                cover_filename
            )

            if not os.path.isfile(cover_path):
                cover_path = ""

        else:
            cover_path = ""

        book = Book(
            book_id=int(record["bookID"]),
            title=record["title"],
            author=record["author"],
            publisher=record.get("publisher", ""),
            genre=record.get("genre", ""),
            price=float(record.get("price", 0)),
            star_rating=float(record.get("rating", 0)),
            cover_image=cover_path,
            availability=int(record.get("quantity", 0)),
            summary=record.get("summary", ""),
            review_count=int(record.get("review_count", 0)),
            popularity=int(record.get("popularity", 0)),
            year=record.get("year")
        )

        books.append(book)

    return books


def get_books():
    return load_books()


def get_book(book_id: int):

    return next(
        (book for book in get_books() if book.book_id == book_id),
        None
    )
