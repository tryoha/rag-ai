from sqlalchemy.orm import Session

from app.models.search import SearchQuery, SearchResult


class SearchRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_search_query(self, query_text: str, source: str, status: str = "completed") -> SearchQuery:
        item = SearchQuery(query_text=query_text, source=source, status=status)
        self.db.add(item)
        self.db.flush()
        return item

    def create_search_result(
        self,
        *,
        search_query_id: int,
        url_id: int,
        title: str | None,
        snippet: str | None,
        position: int,
    ) -> SearchResult:
        item = SearchResult(
            search_query_id=search_query_id,
            url_id=url_id,
            title=title,
            snippet=snippet,
            position=position,
        )
        self.db.add(item)
        self.db.flush()
        return item
