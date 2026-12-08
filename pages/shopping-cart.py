import streamlit as st

from models import UserSession
from services.app_data import get_books, get_db
from components.cart_components import shopping_cart_panel

st.set_page_config(
    page_title="Shopping Cart | Libjaras",
    page_icon="🛒",
    layout="wide"
)

# Initialize session state if the page is opened directly
st.session_state.setdefault("cart", {})
st.session_state.setdefault("user", UserSession())

books = get_books()
db = get_db()

shopping_cart_panel(books, db)
