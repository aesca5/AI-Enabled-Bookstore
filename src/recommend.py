"""UC-008 recommendations: explainable, deterministic, no external service."""
from collections import Counter

from search import filter_books

PURCHASE_WEIGHT = 3
SEARCH_WEIGHT = 2
VIEW_WEIGHT = 1
AUTHOR_WEIGHT = 2  # a shared author counts double a shared genre


def popular_books(books, orders):
    """Most purchased and browsed first; ties go to rating, then catalog order."""
    sold = Counter()
    for order in orders:
        for item in order.get("items", []):
            sold[str(item["bookID"])] += item.get("quantity", 1)

    def rank(b):
        activity = PURCHASE_WEIGHT * sold[str(b["bookID"])] + VIEW_WEIGHT * b.get("views", 0)
        return -activity, -b.get("rating", 0), int(b["bookID"])

    return sorted(books, key=rank)


def _signals(books, bought, user):
    """Yield (source_book, weight, reason, reason_if_same_book) from the customer's activity."""
    by_id = {str(b["bookID"]): b for b in books}

    for book_id in bought:
        if book_id in by_id:
            yield by_id[book_id], PURCHASE_WEIGHT, f"Because you bought {by_id[book_id]['title']}", ""

    for book_id in dict.fromkeys(map(str, user.get("viewHistory", []))):
        if book_id in by_id:
            yield by_id[book_id], VIEW_WEIGHT, f"Because you viewed {by_id[book_id]['title']}", "You viewed this recently"

    for query in dict.fromkeys(user.get("searchHistory", [])):
        matches = filter_books(books, query)
        for match in matches:  # split the weight so broad searches don't dominate
            reason = f'Based on your search "{query}"'
            yield match, SEARCH_WEIGHT / len(matches), reason, reason


def recommend(books, orders, user=None, limit=3):
    """Top books as (book, reason). Without a customer, the most popular ones."""
    in_stock = [b for b in popular_books(books, orders) if b.get("quantity", 0) > 0]

    if user is None:
        return [(b, "Popular with our readers") for b in in_stock[:limit]]

    bought = dict.fromkeys(
        str(item["bookID"])
        for order in orders if str(order["userID"]) == str(user["userID"])
        for item in order.get("items", [])
    )
    signals = list(_signals(books, bought, user))

    personal = []
    for book in in_stock:
        if str(book["bookID"]) in bought:
            continue
        score, best, reason = 0, 0, ""
        for source, weight, text, same_text in signals:
            points = weight * (
                (source["genre"] == book["genre"])
                + AUTHOR_WEIGHT * (source["author"] == book["author"])
            )
            score += points
            if points > best:
                best = points
                reason = same_text if source is book else text
        if score:
            personal.append((score, book, reason))
    personal.sort(key=lambda p: -p[0])  # stable: ties keep popularity order

    picks = [(b, reason) for _, b, reason in personal]
    chosen = {str(b["bookID"]) for b, _ in picks}
    rest = [b for b in in_stock if str(b["bookID"]) not in chosen]
    picks += [(b, "Popular with our readers") for b in rest if str(b["bookID"]) not in bought]
    picks += [(b, "Buy it again") for b in rest if str(b["bookID"]) in bought]
    return picks[:limit]
