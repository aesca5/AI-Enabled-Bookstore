
import streamlit as st

from services.app_data import get_db
from services.auth_service import (
    initialize_auth_state,
    revalidate_session,
    take_auth_notice,
)

st.set_page_config(
    page_title="Order Confirmation | Libjaras",
    page_icon="🎉",
    layout="wide"
)

initialize_auth_state(st.session_state)

db = get_db()
revalidate_session(db, st.session_state)

if notice := take_auth_notice(st.session_state):
    st.warning(notice)

st.title("🎉 Order Confirmation")

# Retrieve completed order from session state
order = st.session_state.get("completed_order")

if not order:
    st.info("No recent order was found.")

    if st.button("Return to Bookstore", type="primary"):
        st.switch_page("app.py")

    st.stop()

st.success("Your order was placed successfully!")

st.subheader("Thank you for shopping with Libjaras!")

st.write(f"**Order ID:** {order['orderID']}")
st.write(f"**Order Date:** {order['timestamp']}")
st.write(f"**Order Status:** {order['status']}")

st.divider()

# Display purchased books
st.subheader("Items Purchased")

for item in order["items"]:

    quantity = item["quantity"]
    unit_price = item["unitPrice"]
    item_total = unit_price * quantity

    col1, col2 = st.columns([4, 1])

    col1.write(f"📖 **{item['title']}**")
    col1.caption(f"${unit_price:.2f} each")

    col2.write(f"x {quantity}")
    col2.write(f"${item_total:.2f}")

st.divider()

# Display financial summary
st.subheader("Payment Summary")

st.write(f"Subtotal: ${order['subtotal']:.2f}")

if order.get("discount", 0) > 0:
    st.write(
        f"VIP Discount (10%): "
        f"-${order['discount']:.2f}"
    )

st.write(f"Tax (8.75%): ${order.get('tax', 0):.2f}")

st.write(f"Fine: ${order['fine']:.2f}")

st.divider()

st.metric(
    "Total Charged",
    f"${order['total']:.2f}"
)

# Retrieve updated account information
user = st.session_state.user

if user.user_id:
    account = db.get_user(user.user_id)

    if account:
        st.metric(
            "Remaining Balance",
            f"${account.get('balance', 0):.2f}"
        )

        if account.get("role") == "VP" and user.user_rank != "VP":
            st.balloons()
            st.success(
                "Congratulations! You are now a VIP customer!"
            )
            user.user_rank = "VP"

        if account.get("suspended", False):
            st.warning(
                "Your account has been suspended. "
                "Please contact the manager."
            )

            user.is_logged_in = False
            user.user_id = None
            user.user_rank = "VS"

st.divider()

# Navigation
col1, col2 = st.columns(2)

with col1:
    if st.button(
        "📚 Continue Shopping",
        use_container_width=True,
        type="primary"
    ):
        st.session_state.pop("completed_order", None)
        st.switch_page("app.py")

with col2:
    if st.button(
        "📦 View My Orders",
        use_container_width=True
    ):
        st.session_state.pop("completed_order", None)
        st.switch_page("pages/my-orders.py")
