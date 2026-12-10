"""UC-009 chat: answers from local files first (RAG), otherwise from a local LLM (Ollama).

Account and sales figures are never sent to the model; they are quoted from the files.
"""
import json
import math
import os
import re
import urllib.request
from collections import Counter

MODEL = os.environ.get("BOOKSTORE_MODEL", "llama3.2:3b")
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434/api/chat")
MIN_COVERAGE = 0.5  # share of the question's word weight a section must contain

FILES = "📁 From our store files (RAG)"
FILES_LLM = f"📁 From our store files (RAG), worded by {MODEL}"
LLM = f"🤖 From the {MODEL} language model, not our store files"
LOCKED = "🔒 Depends on your account type"
OFFLINE = "⚠️ Not in our store files, and the language model is not running"

STOPWORDS = set(
    "a an and any are as at be book by can do does for from get give have how i if in is it me my of on or "
    "our please show so tell that the their them there these this to us was we what when where which who why "
    "will with would you your about want need know explain happen go going over".split()
)
FACTS = re.compile(
    r"\b(price|cost|how much|stock|availab\w*|copies|who (wrote|is the author)|author|rat(ing|ed)|reviews?|"
    r"publish\w*|about|descri\w*|summary|details|tell me|show|find|do you (have|sell)|buy)\b"
)
RECOMMEND = re.compile(r"\b(recommend\w*|suggest\w*|similar|something|popular|best|top|looking for|books?|novels?|read|more)\b")
SIMILAR = re.compile(r"\b(similar|like|more)\b")
FINANCE = re.compile(r"\b(financ\w*|revenue|profits?|earnings|income|money (did|does|has) (the|this|your|our) store|(total|our|store|sales) (sales|report)|fines collected)\b")
STOCK = re.compile(r"\b(low stock|low on stock|restock|reorder|inventory|order list|to.order|no.order|sold out)\b")
CUSTOMERS = re.compile(r"\b(u\d{3,}|customers|suspended (accounts?|users?)|other (users?|accounts?)|all accounts)\b")
ACCOUNT = re.compile(
    r"\b(my (account|balance|orders?|purchases?|warnings?|spending|history|status|savings|discounts?)|"
    r"(have|did|do) i (spen[dt]|b(ought|uy)|order(ed)?|saved?|owe)|i have left)\b"
)
POLICY = re.compile(r"\b(what happens|if i|how (do|can|does)|why)\b")
ORDINALS = {"first": 0, "1st": 0, "second": 1, "2nd": 1, "third": 2, "3rd": 2, "last": -1}


def words(text):
    found = [re.sub(r"ies$", "y", w) if len(w) > 4 else w for w in re.findall(r"[^\W_]+", text.lower())]
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in found]


def keywords(text):
    return [w for w in words(text) if w not in STOPWORDS]


def phrase(text):
    """Space-padded words, so ' dune ' is found in ' tell me about dune '."""
    return f" {' '.join(words(text))} "


# --- Retrieval ---
def load_sections(path, role):
    """[(title, body)] the role may read."""
    with open(path, encoding="utf-8") as f:
        parts = re.split(r"^## ", f.read(), flags=re.M)[1:]
    sections = []
    for part in parts:
        title, _, body = part.partition("\n")
        if "[MR]" in title and role != "MR":
            continue
        sections.append((title.replace("[MR]", "").strip(), body.strip()))
    return sections


def retrieve(question, sections, limit=2):
    """Best sections, weighting rare words more; empty if the question is about something else."""
    asked = set(keywords(question))
    if not asked or not sections:
        return []
    bags = [(title, body, Counter(keywords(f"{title} {title} {body}"))) for title, body in sections]
    df = Counter(w for _, _, bag in bags for w in bag)
    weight = {w: math.log(1 + len(bags) / (1 + df[w])) for w in asked}
    total = sum(weight.values())

    scored = []
    for title, body, bag in bags:
        hits = [w for w in asked if bag[w]]
        if hits and sum(weight[w] for w in hits) / total >= MIN_COVERAGE:
            scored.append((sum(weight[w] * (1 + math.log(bag[w])) for w in hits), title, body))
    scored.sort(key=lambda s: -s[0])
    return [(t, b) for score, t, b in scored[:limit] if score >= 0.6 * scored[0][0]]


# --- Language model ---
def ask_llm(system, history, question):
    """Model reply, or None when Ollama is not available."""
    messages = [{"role": "system", "content": system}, *history[-6:], {"role": "user", "content": question}]
    body = json.dumps({
        "model": MODEL, "messages": messages, "stream": False, "keep_alive": "2h",
        "options": {"temperature": 0.2, "num_predict": 220},
    }).encode()
    try:
        request = urllib.request.Request(OLLAMA_URL, body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=90) as response:
            return json.load(response)["message"]["content"].strip() or None
    except (OSError, ValueError, KeyError):
        return None


# --- Catalog ---
def describe(book):
    year = book.get("year")
    when = f", {year if year > 0 else f'{-year} BC'}" if year else ""
    rating = f"rated {book['rating']}/5 by {book['review_count']} reader(s)" if book.get("review_count") else "not rated yet"
    stock = f"{book['quantity']} in stock" if book["quantity"] > 0 else "sold out"
    return (
        f"**{book['title']}** by {book['author']} ({book['genre']}{when}): {book['summary']} "
        f"It costs \\${book['price']:.2f}, is {rating}, and is {stock}."
    )


def title_matches(text, books):
    """Books named in the question, longest title first ('Dune Messiah' hides 'Dune')."""
    found = []
    for book in sorted(books, key=lambda b: -len(b["title"])):
        name = re.sub(r"^(the|a|an) ", "", re.split(r"[:,(\[]", book["title"].lower())[0].strip())
        if name and phrase(name) in text:
            text = text.replace(phrase(name), " ")
            found.append(book)
    return found


def catalog_filter(question, text, books):
    """(matching books, description) for genre, author and price words; None if there are none."""
    asked, labels = books, []
    spoken = text.replace(" science fiction ", " sci fi ")

    genres = {b["genre"] for b in books}
    genre = [g for g in genres if phrase(g) in spoken]
    if not genre:  # "fantasy novels" also finds "Drama and Fantasy"
        genre = [g for g in genres if set(keywords(g)) - {"fiction", "story"} & set(keywords(question))]
    if genre:
        asked = [b for b in asked if b["genre"] in genre]
        labels.append(" / ".join(sorted(genre)))

    authors = {b["author"] for b in books if b["author"] != "Unknown" and phrase(b["author"].split()[-1]) in text}
    if authors:
        asked = [b for b in asked if b["author"] in authors]
        labels.append("by " + " or ".join(sorted(authors)))

    if limit := re.search(r"(?:under|below|less than|cheaper than|up to|max\w*)\s*\$?\s*(\d+(?:\.\d+)?)", question.lower()):
        asked = [b for b in asked if b["price"] <= float(limit[1])]
        labels.append(f"up to \\${float(limit[1]):.2f}")
    return (asked, ", ".join(labels)) if labels else None


# --- Records from the data files, by role ---
def manager_answer(question, db):
    q = question.lower()
    if FINANCE.search(q):
        f = db.get_finance_summary()
        return (
            f"**Finance report:** {f['orders']} orders, {f['books_sold']} books sold. "
            f"Sales \\${f['sales']:.2f}, VIP discounts \\${f['discounts']:.2f}, tax \\${f['tax']:.2f}, "
            f"fines \\${f['fines']:.2f}, total charged \\${f['charged']:.2f}."
        )
    if STOCK.search(q):
        to_order, no_order = db.get_order_lists()
        low = sorted((b for b in db.get_all_books() if b["quantity"] <= 5), key=lambda b: b["quantity"])
        names = lambda books: ", ".join(b["title"] for b in books) or "none"
        return (
            f"**To order:** {names(to_order)}. **Do not order:** {names(no_order)}. **Low stock:** "
            + (", ".join(f"{b['title']} ({b['quantity']})" for b in low) or "none") + "."
        )
    if CUSTOMERS.search(q):
        users = [u for u in db.get_all_users() if u["role"] != "MR"]
        ids = set(re.findall(r"u\d{3,}", q))
        if ids:
            users = [u for u in users if u["userID"].lower() in ids]
        elif "suspended" in q:
            users = [u for u in users if u.get("suspended")]
        if not users:
            return "No matching customer accounts."
        return "\n".join(
            f"- **{u['name']}** ({u['userID']}, {u['role']}): balance \\${u['balance']:.2f}, "
            f"spent \\${u.get('totalSpent', 0):.2f}, {u.get('warnings', 0)} warning(s)"
            + (", **suspended**" if u.get("suspended") else "")
            for u in users
        )
    return None


def account_answer(db, user_id, role):
    if role == "VS":
        return "Please sign in first. Then I can tell you about your balance and orders."
    if role == "MR":
        return "Manager accounts don't buy books. Ask me about a customer by ID, such as U003."
    user, orders = db.get_user(user_id), db.get_user_orders(user_id)
    titles = list(dict.fromkeys(i["title"] for o in orders for i in o["items"]))
    text = (
        f"Your balance is \\${user['balance']:.2f}. You have made {len(orders)} order(s) and spent "
        f"\\${user.get('totalSpent', 0):.2f}. Books bought: {', '.join(titles) or 'none yet'}. "
        f"Review warnings: {user.get('warnings', 0)}."
    )
    if role == "VP":
        text += f" As a VIP you have saved \\${sum(o.get('discount', 0) for o in orders):.2f} so far."
    return text


def reply(question, db, role="VS", user_id=None, history=(), last_books=(), llm=ask_llm):
    """Return {"text", "source", "books"}. `last_books` are the IDs shown most recently."""
    def result(text, source=FILES, found=()):
        return {"text": text, "source": source, "books": [b["bookID"] for b in found]}

    q, text = question.lower(), phrase(question)
    books = db.get_all_books()
    by_id = {b["bookID"]: b for b in books}
    recent = [by_id[i] for i in last_books if i in by_id]

    if re.fullmatch(r"\W*(hi|hello|hey|good (morning|afternoon|evening))\b( there)?\W*", q):
        return result("Hello! Ask me for a book, about VIP or store rules, or anything else.", "")

    # Records, according to the role
    own = bool(ACCOUNT.search(q) and not POLICY.search(q))
    if role == "MR" and (answer := manager_answer(question, db)):
        return result(answer)
    if own and not (user_id and re.search(r"\bu\d{3,}\b", q) and user_id.lower() not in q):
        return result(account_answer(db, user_id, role), LOCKED if role in ("VS", "MR") else FILES)
    if role != "MR" and (FINANCE.search(q) or CUSTOMERS.search(q)):
        return result("Sorry, that is private store information. Only managers can see it.", LOCKED)

    # Books: named, or referred to from the last answer
    named = title_matches(text, books)
    if not named and recent:
        picked = next((n for w, n in ORDINALS.items() if f" {w} " in text), None)
        if picked is not None and picked < len(recent):
            named = [recent[picked]]
        elif re.search(r"\b(it|its|that one|this one|that book|this book)\b", q):
            named = recent[:1]

    wanted = catalog_filter(question, text, books)
    if named and SIMILAR.search(q) and not q.startswith(("tell me more", "more about")):
        seed = named[0]
        close = [
            b for b in books if b["bookID"] != seed["bookID"] and b["quantity"] > 0
            and (b["author"] == seed["author"] or b["genre"] == seed["genre"])
        ]
        close.sort(key=lambda b: (b["author"] != seed["author"], -b["rating"]))
        if close:
            return result(f"If you like {seed['title']}, try these:", found=close[:3])
    if named and (FACTS.search(q) or len(keywords(question)) <= len(keywords(named[0]["title"])) + 1):
        return result("\n\n".join(describe(b) for b in named[:3]), found=named[:3])
    if not named and wanted and (RECOMMEND.search(q) or FACTS.search(q) or len(keywords(question)) <= 3):
        found = sorted((b for b in wanted[0] if b["quantity"] > 0), key=lambda b: -b["rating"])
        if not found:
            return result(f"We have nothing in stock for: {wanted[1]}. Try another genre, author or price.")
        return result(f"Here is what we have ({wanted[1]}):", found=found[:3])

    # Store topics
    sections = [] if named else retrieve(question, load_sections(db.store_info_file, role))
    if sections:
        context = "\n\n".join(f"{title}: {body}" for title, body in sections)
        answer = llm(
            "You are the Libjaras bookstore assistant. Answer in 1 to 3 sentences using only these store notes. "
            f"Do not add anything that is not in them.\n\n{context}", [], question,
        )
        return result(answer.replace("$", "\\$"), FILES_LLM) if answer else result(sections[0][1].replace("$", "\\$"))

    if not named and re.search(r"\b(recommend\w*|suggest\w*|what should i read|something to read|popular|best ?sell\w*)\b", q):
        picks = db.get_recommendations(user_id)
        return result("\n".join(["Here are my picks:"] + [f"- {b['title']}: {why}" for b, why in picks]), found=[b for b, _ in picks])

    if not named and re.search(r"\b(do you|does the store|is|are) .*\b(have|sell|carry|in stock|available)\b", q):
        return result("I couldn't find that in our catalog. Try a title, an author or a genre.")

    # Everything else goes to the language model
    facts = f" The customer is asking about this book: {describe(named[0])}" if named else ""
    answer = llm(
        "You are a friendly assistant in a bookstore. Answer in at most 4 sentences. "
        "You do not know this store's policies, prices or stock, so never state any." + facts, list(history), question,
    )
    if answer:
        return result(answer.replace("$", "\\$"), LLM, named[:1])
    if named:
        return result(describe(named[0]), found=named[:1])
    return result(
        "I can't answer that right now. Ask me about our books, VIP membership, fines, reviews or your account.", OFFLINE
    )
