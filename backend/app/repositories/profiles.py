"""Console users."""

from sqlalchemy import select

from app.models.entities import Profile
from app.repositories.base import Repository


class ProfileRepository(Repository):
    async def get(self, profile_id: str) -> Profile | None:
        return await self.session.get(Profile, profile_id)

    async def get_by_email(self, email: str) -> Profile | None:
        return await self.session.scalar(select(Profile).where(Profile.email == email))
