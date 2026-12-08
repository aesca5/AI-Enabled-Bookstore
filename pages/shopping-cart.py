import streamlit as st

from services.app_data import get_books
from components.cart_components import shopping_cart_panel
st.session_state.setdefault("cart", {})

st.set_page_config(
    page_title="Shopping Cart | Libjaras",
    page_icon="🛒",
    layout="wide"
)

books = get_books()

shopping_cart_panel(books)
