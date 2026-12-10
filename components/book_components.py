"""Book card and grid helpers shared by the home, catalog and category pages."""

import streamlit as st

from services.cart_service import add_to_cart as cart_add_to_cart


def add_book_to_cart(book):
    success, message = cart_add_to_cart(book)
    if success:
        st.toast(message)
        st.rerun()
    else:
        st.warning(message)


def book_card(book, prefix):
    """Render one book. `prefix` keeps widget keys unique when a book appears twice on a page."""
    if book.cover_image:
        st.image(book.cover_image, width="stretch")
    else:
        st.info("Cover unavailable")

    st.subheader(book.title)
    st.caption(book.author)

    if book.review_count:
        rating = f"⭐ {book.star_rating:.1f}/5 ({book.review_count})"
    else:
        rating = "No reviews yet"
    st.write(f"{rating} · **${book.price:.2f}**")

    left, right = st.columns(2)

    if left.button("View Details", key=f"details-{prefix}-{book.book_id}", width="stretch"):
        st.session_state.selected_book_id = book.book_id
        st.switch_page("pages/book-details.py")

    if right.button(
        "Buy Now" if book.availability > 0 else "Sold out",
        key=f"buy-{prefix}-{book.book_id}",
        width="stretch",
        disabled=book.availability <= 0,
    ):
        add_book_to_cart(book)


def render_book_grid(books, prefix, columns=3):
    for start in range(0, len(books), columns):
        for column, book in zip(st.columns(columns), books[start:start + columns]):
            with column:
                book_card(book, prefix)