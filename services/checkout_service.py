import streamlit as st


def process_checkout(db):
    user = st.session_state.user

    if not user.is_logged_in:
        return False, "Please log in before purchasing.", None

    if user.user_rank not in ("RC", "VP"):
        return False, "Only RC and VP customers can purchase.", None

    if not user.user_id:
        return False, "No customer account selected.", None

    cart = st.session_state.cart

    success, message, order = db.checkout(
        user_id=user.user_id,
        cart=cart
    )

    if success:
        st.session_state.cart.clear()

    return success, message, order
