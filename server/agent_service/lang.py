"""Language handling: English, Urdu in Urdu script, and Roman Urdu (Urdu written in Latin letters).

Replies follow the customer's language: Urdu script gets Urdu, English and Roman Urdu get English
(the help articles exist in English and Urdu)."""
from __future__ import annotations

import re

URDU_CHARS = re.compile(r"[\u0600-\u06FF]")
ROMAN_URDU = {"kahan", "kahaan", "hai", "hain", "mera", "meri", "mere", "mujhe", "kya", "kitne", "kitna", "kab", "wapas",
              "wapis", "wapsi", "shikayat", "chahiye", "chahta", "chahti", "karna", "karein", "karo", "haan", "nahi", "nahin",
              "paisay", "paise", "kyun", "aur", "kaise", "kesay", "batao", "bataen", "insaan", "banday", "banda"}

YES = re.compile(r"^\s*(yes|yeah|yep|yup|sure|ok|okay|confirm(ed)?|go ahead|please do|do it|correct|that's right|"
                 r"haan|han|ji|jee|ji haan|theek hai|thik hai|kar dein|kardo|kar do|"
                 r"ہاں|جی|جی ہاں|ٹھیک ہے|کر دیں|بالکل)\b[\s.!,]*$", re.I)
NO = re.compile(r"^\s*(no|nope|cancel|stop|don't|do not|nahi|nahin|mat karo|نہیں|منسوخ|مت کریں)\b", re.I)


def detect(text: str) -> str:
    """'ur' for Urdu script, 'ur-Latn' for Roman Urdu, otherwise 'en'."""
    if URDU_CHARS.search(text):
        return "ur"
    words = set(re.findall(r"[a-z]+", text.lower()))
    return "ur-Latn" if len(words & ROMAN_URDU) >= 2 else "en"


def reply_lang(lang: str) -> str:
    return "ur" if lang == "ur" else "en"


def is_yes(text: str) -> bool:
    return bool(YES.match(text.strip()))


def is_no(text: str) -> bool:
    return bool(NO.match(text.strip()))


STATUS = {"en": {"shipped": "shipped", "delivered": "delivered", "processing": "being prepared", "cancelled": "cancelled"},
          "ur": {"shipped": "روانہ ہو چکا ہے", "delivered": "پہنچ چکا ہے", "processing": "تیار ہو رہا ہے", "cancelled": "منسوخ ہو چکا ہے"}}

T = {
    "en": {
        "greeting": "Hi! I'm the Summit Lark Outfitters assistant. I can answer questions about shipping, returns and warranty, look up an order, start a return or open a ticket.",
        "dont_know": "I don't have that information in our help articles, so I won't guess. I can pass you to a person on our team if you like.",
        "ask_order": "Please send your order number (like SL-10482) and the email on the order.",
        "ask_email": "Please send the email address on the order, so I can check it is yours.",
        "no_match": "I couldn't find an order with that number and email. Please check both and try again.",
        "order_shipped": "Order {id} has shipped with {carrier} (tracking {tracking}) and should arrive by {eta}. Items: {items}.",
        "order_delivered": "Order {id} was delivered on {delivered}. Items: {items}.",
        "order_processing": "Order {id} is being prepared and should arrive by {eta}. Items: {items}.",
        "order_cancelled": "Order {id} was cancelled. Items: {items}.",
        "return_summary": "To confirm: return {item} from order {id} because \"{reason}\", refund ${refund:.2f} to the original payment method. Shall I go ahead? (yes or no)",
        "return_done": "Done. Return {rid} is open for {item}; a prepaid label is on its way to {email}, and ${refund:.2f} will be refunded within 5 business days of us receiving it.",
        "return_refused": "I can't start that return: {why}.",
        "ticket_summary": "To confirm: open a ticket about \"{topic}\" for {email}{order}. Shall I go ahead? (yes or no)",
        "ticket_done": "Done. Ticket {tid} is open and the team will reply to {email} within one business day.",
        "refund_summary": "To confirm: refund ${amount:.2f} on order {id}. Shall I go ahead? (yes or no)",
        "refund_done": "Done. Refund {fid} of ${amount:.2f} on order {id} is issued.",
        "refund_refused": "I can't issue that refund: {why}.",
        "denied": "Sorry, I can't do that: {why}.",
        "cancelled": "No problem, I haven't changed anything.",
        "handoff": "I'm passing you to a person on our team now; they will reply here shortly.",
        "blocked": "I can't help with that request. I can answer questions about our store or help with your own orders.",
        "sources": "Sources",
        "ask_amount": "How much should I refund on order {id}? Please send the amount in dollars.",
        "ask_item": "Which item would you like to return: {options}?",
        "orders_list": "All orders: {rows}.",
        "nothing_pending": "There is nothing waiting for a yes or no right now. How can I help?",
        "need_yes": "I need to show you a summary and get your yes before I do that.",
    },
    "ur": {
        "greeting": "السلام علیکم! میں سمٹ لارک آؤٹ فٹرز کا اسسٹنٹ ہوں۔ میں شپنگ، واپسی اور وارنٹی کے سوالوں کے جواب دے سکتا ہوں، آرڈر دیکھ سکتا ہوں، واپسی شروع کر سکتا ہوں یا ٹکٹ کھول سکتا ہوں۔",
        "dont_know": "یہ معلومات ہمارے ہیلپ آرٹیکلز میں نہیں ہے، اس لیے میں اندازہ نہیں لگاؤں گا۔ اگر آپ چاہیں تو میں آپ کو ہماری ٹیم کے کسی فرد سے ملا سکتا ہوں۔",
        "ask_order": "براہ کرم اپنا آرڈر نمبر (جیسے SL-10482) اور آرڈر والی ای میل بھیجیں۔",
        "ask_email": "براہ کرم آرڈر والی ای میل بھیجیں تاکہ میں تصدیق کر سکوں کہ یہ آرڈر آپ کا ہے۔",
        "no_match": "اس نمبر اور ای میل کے ساتھ کوئی آرڈر نہیں ملا۔ براہ کرم دونوں چیک کر کے دوبارہ بھیجیں۔",
        "order_shipped": "آرڈر {id} {carrier} کے ذریعے روانہ ہو چکا ہے (ٹریکنگ {tracking}) اور {eta} تک پہنچ جانا چاہیے۔ اشیاء: {items}۔",
        "order_delivered": "آرڈر {id} {delivered} کو پہنچ چکا ہے۔ اشیاء: {items}۔",
        "order_processing": "آرڈر {id} تیار ہو رہا ہے اور {eta} تک پہنچ جانا چاہیے۔ اشیاء: {items}۔",
        "order_cancelled": "آرڈر {id} منسوخ ہو چکا ہے۔ اشیاء: {items}۔",
        "return_summary": "تصدیق کر دیں: آرڈر {id} سے {item} کی واپسی، وجہ \"{reason}\"، اور {refund:.2f} ڈالر اسی ادائیگی کے طریقے پر واپس۔ کیا میں آگے بڑھوں؟ (ہاں یا نہیں)",
        "return_done": "ہو گیا۔ {item} کے لیے واپسی {rid} کھل گئی ہے؛ پری پیڈ لیبل {email} پر بھیجا جا رہا ہے، اور چیز ملنے کے 5 کاروباری دنوں میں {refund:.2f} ڈالر واپس ہو جائیں گے۔",
        "return_refused": "میں یہ واپسی شروع نہیں کر سکتا: {why}۔",
        "ticket_summary": "تصدیق کر دیں: \"{topic}\" کے بارے میں {email} کے لیے ٹکٹ{order}۔ کیا میں آگے بڑھوں؟ (ہاں یا نہیں)",
        "ticket_done": "ہو گیا۔ ٹکٹ {tid} کھل گیا ہے اور ٹیم ایک کاروباری دن میں {email} پر جواب دے گی۔",
        "refund_summary": "تصدیق کر دیں: آرڈر {id} پر {amount:.2f} ڈالر کی واپسی۔ کیا میں آگے بڑھوں؟ (ہاں یا نہیں)",
        "refund_done": "ہو گیا۔ آرڈر {id} پر {amount:.2f} ڈالر کی واپسی {fid} جاری ہو گئی ہے۔",
        "refund_refused": "میں یہ رقم واپس نہیں کر سکتا: {why}۔",
        "denied": "معذرت، میں یہ نہیں کر سکتا: {why}۔",
        "cancelled": "کوئی بات نہیں، میں نے کچھ تبدیل نہیں کیا۔",
        "handoff": "میں آپ کو ابھی ہماری ٹیم کے ایک فرد کے پاس بھیج رہا ہوں؛ وہ جلد یہیں جواب دیں گے۔",
        "blocked": "میں اس درخواست میں مدد نہیں کر سکتا۔ میں ہمارے اسٹور کے بارے میں سوالوں کے جواب دے سکتا ہوں یا آپ کے اپنے آرڈرز میں مدد کر سکتا ہوں۔",
        "sources": "ذرائع",
        "ask_amount": "آرڈر {id} پر کتنی رقم واپس کروں؟ براہ کرم رقم ڈالر میں بھیجیں۔",
        "ask_item": "آپ کون سی چیز واپس کرنا چاہتے ہیں: {options}؟",
        "orders_list": "تمام آرڈرز: {rows}۔",
        "nothing_pending": "اس وقت کوئی ایسی بات زیر التوا نہیں جس کے لیے ہاں یا نہیں چاہیے۔ میں آپ کی کیا مدد کر سکتا ہوں؟",
        "need_yes": "یہ کرنے سے پہلے مجھے آپ کو خلاصہ دکھانا ہے اور آپ کی ہاں چاہیے۔",
    },
}

WHY = {
    "en": {"not_delivered": "the order has not been delivered yet", "too_late": "it is more than 30 days since delivery",
           "final_sale": "final-sale items cannot be returned", "already_returned": "a return is already open for this item",
           "no_item": "that item is not in this order", "role": "your account is not allowed to do this",
           "limit": "the amount is above your refund limit; a manager must approve it",
           "too_much": "the amount is more than the order total", "cancelled": "the order was cancelled"},
    "ur": {"not_delivered": "آرڈر ابھی پہنچا نہیں", "too_late": "ڈیلیوری کو 30 دن سے زیادہ ہو چکے ہیں",
           "final_sale": "فائنل سیل والی اشیاء واپس نہیں ہو سکتیں", "already_returned": "اس چیز کی واپسی پہلے سے کھلی ہے",
           "no_item": "یہ چیز اس آرڈر میں نہیں", "role": "آپ کے اکاؤنٹ کو اس کی اجازت نہیں",
           "limit": "یہ رقم آپ کی حد سے زیادہ ہے؛ اس کی منظوری مینیجر دے گا",
           "too_much": "رقم آرڈر کی کل قیمت سے زیادہ ہے", "cancelled": "آرڈر منسوخ ہو چکا ہے"},
}


def t(key: str, lang: str, **kw) -> str:
    return T[reply_lang(lang)][key].format(**kw)


def why(code: str, lang: str) -> str:
    return WHY[reply_lang(lang)].get(code, code)
