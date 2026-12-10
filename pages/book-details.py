import streamlit as st

from services.app_data import get_db, get_book
from components.nav import init_page_state, render_header
from components.review_components import (
    render_rating_summary,
    render_review_form,
    render_review_list,
)

st.set_page_config(
    page_title="Book Details | Libjaras",
    page_icon="📖",
    layout="wide"
)

db = get_db()
init_page_state(db)
render_header(db, "details")
user = st.session_state.user

# Retrieve selected book
book_id = st.session_state.get("selected_book_id")

if book_id is None:
    st.warning("No book has been selected.")
    if st.button("Return to Bookstore"):
        st.switch_page("app.py")
    st.stop()

book = get_book(book_id)

if book is None:
    st.error("Book not found.")
    st.stop()

# Count one view per visit, not one per rerun
if st.session_state.get("last_viewed_book") != (user.user_id, book_id):
    st.session_state["last_viewed_book"] = (user.user_id, book_id)
    if user.user_rank != "MR":
        db.record_view(book_id, user.user_id)

# Book information
st.title(f"📖 {book.title}")

left, right = st.columns([1, 2])

with left:
    if book.cover_image:
        st.image(book.cover_image, use_container_width=True)
    else:
        st.info("Book cover unavailable")

with right:
    st.subheader(book.title)
    st.write(f"**Author:** {book.author}")
    st.write(f"**Publisher:** {book.publisher}")
    st.write(f"**Genre:** {book.genre}")
    if book.year:
        st.write(f"**Published:** {book.year if book.year > 0 else f'{-book.year} BC'}")
    st.write(f"**Price:** ${book.price:.2f}")
    st.write(f"**Available copies:** {book.availability}")

    st.write(
        f"⭐ {book.star_rating:.1f}/5 "
        f"({book.review_count} reviews)"
    )

    if st.button("🛒 Add to Cart"):
        from services.cart_service import add_to_cart

        success, message = add_to_cart(book)

        if success:
            st.success(message)
        else:
            st.warning(message)

# Description
st.divider()
st.subheader("Book Description")
st.write(book.summary)

# Reviews
st.divider()
st.header("Customer Reviews")

reviews = db.get_book_reviews(book.book_id)

render_rating_summary(book, reviews)
render_review_list(db, book, reviews, user.user_id)

# Review submission and editing
st.divider()
render_review_form(db, book, user)

# Close page
st.divider()

if st.button("← Return to Bookstore", type="primary"):
    st.session_state.selected_book_id = None
    st.switch_page("app.py")