import streamlit as st

from services.app_data import get_db
from components.nav import init_page_state, render_header

st.set_page_config(
    page_title="My Orders | Libjaras",
    page_icon="📦",
    layout="wide"
)

db = get_db()
init_page_state(db)
render_header(db, "orders")
user = st.session_state.user

st.title("📦 My Purchase History")

st.divider()

# Require customer login
if not user.is_logged_in or not user.user_id:
    st.info(
        "🔒 Please log in to your customer account "
        "to view your purchase history."
    )
    st.stop()

if user.user_rank not in ("RC", "VP"):
    st.info(
        "Purchase history is only available for "
        "Regular Customers and VIP Customers."
    )
    st.stop()

# Retrieve account information
account = db.get_user(user.user_id)

if account is None:
    st.error("Unable to find your customer account.")
    st.stop()

# Retrieve customer's orders
orders = db.get_user_orders(user.user_id)

# Account summary
col1, col2, col3 = st.columns(3)

col1.metric(
    "Account Balance",
    f"${account.get('balance', 0):.2f}"
)

col2.metric(
    "Lifetime Spending",
    f"${account.get('totalSpent', 0):.2f}"
)

col3.metric(
    "Total Orders",
    len(orders)
)

if account.get("suspended", False):
    st.warning(
        "Your account is suspended. Please contact the manager."
    )

st.divider()

# Past searches can be run again (UC-007)
searches = account.get("searchHistory", [])[-6:][::-1]
if searches:
    st.subheader("Recent Searches")
    for column, query in zip(st.columns(6), searches):
        if column.button(f"🔍 {query}", key=f"search-{query}", width="stretch"):
            st.session_state.active_query = query
            st.session_state["catalog_sort"] = "Relevance"
            st.switch_page("pages/catalog.py")

# Display purchase history
st.subheader("Your Orders")

if not orders:
    st.info(
        "You haven't made any purchases yet. "
        "Browse our catalog to find your next book!"
    )

else:
    # Newest orders first
    orders = sorted(
        orders,
        key=lambda order: order.get("timestamp", ""),
        reverse=True
    )

    for order in orders:

        order_id = order.get("orderID", "Unknown")

        with st.expander(
            f"📦 {order_id} — "
            f"${order.get('total', 0):.2f}"
        ):

            st.write(
                f"**Order ID:** {order_id}"
            )

            st.write(
                f"**Date:** {order.get('timestamp', 'Unknown')}"
            )

            st.write(
                f"**Status:** {order.get('status', 'Unknown')}"
            )

            st.divider()

            st.write("**Items Purchased**")

            for item in order.get("items", []):

                title = item.get("title", "Unknown Book")
                quantity = item.get("quantity", 0)
                price = float(item.get("unitPrice", 0))

                item_total = price * quantity

                col1, col2, col3 = st.columns([4, 1, 2])

                col1.write(f"📖 {title}")
                col2.write(f"x {quantity}")
                col3.write(f"${item_total:.2f}")

            st.divider()

            st.write(f"Subtotal: ${order.get('subtotal', 0):.2f}")

            discount = order.get("discount", 0)

            if discount > 0:
                st.write(f"VIP Discount (10%): -${discount:.2f}")

            st.write(f"Tax (8.75%): ${order.get('tax', 0):.2f}")

            st.write(f"Fine: ${order.get('fine', 0):.2f}")

            st.divider()

            st.metric(
                "Total Charged",
                f"${order.get('total', 0):.2f}"
            )