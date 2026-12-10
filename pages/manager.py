import streamlit as st

from models import UserSession
from services.app_data import get_db

st.set_page_config(page_title="Manager Portal | Libjaras", page_icon="🛠️", layout="wide")
st.session_state.setdefault("user", UserSession())

try:
    from services.auth_service import revalidate_session
    revalidate_session()
except ImportError:
    pass

db = get_db()
user = st.session_state.user

st.title("🛠️ Manager Administration Portal")
st.page_link("app.py", label="← Back to Bookstore", icon="📚")
st.divider()

if not user.is_logged_in or user.user_rank != "MR":
    st.error("Access Denied: Only authenticated Managers (MR) can access catalog and account administration.")
    st.stop()

tab_books, tab_customers = st.tabs(["📚 Manage Books (UC-011)", "👥 Manage Customers (UC-014)"])

with tab_books:
    st.subheader("Add New Book to Catalog")
    with st.form("add-book-form"):
        col1, col2 = st.columns(2)
        title = col1.text_input("Title *")
        author = col2.text_input("Author *")
        genre = col1.text_input("Genre *", placeholder="e.g., Sci-Fi, Fantasy, Romance")
        publisher = col2.text_input("Publisher *")
        price = col1.number_input("Price ($) *", min_value=0.01, value=14.99, step=0.50)
        quantity = col2.number_input("Initial Stock Quantity *", min_value=0, value=10, step=1)
        summary = st.text_area("Book Summary")
        cover = st.text_input("Cover Filename or URL (optional)", placeholder="e.g., B011.png")

        if st.form_submit_button("Add Book", type="primary", use_container_width=True):
            if not (title.strip() and author.strip() and genre.strip() and publisher.strip()):
                st.error("Title, Author, Genre, and Publisher are required.")
            else:
                existing = db.get_all_books()
                next_id = max([int(b["bookID"]) for b in existing if str(b["bookID"]).isdigit()] + [0]) + 1
                ok, msg = db.add_book(
                    next_id,
                    title.strip(),
                    author.strip(),
                    genre.strip(),
                    publisher.strip(),
                    float(price),
                    int(quantity),
                    summary.strip(),
                    cover.strip(),
                )
                if ok:
                    st.success(f"{msg} (Assigned Book ID: {next_id})")
                    st.rerun()
                else:
                    st.warning(msg)

    st.divider()
    st.subheader("Adjust Book Inventory")
    books = db.get_all_books()
    if not books:
        st.info("No books in catalog.")
    else:
        book_options = {f"[{b['bookID']}] {b['title']} — Stock: {b['quantity']}": b["bookID"] for b in books}
        selected_label = st.selectbox("Select Book", list(book_options.keys()))
        selected_book_id = book_options[selected_label]
        delta = st.number_input("Stock Adjustment (+/-)", value=5, step=1)

        if st.button("Update Inventory", use_container_width=True):
            if delta == 0:
                st.warning("Enter a non-zero quantity change.")
            else:
                ok, msg = db.update_inventory(selected_book_id, int(delta))
                if ok:
                    st.success(msg)
                    st.rerun()
                else:
                    st.error(msg)

with tab_customers:
    st.subheader("Customer Account Lookup & Management")
    all_users = db.get_all_users()
    if not all_users:
        st.info("No user accounts found.")
    else:
        user_options = {
            f"{u['userID']} — {u.get('name', 'User')} ({u.get('role', 'RC')}) | Balance: ${float(u.get('balance', 0)):.2f} | {'SUSPENDED' if u.get('suspended') else 'Active'}": u["userID"]
            for u in all_users
        }
        chosen_user_label = st.selectbox("Select Account", list(user_options.keys()))
        target_id = user_options[chosen_user_label]
        target_user = db.get_user(target_id)

        if target_user:
            with st.form("edit-customer-form"):
                c1, c2, c3 = st.columns(3)
                roles = ["RC", "VP", "MR"]
                current_role = target_user.get("role", "RC")
                role_idx = roles.index(current_role) if current_role in roles else 0

                new_role = c1.selectbox("Account Role", roles, index=role_idx)
                new_balance = c2.number_input(
                    "Account Balance ($)",
                    min_value=0.0,
                    value=max(0.0, float(target_user.get("balance", 0.0))),
                    step=10.0,
                )
                new_suspended = c3.checkbox("Account Suspended", value=bool(target_user.get("suspended", False)))

                if st.form_submit_button("Save Account Changes", type="primary", use_container_width=True):
                    updated_record = dict(target_user)
                    updated_record["role"] = new_role
                    updated_record["balance"] = round(float(new_balance), 2)
                    updated_record["suspended"] = bool(new_suspended)
                    db.upsert_user(updated_record)
                    st.success(f"Updated account {target_id} ({updated_record.get('name', '')}).")
                    st.rerun()
