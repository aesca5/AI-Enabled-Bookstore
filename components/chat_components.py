"""AI chat assistant panel, shown under the page header when opened."""

import streamlit as st

from models import ChatMessage
from components.book_components import add_book_to_cart
from services.app_data import get_db

from chat import reply


def assistant_reply(prompt):
    messages = st.session_state.messages
    user = st.session_state.user
    history = [{"role": "assistant" if m.sender == "ai" else "user", "content": m.text} for m in messages[1:]]
    last_books = next((m.suggested_books for m in reversed(messages) if m.suggested_books), [])
    answer = reply(prompt, get_db(), user.user_rank, user.user_id, history, last_books)
    return ChatMessage(len(messages) + 2, "ai", answer["text"], suggested_books=answer["books"], source=answer["source"])


def render_chat_panel(books):
    if not st.session_state.get("chat_open"):
        return

    header, close = st.columns([8, 1])
    header.header("AI Chat Assistant")
    if close.button("✕", help="Close assistant"):
        st.session_state.chat_open = False
        st.rerun()

    with st.container(height=430):
        for message in st.session_state.messages:
            with st.chat_message("assistant" if message.sender == "ai" else "user"):
                st.write(message.text)
                if message.source:
                    st.caption(message.source)
                for book_id in message.suggested_books:
                    book = next((b for b in books if b.book_id == book_id), None)
                    if book is None:
                        continue
                    stars = f"⭐ {book.star_rating:.1f}/5" if book.review_count else "No reviews yet"
                    st.markdown(
                        f"**{book.title}** — {book.author}  \n{stars} · \\${book.price:.2f}"
                    )
                    a, b = st.columns(2)
                    if a.button("View Book Page", key=f"chat-view-{message.message_id}-{book_id}"):
                        st.session_state.selected_book_id = book.book_id
                        st.switch_page("pages/book-details.py")
                    if b.button("Add to Cart", key=f"chat-cart-{message.message_id}-{book_id}"):
                        add_book_to_cart(book)

    with st.container():  # keeps the input under the messages instead of at the bottom of the page
        prompt = st.chat_input("Ask about books, VIP, fines, your account, or anything else...")
    if prompt:
        with st.spinner("Thinking..."):
            answer = assistant_reply(prompt)
        st.session_state.messages += [ChatMessage(len(st.session_state.messages) + 1, "user", prompt), answer]
        st.rerun()
    st.divider()
