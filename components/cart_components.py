import streamlit as st

from services.cart_service import (
    add_to_cart,
    remove_from_cart,
    update_quantity,
    clear_cart,
    calculate_subtotal
)


def sidebar_cart(books):
    st.sidebar.divider()
    st.sidebar.subheader("🛒 Your Shopping Cart")

    cart = st.session_state.cart

    if not cart:
        st.sidebar.info("Your cart is empty.")

    else:
        for book_id, quantity in cart.items():
            book = next(
                (b for b in books if b.book_id == book_id),
                None
            )

            if book is None:
                continue

            st.sidebar.write(f"**{book.title}**")
            st.sidebar.caption(
                f"{quantity} × ${book.price:.2f}"
            )

        st.sidebar.divider()
        subtotal = calculate_subtotal(books)
        st.sidebar.metric("Subtotal", f"${subtotal:.2f}")

    st.sidebar.page_link(
        "pages/shopping-cart.py",
        label="View Shopping Cart",
        icon="🛒",
        use_container_width=True
    )


def shopping_cart_panel(books):
    st.title("🛒 Your Shopping Cart")

    st.page_link(
        "app.py",
        label="← Continue Shopping",
        icon="📚"
    )

    st.divider()
    cart = st.session_state.cart

    if not cart:
        st.info("Your shopping cart is empty.")
        return

    for book_id in list(cart.keys()):
        book = next(
            (b for b in books if b.book_id == book_id),
            None
        )

        if book is None:
            continue

        quantity = cart[book_id]
        item_total = book.price * quantity

        with st.container(border=True):

            image_col, details_col, controls_col = st.columns(
                [1, 3, 2]
            )

            with image_col:

                if book.cover_image:
                    st.image(book.cover_image, width=100)

            with details_col:
                st.subheader(book.title)
                st.caption(book.author)

                st.write(f"${book.price:.2f} each")
                st.write(f"Item total: ${item_total:.2f}")

            with controls_col:

                st.write("Quantity")

                minus, number, plus = st.columns(3)

                if minus.button(
                    "−",
                    key=f"minus-{book_id}",
                ):
                    if quantity <= 1:
                        del st.session_state.cart[book_id]
                    else:
                        st.session_state.cart[book_id] -= 1

                    st.rerun()

                number.write(f"**{quantity}**")

                if plus.button(
                    "+",
                    key=f"plus-{book_id}",
                    #ADD OOS WARNING NEXT
                    disabled=quantity >= book.availability
                ):
                    update_quantity(book, quantity + 1)
                    st.rerun()

                if st.button(
                    "Remove",
                    key=f"remove-{book_id}",
                    use_container_width=True
                ):

                    remove_from_cart(book_id)
                    st.rerun()

    st.divider()
    subtotal = calculate_subtotal(books)
    st.metric("Subtotal", f"${subtotal:.2f}")

    if st.button("Clear Shopping Cart"):
        clear_cart()
        st.rerun()

    st.button(
        "Proceed to Checkout",
        type="primary",
        use_container_width=True,
        disabled=not cart
    )