"""Sign in by face, or set it up while signed in (UC-004)."""
import hashlib

import streamlit as st

from components.nav import init_page_state, render_header
from services.app_data import get_db
from services.auth_service import SUSPENDED_ACCOUNT_MESSAGE, sign_in
from services.face_service import MAX_ATTEMPTS, authenticate_face, face_vector, load_faces, save_face

st.set_page_config(page_title="Face Sign-In | Libjaras", page_icon="🙂", layout="wide")

db = get_db()
init_page_state(db)
render_header(db, "face")
user = st.session_state.user


def read_face(photo):
    try:
        with st.spinner("Checking your photo..."):
            return face_vector(photo.getvalue())
    except ValueError as error:
        st.error(str(error))
    except OSError:
        st.error("Face recognition is unavailable right now. Please use your password.")
    return None


if user.user_id:
    st.title("🙂 Face Sign-In Setup")
    if message := st.session_state.pop("face_flash", None):
        st.success(message)

    enrolled = user.user_id in load_faces()
    st.write("Face sign-in is **on** for your account." if enrolled else "Take a photo to turn on face sign-in.")
    st.caption("Only a numeric description of your face is saved, on this computer. The photo is not kept.")

    photo = st.camera_input("Your photo", key="face_setup")
    if photo and st.button("Save my face", type="primary"):
        vector = read_face(photo)
        if vector is not None:
            save_face(user.user_id, vector)
            st.session_state["face_flash"] = "Face sign-in is ready."
            st.rerun()
    if enrolled and st.button("Turn off face sign-in"):
        save_face(user.user_id, None)
        st.session_state["face_flash"] = "Face sign-in is off."
        st.rerun()
    st.stop()

st.title("🙂 Sign In with Your Face")

if st.session_state.get("face_attempts", 0) >= MAX_ATTEMPTS:
    st.error("Face sign-in failed 3 times. Please sign in with your password.")
    st.stop()

if not load_faces():
    st.info("Nobody has set up face sign-in yet. Sign in with your password, then open this page.")
    st.stop()

photo = st.camera_input("Look at the camera", key="face_login")
if photo:
    vector = read_face(photo)
    if vector is not None:
        status, account = authenticate_face(db, vector)
        if status == "authenticated":
            sign_in(st.session_state, account, auth_method="face")
            st.session_state["face_attempts"] = 0
            st.switch_page("app.py")
        elif status == "suspended":
            st.warning(SUSPENDED_ACCOUNT_MESSAGE)
        else:
            # A rerun with the same photo is not a new attempt.
            digest = hashlib.sha256(photo.getvalue()).hexdigest()
            if st.session_state.get("face_last_photo") != digest:
                st.session_state["face_last_photo"] = digest
                st.session_state["face_attempts"] = st.session_state.get("face_attempts", 0) + 1
            left = MAX_ATTEMPTS - st.session_state["face_attempts"]
            st.error(f"Unable to verify you. {left} attempt(s) left.")
