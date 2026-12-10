"""Review section for the book details page (UC-006)."""

from datetime import datetime
from uuid import uuid4

import streamlit as st

REVIEWS_PER_PAGE = 5

# label -> (sort key, reverse)
SORT_OPTIONS = {
    "Newest": (lambda r: r.get("timestamp", ""), True),
    "Oldest": (lambda r: r.get("timestamp", ""), False),
    "Highest rating": (lambda r: (r["rating"], r.get("timestamp", "")), True),
    "Lowest rating": (lambda r: (r["rating"], r.get("timestamp", "")), False),
}


def _format_date(timestamp):
    try:
        return datetime.fromisoformat(timestamp).strftime("%b %d, %Y")
    except (TypeError, ValueError):
        return str(timestamp)


def _stars(rating):
    filled = max(0, min(5, int(round(rating))))
    return "★" * filled + "☆" * (5 - filled)


def flash(level, message):
    """Queue a message to show after the next rerun ('success', 'error', ...)."""
    st.session_state["review_flash"] = (level, message)


def _show_flash():
    item = st.session_state.pop("review_flash", None)
    if item:
        level, message = item
        getattr(st, level)(message)


def render_rating_summary(book, reviews):
    """Average rating plus a 5-to-1 star breakdown."""
    if not reviews:
        return

    counts = {star: 0 for star in range(5, 0, -1)}
    for review in reviews:
        counts[max(1, min(5, int(round(review["rating"]))))] += 1

    total = len(reviews)
    left, right = st.columns([1, 2])

    with left:
        st.metric("Average rating", f"{book.star_rating:.1f} / 5")
        st.caption(f"{total} review(s)")
        st.caption("Reviews from verified buyers count double in the average.")

    with right:
        for star, count in counts.items():
            label, bar, number = st.columns([1, 6, 1])
            label.write(f"{star} ★")
            bar.progress(count / total)
            number.write(str(count))


def render_review_list(db, book, reviews, current_user_id=None):
    """Sortable, filterable, paginated list of reviews."""
    if not reviews:
        st.info("This book has no reviews yet.")
        return

    names = {str(u["userID"]): u.get("name") for u in db.get_all_users()}

    sort_col, filter_col = st.columns(2, vertical_alignment="bottom")
    sort_by = sort_col.selectbox(
        "Sort reviews", list(SORT_OPTIONS), key=f"review-sort-{book.book_id}"
    )
    verified_only = filter_col.checkbox(
        "Verified purchases only", key=f"review-verified-{book.book_id}"
    )

    shown = [r for r in reviews if r.get("verifiedPurchase")] if verified_only else list(reviews)
    key, reverse = SORT_OPTIONS[sort_by]
    shown.sort(key=key, reverse=reverse)

    if not shown:
        st.info("No verified-purchase reviews yet.")
        return

    visible_key = f"review-visible-{book.book_id}"
    visible = st.session_state.get(visible_key, REVIEWS_PER_PAGE)

    for review in shown[:visible]:
        with st.container(border=True):
            body, badge = st.columns([3, 1])

            with body:
                name = names.get(str(review["userID"])) or (
                    "Visitor" if str(review["userID"]).startswith("VS-") else "Customer"
                )
                if current_user_id and str(review["userID"]) == str(current_user_id):
                    name += " (you)"

                st.write(f"**{name}** · {_stars(review['rating'])} {review['rating']}/5")
                st.write(review["text"])
                st.caption(f"Posted {_format_date(review.get('timestamp'))}")

            with badge:
                if review.get("verifiedPurchase", False):
                    st.success("✓ Verified Purchase")
                else:
                    st.caption("Customer Review")

    if len(shown) > visible:
        remaining = len(shown) - visible
        if st.button(f"Show more reviews ({remaining} more)", key=f"review-more-{book.book_id}"):
            st.session_state[visible_key] = visible + REVIEWS_PER_PAGE
            st.rerun()


def render_review_form(db, book, user):
    """Write / edit form with the UC-006 and UC-013 messages."""
    st.header("Write a Review")
    _show_flash()

    # Anyone may review; visitors get an ID that lasts for their session.
    is_customer = user.user_rank in ("RC", "VP")
    reviewer_id = user.user_id or st.session_state.setdefault(
        "visitor_id", f"VS-{uuid4().hex[:8]}"
    )
    if not user.user_id:
        st.caption("You are reviewing as a visitor.")

    existing_review = db.get_user_book_review(reviewer_id, book.book_id)
    verified = db.has_verified_purchase(reviewer_id, book.book_id)

    # UC-006 alternative flow: reviewer has not bought the book.
    if not verified:
        st.info(
            "You haven't purchased this book. You can still review it, but "
            "reviews from verified buyers carry more weight in the book's rating."
        )

    warnings = int((db.get_user(reviewer_id) or {}).get("warnings", 0))
    limit = db.MAX_WARNINGS + 1
    consequence = (
        "your VIP status will be removed"
        if user.user_rank == "VP"
        else "your account will be suspended"
    )

    if warnings:
        st.warning(
            f"Your account has {warnings} of {limit} warnings. "
            f"At {limit}, {consequence}."
        )

    st.caption(
        f"Prohibited words are replaced with asterisks. A review with more "
        f"than {db.MAX_PROHIBITED_WORDS} prohibited words is blocked"
        + (" and gives your account a warning." if is_customer else ".")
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

    with st.form(key=f"review-form-{book.book_id}"):
        rating = st.slider("Your rating", min_value=1, max_value=5, value=default_rating, step=1)
        review_text = st.text_area(
            "Your review",
            value=default_text,
            placeholder="Share your thoughts about this book...",
        )

        submitted = st.form_submit_button(button_label, width="stretch")

        if submitted:
            save = db.edit_review if existing_review else db.submit_review
            success, message = save(
                user_id=reviewer_id,
                book_id=book.book_id,
                rating=rating,
                text=review_text,
            )

            # Show the outcome after the rerun; a penalty may have changed
            # this account's role or suspended it, and the rerun picks that up.
            flash("success" if success else "error", message)
            st.rerun()