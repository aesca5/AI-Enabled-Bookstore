# AI-Enabled Bookstore
A collaborative project for Software Engineering at CCNY.

## About
In this project, we will develop an LLM-enabled smart bookstore with secure account management alongside a variety of features. Users will be able to purchase books, see recommendations based on their history, and have access to a reviewing system for each book.

## Contributors
Libjaras Corporation: Jamis Bade, Steven Chen, Abigail Escamilla, Amir Jamil, Ron Vasserman.


## Important Documents
[Specification Document](https://docs.google.com/document/d/1oKEQAtS889m9HEOS11JCWCRH1XoZQP5lJs5100uyIF0/edit?usp=sharing)

[Design Report](https://docs.google.com/document/d/1oKEQAtS889m9HEOS11JCWCRH1XoZQP5lJs5100uyIF0/edit?tab=t.93lf5ka1rtc8)

[Final Report](https://docs.google.com/document/d/1oKEQAtS889m9HEOS11JCWCRH1XoZQP5lJs5100uyIF0/edit?tab=t.a30cec303y01)

[UI Prototypes](docs/ui-prototypes.md)

## Run the GUI prototype

```bash
python -m pip install -r requirements.txt
streamlit run app.py
```

## Demo sign-in accounts

Use these demo-only credentials to try the customer and manager views:

| Account ID | Role | Password |
| --- | --- | --- |
| `U001` | VIP customer | `vp-demo-2026` |
| `U002` | Manager | `manager-demo-2026` |
| `U003` | Regular customer | `customer-demo-2026` |

Passwords are stored in `data/users.txt` as salted PBKDF2-HMAC-SHA256 hashes. These shared credentials are for the local class prototype only.

### Voice sign-in

RC, VP, and SU accounts can enroll a voice sample under **First-time voice setup**, using their account password once. Record the phrase shown in the app, then use **Voice sign in** with the same phrase. The app stores only the derived feature vector in `data/voiceprints.txt`, which is ignored by Git and stays on the local computer; recordings are not saved. Managers continue to sign in with a password.

### Face sign-in

Sign in with voice (or as a manager), open **Face sign-in setup** in the account menu and take a photo. After that, **Sign in with your face** works from the sign-in menu. The first use downloads two OpenCV models (about 39 MB) into `face_models/`. Face data stays in `data/faces.txt` on your computer and is never committed.

### Chat assistant

Store, catalog and account questions are answered from the files in `data/` (store topics are in `data/store_info.txt`). Other questions go to a local language model. To turn it on, install [Ollama](https://ollama.com/download) and run `ollama pull llama3.2:3b`. Without it, the rest of the chat still works. Set `BOOKSTORE_MODEL` to use another model.

### Reset the demo

Purchases, reviews and views are saved to `data/`. Run `git checkout -- data` to restore the demo data.

## Run tests

```bash
python -m unittest discover -s tests
```
