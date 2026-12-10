import streamlit as st

from services.app_data import get_books, get_db
from services.auth_service import (
    initialize_auth_state,
    revalidate_session,
    take_auth_notice,
)
from components.cart_components import shopping_cart_panel

st.set_page_config(
    page_title="Shopping Cart | Libjaras",
    page_icon="🛒",
    layout="wide"
)

initialize_auth_state(st.session_state)

books = get_books()
db = get_db()
revalidate_session(db, st.session_state)

if notice := take_auth_notice(st.session_state):
    st.warning(notice)

shopping_cart_panel(books, db)
