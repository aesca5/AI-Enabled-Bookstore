"""Manager forms for books and customer accounts."""
import streamlit as st

from services.manager_service import remove_book, save_book, update_customer

ROLES = {"RC": "Registered customer", "VP": "VIP customer"}


def book_manager(db, actor_id, done):
    books = sorted(db.get_all_books(), key=lambda b: b["title"])
    by_id = {b["bookID"]: b for b in books}
    book_id = st.selectbox(
        "Book", [None, *by_id], key="manage_book",
        format_func=lambda i: "➕ Add a new book" if i is None else f"{by_id[i]['title']} · {by_id[i]['author']}",
    )
    book = by_id.get(book_id, {})
    genres = sorted({b["genre"] for b in books})

    with st.form(f"book-{book_id}", clear_on_submit=False):
        left, right = st.columns(2)
        fields = {
            "title": left.text_input("Title *", book.get("title", "")),
            "author": right.text_input("Author *", book.get("author", "")),
            "genre": left.selectbox(
                "Category * (pick one or type a new one)", genres, accept_new_options=True,
                index=genres.index(book["genre"]) if book else None,
            ),
            "publisher": right.text_input("Publisher *", book.get("publisher", "")),
            "price": left.number_input("Price ($) *", 0.0, value=float(book.get("price", 0)), step=1.0),
            "quantity": right.number_input("Copies in stock *", 0, value=int(book.get("quantity", 0))),
            "year": left.number_input("Year published", -3000, 3000, value=book.get("year"), step=1),
            "summary": st.text_area("Description *", book.get("summary", "")),
        }
        cover = right.file_uploader("Cover picture", type=["png", "jpg", "jpeg"])
        if st.form_submit_button("Save changes" if book else "Add book", type="primary"):
            ok, message = save_book(db, actor_id, fields, book_id, cover.getvalue() if cover else None)
            if ok:
                done(message)
            st.error(message)

    if book:
        with st.popover("Remove this book"):
            st.write(f"Remove **{book['title']}** from the catalog?")
            if st.button("Yes, remove it", key=f"remove-{book_id}"):
                ok, message = remove_book(db, actor_id, book_id)
                if ok:
                    del st.session_state["manage_book"]
                    done(message)
                st.error(message)


def customer_manager(db, actor_id, done):
    query = st.text_input("Find a customer by name or ID").strip().lower()
    customers = [
        u for u in db.get_all_users()
        if u["role"] in ROLES and query in f"{u['name']} {u['userID']}".lower()
    ]
    if not customers:
        st.info("No matching customer.")
    for u in customers:
        status = "🔴 Suspended" if u.get("suspended") else "🟢 Active"
        with st.expander(f"{u['name']} ({u['userID']}) · {ROLES[u['role']]} · {status} · ${u['balance']:.2f}"):
            st.caption(
                f"Spent \\${u.get('totalSpent', 0):.2f} · {len(db.get_user_orders(u['userID']))} order(s) · "
                f"{u.get('warnings', 0)} warning(s)"
            )
            with st.form(f"customer-{u['userID']}"):
                left, middle, right = st.columns(3, vertical_alignment="bottom")
                balance = left.number_input("Balance ($)", value=float(u["balance"]), step=5.0)
                role = middle.selectbox("Type", list(ROLES), list(ROLES).index(u["role"]), format_func=ROLES.get)
                suspended = right.checkbox("Suspended", bool(u.get("suspended")))
                if st.form_submit_button("Save"):
                    ok, message = update_customer(db, actor_id, u["userID"], balance, role, suspended)
                    if ok:
                        done(message)
                    st.error(message)
