import logging
from typing import Sequence
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.rule import Rule

logger = logging.getLogger(__name__)


def is_keyword_matched(keyword: str, text: str) -> bool:
    if not keyword or not text:
        return False
    return keyword.strip().lower() in text.lower()


async def find_matching_rules(session: AsyncSession, comment_text: str) -> Sequence[Rule]:
    if not comment_text:
        return []

    stmt = select(Rule)
    result = await session.execute(stmt)
    rules = result.scalars().all()

    matched = [rule for rule in rules if is_keyword_matched(rule.keyword, comment_text)]
    return matched
