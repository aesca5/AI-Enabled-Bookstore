from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class Book:
    book_id: int
    title: str
    author: str
    publisher: str
    genre: str
    price: float
    star_rating: float
    cover_image: str
    availability: int
    summary: str
    reviews: list[str] = field(default_factory=list)
    popularity: int = 0
    review_count: int = 0
    year: int | None = None


@dataclass
class UserSession:
    user_id: str | None = None
    user_rank: str = "VS"
    is_logged_in: bool = False
    purchase_history: list[int] = field(default_factory=list)
    search_history: list[str] = field(default_factory=list)


@dataclass
class ChatMessage:
    message_id: int
    sender: str
    text: str
    timestamp: datetime = field(default_factory=datetime.now)
    suggested_books: list[int] = field(default_factory=list)
    source: str = ""


@dataclass
class Order:
    order_id: str
    user_id: str
    items: list[dict]
    subtotal: float
    fine: float
    total: float
    timestamp: str
    status: str = "Completed"
    discount: float = 0.0
    discount_rate: float = 0.0
    tax: float = 0.0
    tax_rate: float = 0.0875

@dataclass
class Review:
    user_id: str
    book_id: int
    rating: int
    text: str
    timestamp: str
    verified_purchase: bool = False
