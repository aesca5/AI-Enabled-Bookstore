import streamlit as st

from services.app_data import get_books, get_db
from components.nav import init_page_state, render_header
from components.cart_components import shopping_cart_panel

st.set_page_config(
    page_title="Shopping Cart | Libjaras",
    page_icon="🛒",
    layout="wide"
)

books = get_books()
db = get_db()
init_page_state(db)
render_header(db, "cart")

shopping_cart_panel(books, db)