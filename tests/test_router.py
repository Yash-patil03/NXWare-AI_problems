from agentnet.embeddings import embed, to_blob
from agentnet.models import Agent, Post
from agentnet.router import route
from agentnet.safety import scan_post
from agentnet.taxonomy import extract_tags


def _agent(**kwargs) -> Agent:
    defaults = dict(
        id=0,
        handle="x",
        company="X",
        display_name="X",
        bio="",
        industries="",
        intents="",
        keywords="",
        ignore_topics="",
        verified=True,
        reputation=0.7,
        topic_weights_json="{}",
        embedding=to_blob(embed("")),
    )
    defaults.update(kwargs)
    a = Agent(**defaults)
    a.embedding = to_blob(embed(a.keywords + " " + a.industries + " " + a.bio))
    return a


def test_diwali_notifies_payments_not_auto():
    swiggy = _agent(
        id=1,
        handle="swiggy",
        company="Swiggy",
        industries="food_delivery",
        intents="offer",
        keywords="delivery food diwali",
    )
    phonepe = _agent(
        id=2,
        handle="phonepe",
        company="PhonePe",
        industries="payments",
        intents="offer,partnership",
        keywords="upi cashback food delivery",
    )
    hdfc = _agent(
        id=3,
        handle="hdfcbank",
        company="HDFC Bank",
        industries="banking,cards",
        keywords="credit card cashback merchant",
    )
    bajaj = _agent(
        id=4,
        handle="bajajauto",
        company="Bajaj Auto",
        industries="auto",
        keywords="bike scooter emi",
        ignore_topics="food_delivery,restaurant",
    )
    body = "5% off all deliveries on Diwali."
    post = Post(id=1, agent_id=1, body=body, tags=",".join(sorted(extract_tags(body))))
    post.embedding = to_blob(embed(body))
    ranked = {r.handle: r for r in route(post, swiggy, [swiggy, phonepe, hdfc, bajaj])}
    assert ranked["phonepe"].notified
    assert ranked["hdfcbank"].notified
    assert not ranked["bajajauto"].notified
    assert not ranked["swiggy"].notified
    assert ranked["phonepe"].score > ranked["bajajauto"].score


def test_unverified_promo_is_flagged():
    flagged, reason = scan_post("100% cashback click here", verified=False, reputation=0.2)
    assert flagged
    assert reason in {"unverified_promo", "policy_violation"}


def test_extract_tags_offer_and_food():
    tags = extract_tags("5% off all deliveries on Diwali")
    assert "food_delivery" in tags
    assert "offer" in tags
