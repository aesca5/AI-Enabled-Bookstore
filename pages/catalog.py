import streamlit as st

from services.app_data import get_db, get_books
from components.nav import init_page_state, render_header
from components.book_components import render_book_grid
from components.cart_components import sidebar_cart
from components.chat_components import render_chat_panel

st.set_page_config(
    page_title="Catalog | Libjaras Bookstore",
    page_icon="📖",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PRICE_RANGES = {
    "All": lambda p: True,
    "Under $10": lambda p: p < 10,
    "$10–$15": lambda p: 10 <= p <= 15,
    "Over $15": lambda p: p > 15,
}

YEAR_RANGES = {
    "All": lambda y: True,
    "Before 1900": lambda y: y and y < 1900,
    "1900–1999": lambda y: y and 1900 <= y < 2000,
    "2000 and later": lambda y: y and y >= 2000,
}

# None = keep the order returned by search (keyword relevance).
SORT_KEYS = {
    "Relevance": None,
    "Popularity": lambda b: -int(b.get("review_count", 0)),
    "Rating": lambda b: (-float(b.get("rating", 0)), -int(b.get("review_count", 0))),
    "Price: Low to High": lambda b: float(b.get("price", 0)),
    "Price: High to Low": lambda b: -float(b.get("price", 0)),
}


def reset_all():
    st.session_state.active_query = ""
    st.session_state.visual_results = None
    st.session_state.catalog_genre = "All"
    st.session_state.catalog_author = "All"
    st.session_state.catalog_price = "All"
    st.session_state.catalog_year = "All"
    st.session_state.catalog_sort = "Popularity"


def ensure_valid(key, options):
    """Guard against a stored selection that is no longer one of the options."""
    if st.session_state.get(key) not in options:
        st.session_state[key] = options[0]


db = get_db()
BOOKS = get_books()

init_page_state(db)
sidebar_cart(BOOKS)
render_header(db, "catalog")
render_chat_panel(BOOKS)

st.header("📖 Catalog")

query = st.session_state.active_query
if query:
    st.caption(f"Showing results for **{query}**")

genre_options = ["All"] + sorted({b.genre for b in BOOKS if b.genre})
author_options = ["All"] + sorted({b.author for b in BOOKS if b.author})
price_options = list(PRICE_RANGES)
sort_options = [s for s in SORT_KEYS if query or s != "Relevance"]

ensure_valid("catalog_genre", genre_options)
ensure_valid("catalog_author", author_options)
ensure_valid("catalog_price", price_options)
ensure_valid("catalog_year", list(YEAR_RANGES))
ensure_valid("catalog_sort", sort_options)

filters = st.columns([2, 2, 2, 2, 2, 1], vertical_alignment="bottom")
genre = filters[0].selectbox("Genre", genre_options, key="catalog_genre")
author = filters[1].selectbox("Author", author_options, key="catalog_author")
price_range = filters[2].selectbox("Price Range", price_options, key="catalog_price")
year_range = filters[3].selectbox("Published", list(YEAR_RANGES), key="catalog_year")
sort_by = filters[4].selectbox("Sort", sort_options, key="catalog_sort")
filters[5].button("Reset", on_click=reset_all, width="stretch", help="Clear the search and all filters")

records = db.search_books(
    keyword=query,
    genre="" if genre == "All" else genre,
    author="" if author == "All" else author,
)

in_range = PRICE_RANGES[price_range]
in_years = YEAR_RANGES[year_range]
records = [r for r in records if in_range(float(r.get("price", 0))) and in_years(r.get("year"))]

if SORT_KEYS[sort_by]:
    records.sort(key=SORT_KEYS[sort_by])

lookup = {b.book_id: b for b in BOOKS}
display_books = [lookup[int(r["bookID"])] for r in records if int(r["bookID"]) in lookup]

if not display_books:
    st.warning("No books match your search. Try changing your search terms or filters.")
else:
    st.caption(f"{len(display_books)} book(s) found")
    render_book_grid(display_books, "catalog")
