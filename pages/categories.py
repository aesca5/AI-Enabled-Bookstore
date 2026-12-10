import streamlit as st

from services.app_data import get_db, get_books
from components.nav import init_page_state, render_header
from components.cart_components import sidebar_cart
from components.chat_components import render_chat_panel

st.set_page_config(
    page_title="Categories | Libjaras Bookstore",
    page_icon="🗂️",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def open_catalog(genre="All"):
    """Jump to the catalog with only the chosen genre applied."""
    st.session_state.active_query = ""
    st.session_state.visual_results = None
    st.session_state.catalog_genre = genre
    st.session_state.catalog_author = "All"
    st.session_state.catalog_price = "All"
    st.session_state.catalog_year = "All"
    st.session_state.catalog_sort = "Popularity"
    st.switch_page("pages/catalog.py")


db = get_db()
BOOKS = get_books()

init_page_state(db)
sidebar_cart(BOOKS)
render_header(db, "categories")

st.header("🗂️ Browse by Category")

by_genre = {}
for book in BOOKS:
    if book.genre:
        by_genre.setdefault(book.genre, []).append(book)

if not by_genre:
    st.info("No categories are available yet.")
else:
    if st.button(f"View all {len(BOOKS)} books →"):
        open_catalog()

    for row_start in range(0, len(by_genre), 3):
        row = sorted(by_genre.items())[row_start:row_start + 3]

        for column, (genre, books) in zip(st.columns(3), row):
            with column, st.container(border=True):
                st.subheader(genre)
                st.caption(f"{len(books)} book(s)")

                # Cover strip: the three best-rated books in this genre.
                top = sorted(books, key=lambda b: (-b.star_rating, -b.review_count))[:3]
                for cover_col, book in zip(st.columns(3), top):
                    if book.cover_image:
                        cover_col.image(book.cover_image, width="stretch")

                st.caption(" · ".join(b.title for b in top))

                if st.button(f"Browse {genre}", key=f"category-{genre}", width="stretch"):
                    open_catalog(genre)

render_chat_panel(BOOKS)