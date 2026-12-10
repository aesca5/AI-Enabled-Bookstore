"""Manager page: books, customers, order lists, finances, prohibited words, suspended accounts."""
import streamlit as st

from components.manager_components import book_manager, customer_manager
from components.nav import init_page_state, render_header
from services.app_data import get_db

st.set_page_config(page_title="Manage Store | Libjaras", page_icon="📊", layout="wide")

db = get_db()
init_page_state(db)
render_header(db, "reports")

st.title("📊 Manage Store")

if st.session_state.user.user_rank != "MR":
    st.error("You do not have permission to access this page.")
    st.stop()

if message := st.session_state.pop("reports_flash", None):
    st.success(message)


def done(message):
    st.session_state["reports_flash"] = message
    st.rerun()


books_tab, customers_tab, orders_tab, finance_tab, words_tab, accounts_tab = st.tabs(
    ["Books", "Customers", "Order Lists", "Finances", "Prohibited Words", "Suspended Accounts"]
)
actor_id = st.session_state.user.user_id

with books_tab:
    book_manager(db, actor_id, done)

with customers_tab:
    customer_manager(db, actor_id, done)

with orders_tab:
    st.caption(
        f"Books with more than {db.MIN_RATINGS_FOR_ORDER} ratings: "
        "average above 4 goes to the order list, below 2 to the no-order list."
    )
    to_order, no_order = db.get_order_lists()
    for column, title, books in zip(st.columns(2), ("✅ To order", "⛔ Do not order"), (to_order, no_order)):
        column.subheader(title)
        if not books:
            column.info("No books qualify yet.")
        for b in books:
            column.write(f"**{b['title']}** · ⭐ {b['rating']}/5 ({b['review_count']} ratings) · {b['quantity']} in stock")

with finance_tab:
    f = db.get_finance_summary()
    top = st.columns(3)
    top[0].metric("Orders", f["orders"])
    top[1].metric("Books sold", f["books_sold"])
    top[2].metric("Total charged", f"${f['charged']:.2f}")
    bottom = st.columns(4)
    bottom[0].metric("Sales before discounts", f"${f['sales']:.2f}")
    bottom[1].metric("VIP discounts", f"${f['discounts']:.2f}")
    bottom[2].metric("Tax collected", f"${f['tax']:.2f}")
    bottom[3].metric("Fines", f"${f['fines']:.2f}")

with words_tab:
    with st.form("prohibited-words"):
        text = st.text_area("One word or phrase per line", "\n".join(db.get_prohibited_words()), height=300)
        if st.form_submit_button("Save list", type="primary"):
            done(f"Saved {len(db.set_prohibited_words(text.splitlines()))} prohibited words.")

with accounts_tab:
    suspended = [u for u in db.get_all_users() if u.get("suspended")]
    if not suspended:
        st.info("No accounts are suspended.")
    for u in suspended:
        with st.form(f"reopen-{u['userID']}"):
            st.write(f"**{u['name']}** ({u['userID']}) · balance ${u['balance']:.2f} · {u.get('warnings', 0)} warnings")
            deposit = st.number_input("Deposit ($)", min_value=0.0, step=5.0)
            if st.form_submit_button("Deposit and reopen"):
                ok, message = db.reopen_account(u["userID"], deposit)
                if ok:
                    done(message)
                st.error(message)
