import streamlit as st


def add_to_cart(book):

    book_id = book.book_id
    current_quantity = st.session_state.cart.get(book_id, 0)

    # Check stock availability
    if current_quantity >= book.availability:

        return False, (
            f"Sorry! Only {book.availability} copies of "
            f"{book.title} are available. "
            "You cannot add more than the available stock."
        )

    st.session_state.cart[book_id] = current_quantity + 1

    return True, f"{book.title} added to your cart!"

    
def remove_from_cart(book_id):
    st.session_state.cart.pop(book_id, None)


def update_quantity(book, quantity):

    if quantity <= 0:
        remove_from_cart(book.book_id)
        return

    if quantity > book.availability:
        return

    st.session_state.cart[book.book_id] = quantity


def clear_cart():

    st.session_state.cart.clear()


def calculate_subtotal(books):

    subtotal = 0

    for book_id, quantity in st.session_state.cart.items():

        book = next(
            (b for b in books if b.book_id == book_id),
            None
        )

        if book:
            subtotal += book.price * quantity

    return subtotal
