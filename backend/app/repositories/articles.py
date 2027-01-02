"""Knowledge base articles. Searching them is the job of `rag/`."""

from sqlalchemy import select

from app.models.entities import SupportArticle
from app.repositories.base import Repository
from app.schemas.common import Category


class ArticleRepository(Repository):
    async def get(self, article_id: str) -> SupportArticle | None:
        return await self.session.get(SupportArticle, article_id)

    async def list(
        self, *, category: Category | None = None, limit: int = 50, offset: int = 0
    ) -> tuple[list[SupportArticle], int]:
        """In title order."""
        query = select(SupportArticle).order_by(SupportArticle.title, SupportArticle.id)
        if category is not None:
            query = query.where(SupportArticle.category == category)
        return await self._page(query, limit, offset)
