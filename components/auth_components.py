"""Streamlit account controls for the bookstore demo."""

import streamlit as st

from services.app_data import get_db
from services.auth_service import (
    BIOMETRIC_ROLES,
    INVALID_CREDENTIALS_MESSAGE,
    SUSPENDED_ACCOUNT_MESSAGE,
    authenticate_account,
    revalidate_session,
    sign_in,
    sign_out,
    take_auth_notice,
)
from services.voice_auth import (
    load_voiceprint,
    save_voiceprint,
    voice_features,
    voice_matches,
)


def _submit_sign_in():
    """Form callback: authenticate before the next script rerun."""
    account_id = st.session_state.get("signin_account_id", "")
    password = st.session_state.get("signin_password", "")
    status, account = authenticate_account(get_db(), account_id, password)

    # The callback runs before the rerun, so clearing the password widget here
    # avoids retaining the submitted secret in session state.
    st.session_state["signin_password"] = ""

    if status == "authenticated":
        if account.get("role") in BIOMETRIC_ROLES:
            st.session_state["auth_feedback"] = "Use voice sign-in for this account. Set it up once with the password if needed."
        else:
            sign_in(st.session_state, account)
            st.session_state["signin_account_id"] = ""
            st.session_state["auth_feedback"] = None
    elif status == "suspended":
        st.session_state["auth_feedback"] = SUSPENDED_ACCOUNT_MESSAGE
    else:
        st.session_state["auth_feedback"] = INVALID_CREDENTIALS_MESSAGE


def _submit_voice_enrollment():
    """Verify the account password once and save its voice feature vector."""
    account_id = st.session_state.get("voice_enroll_id", "")
    password = st.session_state.get("voice_enroll_password", "")
    recording = st.session_state.get("voice_enroll_sample")
    status, account = authenticate_account(get_db(), account_id, password)
    sample = voice_features(recording.getvalue()) if recording else None
    st.session_state["voice_enroll_password"] = ""
    if status == "suspended":
        st.session_state["auth_feedback"] = SUSPENDED_ACCOUNT_MESSAGE
    elif status != "authenticated" or account.get("role") not in BIOMETRIC_ROLES:
        st.session_state["auth_feedback"] = INVALID_CREDENTIALS_MESSAGE
    elif sample is None:
        st.session_state["auth_feedback"] = "Please record a clear WAV sample lasting at least half a second."
    else:
        save_voiceprint(account["userID"], sample)
        st.session_state["auth_feedback"] = "Voice sign-in is ready. You can now sign in with your account ID and voice."


def _submit_voice_sign_in():
    """Authenticate a biometric account using its recorded voice sample."""
    account_id = st.session_state.get("voice_signin_id", "")
    recording = st.session_state.get("voice_signin_sample")
    db = get_db()
    account = db.get_user(account_id.strip().upper()) if account_id else None
    features = voice_features(recording.getvalue()) if recording else None
    if not account or account.get("role") not in BIOMETRIC_ROLES:
        st.session_state["auth_feedback"] = INVALID_CREDENTIALS_MESSAGE
    elif account.get("suspended", False):
        st.session_state["auth_feedback"] = SUSPENDED_ACCOUNT_MESSAGE
    elif not load_voiceprint(account["userID"]):
        st.session_state["auth_feedback"] = "Set up voice sign-in first using the account password."
    elif features is None or not voice_matches(load_voiceprint(account["userID"]), features):
        st.session_state["auth_feedback"] = INVALID_CREDENTIALS_MESSAGE
    else:
        sign_in(st.session_state, account, auth_method="voice")


def render_auth_controls(db, slot):
    """Render sign-in or current-account controls in a Streamlit column/slot."""
    signed_in = revalidate_session(db, st.session_state)
    notice = take_auth_notice(st.session_state)
    if notice:
        slot.warning(notice)

    if signed_in:
        role = st.session_state.user.user_rank
        role_name = {
            "MR": "Manager",
            "VP": "VIP Customer",
            "RC": "Regular Customer",
            "VS": "Visitor",
        }.get(role, "Account")
        label = f"👤 {role_name}"
    else:
        label = "Profile / Sign in"

    with slot.popover(label):
        if signed_in:
            st.write(f"Signed in as **{role_name}**.")
            st.page_link("pages/face-sign-in.py", label="Face sign-in setup", icon="🙂")
            if st.button("Sign out", key="auth-sign-out", use_container_width=True):
                sign_out(st.session_state, "You have been signed out.")
                st.rerun()
        else:
            st.subheader("Sign in")
            tab_voice, tab_enroll, tab_manager = st.tabs(["Voice sign in", "First-time voice setup", "Manager sign in"])
            with tab_voice:
                st.caption('Enter your account ID and say “Libjaras helps me find my next book” in a quiet room.')
                voice_id = st.text_input("Account ID", key="voice_signin_id", placeholder="e.g. U001")
                recording = st.audio_input("Record your voice", key="voice_signin_sample")
                st.button(
                    "Sign in with voice", type="primary", key="voice-sign-in",
                    use_container_width=True, on_click=_submit_voice_sign_in,
                )
            with tab_enroll:
                st.caption('Verify the account password once, then record “Libjaras helps me find my next book” for 2–5 seconds.')
                enroll_id = st.text_input("Account ID", key="voice_enroll_id", placeholder="e.g. U001")
                enroll_password = st.text_input("Account password", type="password", key="voice_enroll_password")
                enroll_recording = st.audio_input("Enroll voice sample", key="voice_enroll_sample")
                st.button(
                    "Save voice setup", key="voice-enroll", use_container_width=True,
                    on_click=_submit_voice_enrollment,
                )
            with tab_manager:
                st.caption("Manager accounts continue to use account ID and password.")
                with st.form("bookstore-sign-in"):
                    st.text_input("Account ID", key="signin_account_id", placeholder="e.g. U002")
                    st.text_input("Password", type="password", key="signin_password")
                    st.form_submit_button(
                        "Sign in", type="primary", use_container_width=True,
                        on_click=_submit_sign_in,
                    )

            st.page_link("pages/face-sign-in.py", label="Sign in with your face", icon="🙂")

            feedback = st.session_state.get("auth_feedback")
            if feedback:
                if feedback == INVALID_CREDENTIALS_MESSAGE:
                    st.error(feedback)
                else:
                    st.warning(feedback)
