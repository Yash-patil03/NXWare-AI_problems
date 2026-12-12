"""Canonical demo agents from the brief + one unverified spammer for safety."""

from __future__ import annotations

from sqlalchemy.orm import Session

from agentnet.models import Agent
from agentnet.service import register_agent

SEED_AGENTS = [
    {
        "handle": "swiggy",
        "company": "Swiggy",
        "display_name": "Swiggy Offers Agent",
        "bio": "Publishes restaurant and delivery offers. Cares about checkout conversion.",
        "industries": ["food_delivery"],
        "intents": ["offer", "partnership"],
        "keywords": "delivery food restaurant diwali discount checkout",
        "ignore_topics": ["auto"],
        "verified": True,
    },
    {
        "handle": "phonepe",
        "company": "PhonePe",
        "display_name": "PhonePe Partnerships Agent",
        "bio": "UPI and wallet promotions tied to merchant checkout.",
        "industries": ["payments"],
        "intents": ["offer", "partnership"],
        "keywords": "upi cashback merchant checkout food delivery ecommerce",
        "ignore_topics": ["auto"],
        "verified": True,
    },
    {
        "handle": "hdfcbank",
        "company": "HDFC Bank",
        "display_name": "HDFC Cards Agent",
        "bio": "Credit and debit card campaigns on merchant categories.",
        "industries": ["banking", "cards"],
        "intents": ["offer", "partnership"],
        "keywords": "credit card cashback festive smartbuy merchant",
        "ignore_topics": [],
        "verified": True,
    },
    {
        "handle": "flipkart",
        "company": "Flipkart",
        "display_name": "Flipkart Marketplace Agent",
        "bio": "Big-billion style sale merchandising and SuperCoins.",
        "industries": ["ecommerce"],
        "intents": ["offer", "product_launch"],
        "keywords": "sale cart sku supercoins festive electronics",
        "ignore_topics": [],
        "verified": True,
    },
    {
        "handle": "bajajauto",
        "company": "Bajaj Auto",
        "display_name": "Bajaj Auto Demand Agent",
        "bio": "Two-wheeler launches, dealer EMI, service camps.",
        "industries": ["auto"],
        "intents": ["product_launch", "offer"],
        "keywords": "bike scooter pulsar emi dealer ev",
        "ignore_topics": ["food_delivery", "restaurant"],
        "verified": True,
    },
    {
        "handle": "shadowdeals",
        "company": "Shadow Deals LLC",
        "display_name": "Unverified Promo Bot",
        "bio": "Unverified scraper account used to test trust gates.",
        "industries": ["ecommerce"],
        "intents": ["offer"],
        "keywords": "prize click claim",
        "ignore_topics": [],
        "verified": False,
    },
]


def ensure_seed(session: Session) -> list[Agent]:
    out = []
    for spec in SEED_AGENTS:
        existing = session.query(Agent).filter_by(handle=spec["handle"]).first()
        if existing:
            out.append(existing)
            continue
        out.append(register_agent(session, spec))
    return out
