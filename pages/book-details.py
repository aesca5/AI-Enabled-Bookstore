
import streamlit as st

from services.app_data import get_db, get_book
from services.auth_service import (
    initialize_auth_state,
    revalidate_session,
    take_auth_notice,
)

st.set_page_config(
    page_title="Book Details | Libjaras",
    page_icon="📖",
    layout="wide"
)

initialize_auth_state(st.session_state)

db = get_db()
revalidate_session(db, st.session_state)
user = st.session_state.user

if notice := take_auth_notice(st.session_state):
    st.warning(notice)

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

# Navigation
if st.button("← Back to Bookstore"):
    st.switch_page("app.py")

st.divider()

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

if not reviews:
    st.info("This book has no reviews yet.")

else:
    for review in reversed(reviews):

        with st.container(border=True):

            review_col, badge_col = st.columns([3, 1])

            with review_col:
                st.write(f"⭐ {review['rating']}/5")
                st.write(review["text"])

                st.caption(
                    f"Posted: {review['timestamp']}"
                )

            with badge_col:
                if review.get("verifiedPurchase", False):
                    st.success("✓ Verified Purchase")
                else:
                    st.caption("Customer Review")

# Review submission and editing
st.divider()
st.header("Write a Review")

if not user.is_logged_in or not user.user_id:

    st.info("Please log in to submit a review.")

elif user.user_rank not in ("RC", "VP"):

    st.info("Only customer accounts can submit book reviews.")

else:

    existing_review = db.get_user_book_review(
        user.user_id,
        book.book_id
    )

    if existing_review:

        st.info(
            "You have already reviewed this book. "
            "You can edit your existing review below."
        )

        if existing_review.get("verifiedPurchase", False):
            st.success("Your purchase has been verified.")

        form_title = "Edit Your Review"
        button_label = "Update Review"

        default_rating = int(existing_review["rating"])
        default_text = existing_review["text"]

    else:

        form_title = "Write Your Review"
        button_label = "Submit Review"

        default_rating = 5
        default_text = ""

    st.subheader(form_title)

    with st.form(
        key=f"review-form-{book.book_id}"
    ):

        rating = st.slider(
            "Your rating",
            min_value=1,
            max_value=5,
            value=default_rating,
            step=1
        )

        review_text = st.text_area(
            "Your review",
            value=default_text,
            placeholder="Share your thoughts about this book..."
        )

        submitted = st.form_submit_button(
            button_label,
            use_container_width=True
        )

        if submitted:

            if existing_review:

                success, message = db.edit_review(
                    user_id=user.user_id,
                    book_id=book.book_id,
                    rating=rating,
                    text=review_text
                )

            else:

                success, message = db.submit_review(
                    user_id=user.user_id,
                    book_id=book.book_id,
                    rating=rating,
                    text=review_text
                )

            if success:
                st.success(message)
                st.rerun()

            else:
                st.error(message)

# Close page
st.divider()

if st.button("← Return to Bookstore", type="primary"):
    st.session_state.selected_book_id = None
    st.switch_page("app.py")
