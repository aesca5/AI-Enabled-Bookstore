"""Shared page header: title, global search, primary navigation, account controls."""

import streamlit as st

from components.auth_components import render_auth_controls
from services.app_data import get_db
from services.auth_service import revalidate_session

CATALOG_PAGE = "pages/catalog.py"


def manager_link():
    """Extra navigation row that only managers see."""
    if st.session_state.user.user_rank == "MR":
        st.page_link("pages/store-reports.py", label="Store Reports & Moderation", icon="📊")


def init_page_state(db):
    """Set session defaults and revalidate the login. Call first on every page."""
    st.session_state.setdefault("active_query", "")
    st.session_state.setdefault("visual_results", None)
    st.session_state.setdefault("selected_book_id", None)
    revalidate_session(db, st.session_state)


def _run_search():
    """Callback for the search box and Search button: store the query, then go to the catalog."""
    query = st.session_state.get("search_input", "").strip()
    st.session_state.active_query = query
    st.session_state.visual_results = None
    if query:
        st.session_state["catalog_sort"] = "Relevance"  # catalog page sort key

    history = st.session_state.user.search_history
    if query and (not history or history[-1] != query):
        history.append(query)
    if query and st.session_state.user.user_id:
        get_db().record_search(st.session_state.user.user_id, query)

    st.session_state["_goto_catalog"] = True


def render_header(db, active):
    """`active` is the current page name ("home", "catalog", ...)."""
    # A callback can't navigate, so it sets a flag and we switch here.
    if st.session_state.pop("_goto_catalog", False) and active != "catalog":
        st.switch_page(CATALOG_PAGE)

    # The search box always mirrors the active query, whichever page set it.
    st.session_state["search_input"] = st.session_state.active_query

    title, search, search_button = st.columns([4, 4, 1])
    title.title("📚 Libjaras Bookstore")
    search.text_input(
        "Global search",
        key="search_input",
        placeholder="Search books or authors...",
        label_visibility="collapsed",
        on_change=_run_search,
    )
    search_button.button("Search", width="stretch", on_click=_run_search)

    nav = st.columns(6)
    nav[0].page_link("app.py", label="Home", icon="🏠", width="stretch")
    nav[1].page_link(CATALOG_PAGE, label="Catalog", icon="📖", width="stretch")
    nav[2].page_link("pages/categories.py", label="Categories", icon="🗂️", width="stretch")
    nav[3].page_link("pages/my-orders.py", label="My Orders", icon="📦", width="stretch")
    if nav[4].button("AI Chat Assistant", width="stretch"):
        st.session_state.chat_open = True
    render_auth_controls(db, nav[5])
    manager_link()