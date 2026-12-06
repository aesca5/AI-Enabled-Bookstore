import os
import sys
import streamlit as st

from models import Book, ChatMessage, UserSession

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
COVERS_DIR = os.path.join(DATA_DIR, "covers")

sys.path.insert(0, os.path.join(BASE_DIR, "src"))

from storage_manager import StorageManager

st.set_page_config(page_title="Libjaras Bookstore", page_icon="📚", layout="wide")

db = StorageManager(DATA_DIR)

print(type(db))
print(hasattr(db, "get_book_reviews"))

def load_books():
    records = db.get_all_books()

    books = []

    for record in records:

        cover_filename = record.get("cover", "")
        # in case of external covers(?)
        if cover_filename.startswith(("http://", "https://")):
            cover_path = cover_filename

        elif cover_filename:
            cover_path = os.path.join(COVERS_DIR, cover_filename)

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
            popularity=int(record.get("popularity", 0))
        )

        books.append(book)

    return books

BOOKS = load_books()

def get_book(book_id: int):
    return next(
        (book for book in BOOKS if book.book_id == book_id),
        None
    )

def init_state():
    st.session_state.setdefault("user", UserSession())
    st.session_state.setdefault("cart", [])
    st.session_state.setdefault("chat_open", False)
    st.session_state.setdefault("messages", [ChatMessage(1, "ai", "Hello Jamis! How can I assist you with your book search today?")])
    st.session_state.setdefault("active_query", "")
    st.session_state.setdefault("visual_results", None)
    st.session_state.setdefault("selected_book_id", None)

def add_to_cart(book: Book):
    st.session_state.cart.append(book.book_id)
    st.toast(f"Added {book.title} to cart")


def book_card(book: Book, prefix: str, details: bool = False):
    st.image(book.cover_image, use_container_width=True)
    st.subheader(book.title)
    st.caption(book.author)
    st.write(f"⭐ {book.star_rating}/5 · **${book.price:.2f}**")
    if details:
        if st.button(
            "View Details & Reviews",
            key=f"details-{prefix}-{book.book_id}",
            use_container_width=True
        ):
            st.session_state.selected_book_id = book.book_id
            st.rerun()
    else:
        left, right = st.columns(2)
        if left.button("Buy Now", key=f"buy-{prefix}-{book.book_id}", use_container_width=True):
            add_to_cart(book)
            st.success("Ready for checkout")
        if right.button("Add to Cart", key=f"cart-{prefix}-{book.book_id}", use_container_width=True):
            add_to_cart(book)


def book_details_panel(book):

    st.divider()

    st.header(f"📖 {book.title}")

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

        st.write("### Description")
        st.write(book.summary)

        if st.button("Add to Cart", key=f"details-cart-{book.book_id}"):
            add_to_cart(book)

    st.divider()

    st.subheader("Customer Reviews")

    reviews = db.get_book_reviews(book.book_id)

    if not reviews:
        st.info("This book has no reviews yet.")
    else:
        for review in reversed(reviews):

            with st.container(border=True):
                st.write(
                    f"⭐ {review['rating']}/5"
                )

                st.write(review["text"])

                st.caption(
                    f"Posted: {review['timestamp']}"
                )

    st.divider()

    st.subheader("Write a Review")

    if not st.session_state.user.is_logged_in:
        st.info("Please log in to submit a review.")

    else:
        with st.form(f"review-form-{book.book_id}"):

            rating = st.slider(
                "Your rating",
                min_value=1,
                max_value=5,
                value=5,
                step=1
            )

            review_text = st.text_area(
                "Your review",
                placeholder="Share your thoughts about this book..."
            )

            submitted = st.form_submit_button("Submit Review")

            if submitted:

                success, message = db.submit_review(
                    user_id=st.session_state.user.user_id or "demo-user",
                    book_id=book.book_id,
                    rating=rating,
                    text=review_text
                )

                if success:
                    st.success(message)

                    st.session_state.selected_book_id = book.book_id

                    st.rerun()

                else:
                    st.error(message)

    if st.button("Close Book Details", key=f"close-details-{book.book_id}"):
        st.session_state.selected_book_id = None
        st.rerun()

def assistant_reply(prompt: str) -> ChatMessage:
    text = prompt.lower()
    if "hyperion" in text and ("description" in text or "about" in text):
        return ChatMessage(len(st.session_state.messages) + 1, "ai", BOOKS[1].summary, suggested_books=[2])
    if any(word in text for word in ("sci-fi", "science fiction", "dune", "recommend")):
        return ChatMessage(len(st.session_state.messages) + 1, "ai", "Based on your preferences, here are two top picks:", suggested_books=[1, 2])
    return ChatMessage(len(st.session_state.messages) + 1, "ai", "I can recommend books by genre, author, mood, or similarity to a title you enjoy.")


def chat_panel():
    header, close = st.columns([8, 1])
    header.header("AI Chat Assistant")
    if close.button("✕", help="Close assistant"):
        st.session_state.chat_open = False
        st.rerun()
    with st.container(height=430):
        for message in st.session_state.messages:
            with st.chat_message("assistant" if message.sender == "ai" else "user"):
                st.write(message.text)
                for book_id in message.suggested_books:
                    book = next(book for book in BOOKS if book.book_id == book_id)
                    st.markdown(f"**{book.title}** — {book.author}  \n⭐ {book.star_rating}/5 · ${book.price:.2f}")
                    a, b = st.columns(2)
                    if a.button("View Book Page", key=f"chat-view-{message.message_id}-{book_id}"):
                        st.info(book.summary)
                    if b.button("Add to Cart", key=f"chat-cart-{message.message_id}-{book_id}"):
                        add_to_cart(book)
    if prompt := st.chat_input("Type your message or prompt here..."):
        st.session_state.messages.append(ChatMessage(len(st.session_state.messages) + 1, "user", prompt))
        st.session_state.messages.append(assistant_reply(prompt))
        st.rerun()


init_state()

def update_search():
    query = st.session_state.search_input.strip()

    st.session_state.active_query = query

    if query:
        st.session_state.user.search_history.append(query)

    #clear previous visual search results
    st.session_state.visual_results = None


title, search, search_button = st.columns([4, 4, 1])

title.title("📚 Libjaras Bookstore")

search.text_input(
    "Global search",
    key="search_input",
    placeholder="Search books or authors...",
    label_visibility="collapsed",
    on_change=update_search
)

if search_button.button("Search", use_container_width=True):
    update_search()
    st.rerun()

nav = st.columns(6)
for column, label in zip(nav[:4], ["Home", "Catalog", "Categories", "My Orders"]):
    column.button(label, use_container_width=True)
if nav[4].button("AI Chat Assistant", use_container_width=True):
    st.session_state.chat_open = True
profile = nav[5].selectbox("Profile / Login", ["Guest (VS)", "Customer (RC)", "VIP (VP)", "Manager (MR)"], label_visibility="collapsed")
st.session_state.user.user_rank = profile[-3:-1]
st.session_state.user.is_logged_in = profile != "Guest (VS)"

# Visual book search
st.info("### AI-Powered Visual Search & Personalized Recommendations")

upload = st.file_uploader(
    "Upload Cover Image for Visual Search",
    type=["png", "jpg", "jpeg"],
    key="cover_upload"
)

if upload:
    try:
        matches = db.search_books(
            image=upload,
            keyword=st.session_state.active_query
        )

        st.session_state.visual_results = matches

        if matches:
            st.success(
                f"Found {len(matches)} matching book(s)."
            )
        else:
            st.warning(
                "No matching covers found. "
                "Try uploading a clearer image."
            )

    except ValueError as error:
        st.error(str(error))

#AI recommendation
if not st.session_state.active_query and st.session_state.visual_results is None:
    st.header("AI Recommended for You")
    for column, book in zip(st.columns(3), BOOKS[:3]):
        with column:
            book_card(book, "recommended", details=True)

# Catalog filters
st.header("Catalog Browse")

filters = st.columns(4)

genres = sorted({
    book.genre for book in BOOKS if book.genre
})

authors = sorted({
    book.author for book in BOOKS if book.author
})

genre = filters[0].selectbox(
    "Genre",
    ["All"] + genres
)

author = filters[1].selectbox(
    "Author",
    ["All"] + authors
)

price_range = filters[2].selectbox(
    "Price Range",
    ["All", "Under $10", "$10–$15", "Over $15"]
)

sort_by = filters[3].selectbox(
    "Sort",
    [
        "Popularity",
        "Rating",
        "Price: Low to High",
        "Price: High to Low"
    ]
)

# Execute search
if st.session_state.visual_results is not None:
    results = st.session_state.visual_results

else:
    results = db.search_books(
        keyword=st.session_state.active_query,
        genre="" if genre == "All" else genre,
        author="" if author == "All" else author
    )

# Apply price filtering
if price_range == "Under $10":
    results = [
        book for book in results
        if float(book.get("price", 0)) < 10
    ]

elif price_range == "$10–$15":
    results = [
        book for book in results
        if 10 <= float(book.get("price", 0)) <= 15
    ]

elif price_range == "Over $15":
    results = [
        book for book in results
        if float(book.get("price", 0)) > 15
    ]

# Sort results
sort_functions = {
    "Popularity": lambda b: -int(b.get("popularity", 0)),
    "Rating": lambda b: -float(b.get("rating", 0)),
    "Price: Low to High": lambda b: float(b["price"]),
    "Price: High to Low": lambda b: -float(b["price"])
}

results.sort(key=sort_functions[sort_by])

# Convert records into Book objects
book_lookup = {
    book.book_id: book for book in BOOKS
}

display_books = [
    book_lookup[record["bookID"]]
    for record in results
    if record["bookID"] in book_lookup
]

# Display results
if not display_books:
    st.warning(
        "No books match your search. "
        "Try changing your search terms or filters."
    )

else:
    st.caption(f"{len(display_books)} book(s) found")

    for start in range(0, len(display_books), 3):

        columns = st.columns(3)

        for column, book in zip(
            columns,
            display_books[start:start + 3]
        ):

            with column:
                book_card(book, "catalog")

if st.session_state.cart:
    total = sum(next(book.price for book in BOOKS if book.book_id == book_id) for book_id in st.session_state.cart)
    if st.session_state.user.user_rank == "VP":
        total *= 0.9
        st.sidebar.success("VIP discount: 10%")
    st.sidebar.metric("Cart total", f"${total:.2f}")

if st.session_state.chat_open:
    st.divider()
    chat_panel()

# Selected book details
if st.session_state.selected_book_id is not None:

    selected_book = get_book(
        st.session_state.selected_book_id
    )

    if selected_book:
        book_details_panel(selected_book)
    else:
        st.warning("Selected book could not be found.")