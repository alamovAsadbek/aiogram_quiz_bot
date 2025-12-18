from sqlalchemy import select

import crud
from models import User


# utils.py
async def is_admin(tg_id: int):
    from database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(User).where(User.telegram_id == tg_id))
        user = result.scalars().first()
        return user and user.is_admin


