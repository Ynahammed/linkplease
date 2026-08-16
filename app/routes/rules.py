from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_db
from app.models.rule import Rule
from app.schemas.rule import RuleCreate, RuleResponse

router = APIRouter(tags=["Rules"])


@router.post("/rules", status_code=status.HTTP_201_CREATED, response_model=RuleResponse)
async def create_rule(payload: RuleCreate, db: AsyncSession = Depends(get_db)):
    if not payload.keyword.strip() or not payload.dm_message.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Keyword and dm_message cannot be empty"
        )

    rule = Rule(
        keyword=payload.keyword.strip(),
        dm_message=payload.dm_message.strip(),
    )
    db.add(rule)
    await db.commit()
    await db.refresh(rule)

    return RuleResponse(
        rule_id=rule.id,
        keyword=rule.keyword,
        dm_message=rule.dm_message,
    )
