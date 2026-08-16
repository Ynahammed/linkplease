import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.rule_engine import find_matching_rules, is_keyword_matched
from app.models.rule import Rule


@pytest.mark.asyncio
async def test_create_rule(client: AsyncClient):
    payload = {
        "keyword": "PRICE",
        "dm_message": "Here's the price list: http://example.com/prices",
    }
    response = await client.post("/rules", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert "rule_id" in data
    assert data["keyword"] == "PRICE"
    assert data["dm_message"] == "Here's the price list: http://example.com/prices"


@pytest.mark.asyncio
async def test_case_insensitive_keyword_matching():
    keyword = "PRICE"
    test_cases = [
        "PRICE",
        "price",
        "Price please",
        "Can I get the price?",
        "what is the PrIcE of this?",
    ]
    for text in test_cases:
        assert is_keyword_matched(keyword, text) is True, f"Failed for text: {text}"


@pytest.mark.asyncio
async def test_keyword_matching_anywhere_in_text(db_session: AsyncSession):
    rule = Rule(id="rule_1", keyword="DISCOUNT", dm_message="Here is 20% off!")
    db_session.add(rule)
    await db_session.commit()

    matching_texts = [
        "Is there any discount available?",
        "DISCOUNT CODE PLEASE",
        "Hey! Can you send me the discount details?",
    ]
    for text in matching_texts:
        matches = await find_matching_rules(db_session, text)
        assert len(matches) == 1
        assert matches[0].id == "rule_1"

    non_matching = await find_matching_rules(db_session, "Awesome photo!")
    assert len(non_matching) == 0
