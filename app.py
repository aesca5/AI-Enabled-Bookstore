import streamlit as st

from models import ChatMessage, UserSession
from services.app_data import get_db, get_books, get_book
from services.auth_service import initialize_auth_state, revalidate_session
from components.auth_components import render_auth_controls
from components.book_components import book_card
from components.cart_components import sidebar_cart
from components.chat_components import render_chat_panel
from components.nav import manager_link

st.set_page_config(page_title="Libjaras Bookstore", page_icon="📚", layout="wide", initial_sidebar_state="collapsed")

db = get_db()
BOOKS = get_books()

def init_state():
    st.session_state.setdefault("user", UserSession())
    st.session_state.setdefault("cart", {})
    st.session_state.setdefault("chat_open", False)
    st.session_state.setdefault("messages", [ChatMessage(1, "ai", "Hello! How can I help you find a book today?")])
    st.session_state.setdefault("active_query", "")
    st.session_state.setdefault("visual_results", None)
    st.session_state.setdefault("selected_book_id", None)
    st.session_state.setdefault("current_page", "catalog")


init_state()
initialize_auth_state(st.session_state)
revalidate_session(db, st.session_state)

sidebar_cart(BOOKS)

def update_search():
    query = st.session_state.search_input.strip()

    st.session_state.active_query = query

    if query:
        st.session_state.user.search_history.append(query)
        if st.session_state.user.user_id:
            db.record_search(st.session_state.user.user_id, query)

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
nav[0].page_link("app.py", label="Home", icon="🏠", width="stretch")
nav[1].page_link("pages/catalog.py", label="Catalog", icon="📖", width="stretch")
nav[2].page_link("pages/categories.py", label="Categories", icon="🗂️", width="stretch")
nav[3].page_link("pages/my-orders.py", label="My Orders", icon="📦", width="stretch")
if nav[4].button("AI Chat Assistant", use_container_width=True):
    st.session_state.chat_open = True

render_auth_controls(db, nav[5])
manager_link()
render_chat_panel(BOOKS)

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
        st.session_state.visual_results = None
        st.error(str(error))
else:
    st.session_state.visual_results = None

#AI recommendation
if not st.session_state.active_query and st.session_state.visual_results is None:
    user = st.session_state.user
    personal = user.user_rank in ("RC", "VP")
    st.header("AI Recommended for You" if personal else "Most Popular Books")
    picks = db.get_recommendations(user.user_id)
    if not picks:
        st.info("No books are in stock right now.")
    for column, (record, reason) in zip(st.columns(3), picks):
        with column:
            st.caption(f"✨ {reason}")
            book_card(get_book(int(record["bookID"])), "recommended")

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
    "Popularity": lambda b: -int(b.get("review_count", 0)),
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

