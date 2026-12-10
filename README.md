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

## Run tests

```bash
python -m unittest discover -s tests
```
