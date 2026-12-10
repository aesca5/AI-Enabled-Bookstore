"""AI chat assistant panel, rendered at the bottom of any page when opened."""

import streamlit as st

from models import ChatMessage
from components.book_components import add_book_to_cart


def assistant_reply(prompt, books):
    text = prompt.lower()
    message_id = len(st.session_state.messages) + 1

    hyperion = next((b for b in books if b.title.lower() == "hyperion"), None)
    if hyperion and "hyperion" in text and ("description" in text or "about" in text):
        return ChatMessage(message_id, "ai", hyperion.summary, suggested_books=[hyperion.book_id])

    if any(word in text for word in ("sci-fi", "science fiction", "dune", "recommend")):
        return ChatMessage(
            message_id, "ai", "Based on your preferences, here are two top picks:", suggested_books=[1, 2]
        )

    return ChatMessage(
        message_id, "ai",
        "I can recommend books by genre, author, mood, or similarity to a title you enjoy.",
    )


def render_chat_panel(books):
    if not st.session_state.get("chat_open"):
        return

    st.divider()
    header, close = st.columns([8, 1])
    header.header("AI Chat Assistant")
    if close.button("✕", help="Close assistant"):
        st.session_state.chat_open = False
        st.rerun()

    with st.container(height=430):
        for message in st.session_state.messages:
            with st.chat_message("assistant" if message.sender == "ai" else "user"):
                st.write(message.text)
                for book_id in message.suggested_books:
                    book = next((b for b in books if b.book_id == book_id), None)
                    if book is None:
                        continue
                    st.markdown(
                        f"**{book.title}** — {book.author}  \n⭐ {book.star_rating}/5 · ${book.price:.2f}"
                    )
                    a, b = st.columns(2)
                    if a.button("View Book Page", key=f"chat-view-{message.message_id}-{book_id}"):
                        st.session_state.selected_book_id = book.book_id
                        st.switch_page("pages/book-details.py")
                    if b.button("Add to Cart", key=f"chat-cart-{message.message_id}-{book_id}"):
                        add_book_to_cart(book)

    if prompt := st.chat_input("Type your message or prompt here..."):
        st.session_state.messages.append(ChatMessage(len(st.session_state.messages) + 1, "user", prompt))
        st.session_state.messages.append(assistant_reply(prompt, books))
        st.rerun()