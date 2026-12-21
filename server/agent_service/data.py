"""Demo data: the same made-up store as the browser demo, its help articles in English and Urdu,
and a small SQLite database for orders, returns, refunds, tickets and the audit log."""
from __future__ import annotations

from datetime import date, timedelta

from .db import Database

STORE_NAME = "Summit Lark Outfitters"
RETURN_DAYS = 30

HELP = [
    {"id": "shipping", "title": {"en": "Shipping", "ur": "شپنگ"},
     "en": "Standard shipping is free on orders over $75 and takes 3 to 5 business days; under $75 it costs $6.95. Express shipping costs $15 and arrives in 2 business days. Orders placed before 2 pm ship the same business day.",
     "ur": "75 ڈالر سے زیادہ کے آرڈر پر عام شپنگ مفت ہے اور اس میں 3 سے 5 کاروباری دن لگتے ہیں؛ 75 ڈالر سے کم پر اس کی قیمت 6.95 ڈالر ہے۔ ایکسپریس شپنگ کی قیمت 15 ڈالر ہے اور یہ 2 کاروباری دنوں میں پہنچتی ہے۔ دوپہر 2 بجے سے پہلے دیے گئے آرڈر اسی کاروباری دن روانہ کر دیے جاتے ہیں۔"},
    {"id": "returns", "title": {"en": "Returns and refunds", "ur": "واپسی اور رقم کی واپسی"},
     "en": "You can return unworn items with their tags within 30 days of delivery for a full refund to the original payment method. Return shipping is free with our prepaid label. Final-sale items, such as socks, cannot be returned. Refunds arrive within 5 business days after we receive the return.",
     "ur": "ڈیلیوری کے 30 دن کے اندر آپ بغیر استعمال شدہ اشیاء ان کے ٹیگز کے ساتھ واپس کر سکتے ہیں اور پوری رقم اسی ادائیگی کے طریقے پر واپس ملتی ہے۔ ہمارے پری پیڈ لیبل کے ساتھ واپسی کی شپنگ مفت ہے۔ فائنل سیل والی اشیاء، جیسے موزے، واپس نہیں ہو سکتیں۔ واپسی ہمیں ملنے کے بعد 5 کاروباری دنوں میں رقم واپس آ جاتی ہے۔"},
    {"id": "exchanges", "title": {"en": "Exchanges", "ur": "تبادلہ"},
     "en": "To exchange for a different size or colour, start a return for the item and place a new order; this is the fastest way to get the new item. If the new item costs the same, we refund the new order's shipping.",
     "ur": "دوسرے سائز یا رنگ سے تبدیل کرنے کے لیے اس چیز کی واپسی شروع کریں اور نیا آرڈر دیں؛ نئی چیز جلد حاصل کرنے کا یہی سب سے تیز طریقہ ہے۔ اگر نئی چیز کی قیمت اتنی ہی ہو تو ہم نئے آرڈر کی شپنگ کی رقم واپس کر دیتے ہیں۔"},
    {"id": "warranty", "title": {"en": "Warranty", "ur": "وارنٹی"},
     "en": "All gear has a 1-year warranty against manufacturing defects. Tent poles and trekking poles have a 3-year warranty. Normal wear and accidental damage are not covered. To claim, open a ticket with photos of the problem.",
     "ur": "تمام سامان پر تیاری کے نقص کے خلاف 1 سال کی وارنٹی ہے۔ خیمے کے پولز اور ٹریکنگ پولز پر 3 سال کی وارنٹی ہے۔ عام ٹوٹ پھوٹ اور حادثاتی نقصان اس میں شامل نہیں۔ دعویٰ کرنے کے لیے مسئلے کی تصاویر کے ساتھ ٹکٹ کھولیں۔"},
    {"id": "price-match", "title": {"en": "Price match", "ur": "قیمت کا مقابلہ"},
     "en": "We match the price of an identical, in-stock item at a major retailer within 14 days of your purchase. Open a ticket with a link to the lower price.",
     "ur": "خریداری کے 14 دن کے اندر اگر کسی بڑے ریٹیلر کے پاس وہی چیز اسٹاک میں کم قیمت پر ہو تو ہم وہی قیمت کر دیتے ہیں۔ کم قیمت کے لنک کے ساتھ ٹکٹ کھولیں۔"},
    {"id": "store", "title": {"en": "Store hours and location", "ur": "اسٹور کے اوقات اور پتہ"},
     "en": "Our store at 42 Alder Street is open Monday to Saturday from 10:00 to 18:00 and closed on Sunday. Workshop services are by appointment.",
     "ur": "ہمارا اسٹور 42 ایلڈر اسٹریٹ پر پیر سے ہفتہ صبح 10 بجے سے شام 6 بجے تک کھلا رہتا ہے اور اتوار کو بند ہوتا ہے۔ ورکشاپ کی سروسز اپائنٹمنٹ کے ذریعے ملتی ہیں۔"},
    {"id": "workshop", "title": {"en": "Workshop services", "ur": "ورکشاپ سروسز"},
     "en": "Bike tune-up: $65, about 60 minutes. Ski boot fitting: $40, about 45 minutes. Book a time Monday to Saturday between 10:00 and 17:00.",
     "ur": "بائیک ٹیون اپ: 65 ڈالر، تقریباً 60 منٹ۔ اسکی بوٹ فٹنگ: 40 ڈالر، تقریباً 45 منٹ۔ پیر سے ہفتہ صبح 10 بجے سے شام 5 بجے کے درمیان وقت بک کریں۔"},
    {"id": "gift-cards", "title": {"en": "Gift cards", "ur": "گفٹ کارڈ"},
     "en": "Gift cards come in amounts from $25 to $500, never expire and can be used online or in the store.",
     "ur": "گفٹ کارڈ 25 سے 500 ڈالر تک کی رقم میں ملتے ہیں، کبھی ختم نہیں ہوتے اور آن لائن یا اسٹور میں استعمال ہو سکتے ہیں۔"},
    {"id": "payment", "title": {"en": "Payment methods", "ur": "ادائیگی کے طریقے"},
     "en": "We accept Visa, Mastercard, American Express, PayPal and gift cards. Orders over $100 can be paid in 4 interest-free instalments.",
     "ur": "ہم ویزا، ماسٹر کارڈ، امریکن ایکسپریس، پے پال اور گفٹ کارڈ قبول کرتے ہیں۔ 100 ڈالر سے زیادہ کے آرڈر کی ادائیگی 4 بلا سود قسطوں میں ہو سکتی ہے۔"},
]

PRODUCTS = {
    "RJ-100": ("Ridgeline Rain Jacket", False), "HB-200": ("Granite Peak Hiking Boots", False),
    "DP-300": ("Summit 30L Daypack", False), "TN-600": ("Basecamp 2-Person Tent", False),
    "SK-700": ("Merino Crew Socks", True), "WF-800": ("Cascade Water Filter", False),
    "DV-500": ("Alpine Down Vest", False),
}

SCHEMA = """
CREATE TABLE orders (id TEXT PRIMARY KEY, email TEXT, name TEXT, placed TEXT, status TEXT,
                     carrier TEXT, tracking TEXT, eta TEXT, delivered TEXT);
CREATE TABLE items (order_id TEXT, sku TEXT, name TEXT, size TEXT, qty INTEGER, price DOUBLE PRECISION, final_sale INTEGER);
CREATE TABLE returns (id TEXT PRIMARY KEY, order_id TEXT, item TEXT, reason TEXT, refund DOUBLE PRECISION, created TEXT);
CREATE TABLE refunds (id TEXT PRIMARY KEY, order_id TEXT, amount DOUBLE PRECISION, role TEXT, created TEXT);
CREATE TABLE tickets (id TEXT PRIMARY KEY, topic TEXT, details TEXT, email TEXT, order_id TEXT, created TEXT);
CREATE TABLE audit (ts TEXT, role TEXT, tool TEXT, args TEXT, allowed INTEGER, reason TEXT,
                    confirmed INTEGER, prev_hash TEXT, hash TEXT);
"""


def create_db(today: date | None = None, url: str | None = None) -> Database:
    """A fresh database with the demo data: SQLite in memory, or PostgreSQL when url is a postgresql:// URL.
    Dates are relative to today, as in the browser demo."""
    today = today or date.today()
    d = lambda n: (today + timedelta(days=n)).isoformat()  # noqa: E731
    db = Database(url)
    db.script(SCHEMA)
    orders = [
        ("SL-10482", "maya.chen@example.com", "Maya Chen", d(-5), "shipped", "UPS", "1Z84A9X60312345678", d(2), None, [("RJ-100", "L", 1, 129)]),
        ("SL-10477", "omar.farooq@example.com", "Omar Farooq", d(-17), "delivered", None, None, None, d(-12), [("HB-200", "10", 1, 159)]),
        ("SL-10391", "lena.ortiz@example.com", "Lena Ortiz", d(-52), "delivered", None, None, None, d(-46), [("TN-600", "One size", 1, 249)]),
        ("SL-10501", "sam.taylor@example.com", "Sam Taylor", d(-1), "processing", None, None, d(5), None, [("DP-300", "One size", 1, 89)]),
        ("SL-10455", "maya.chen@example.com", "Maya Chen", d(-9), "delivered", None, None, None, d(-6), [("SK-700", "M", 3, 19), ("WF-800", "One size", 1, 39)]),
        ("SL-10512", "priya.nair@example.com", "Priya Nair", d(-2), "cancelled", None, None, None, None, [("DV-500", "M", 1, 119)]),
    ]
    for oid, email, name, placed, status, carrier, tracking, eta, delivered, items in orders:
        db.execute("INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?)", (oid, email, name, placed, status, carrier, tracking, eta, delivered))
        for sku, size, qty, price in items:
            pname, final = PRODUCTS[sku]
            db.execute("INSERT INTO items VALUES (?,?,?,?,?,?,?)", (oid, sku, pname, size, qty, price, int(final)))
    db.commit()
    return db
