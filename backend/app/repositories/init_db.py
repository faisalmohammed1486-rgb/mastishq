"""Database initialization and idempotent reference-data seeding utilities."""

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.models import Base, MemoryCategory
from app.repositories.database import create_db_engine, create_session_factory

DEFAULT_MEMORY_CATEGORIES: tuple[tuple[str, str, str], ...] = (
    ("family", "Family", "Stories, gatherings, and relationships with family members."),
    ("childhood", "Childhood", "Early life memories, hometown moments, and growing up."),
    ("education", "Education", "School, college, teachers, and learning milestones."),
    ("friends", "Friends", "Close friendships, social circles, and shared experiences."),
    ("travel", "Travel", "Trips, vacations, favorite places, and journeys."),
    ("achievements", "Achievements", "Career highlights, awards, hobbies, and proud moments."),
    ("daily_life", "Daily Life", "Familiar routines, favorite meals, objects, and home life."),
)


def seed_memory_categories(db: Session) -> list[MemoryCategory]:
    """Ensure all standard memory categories exist in the database."""
    existing_by_slug = {
        cat.slug: cat for cat in db.scalars(select(MemoryCategory)).all()
    }
    created: list[MemoryCategory] = []

    for slug, name, description in DEFAULT_MEMORY_CATEGORIES:
        if slug not in existing_by_slug:
            category = MemoryCategory(
                slug=slug,
                name=name,
                description=description,
                is_system=True,
            )
            db.add(category)
            created.append(category)

    if created:
        db.commit()
        for category in created:
            db.refresh(category)

    return list(db.scalars(select(MemoryCategory).order_by(MemoryCategory.name)).all())


def init_database(engine: Engine, session_factory: sessionmaker[Session]) -> None:
    """Create tables if missing and seed required reference categories."""
    Base.metadata.create_all(bind=engine)
    with session_factory() as db:
        seed_memory_categories(db)


def main() -> None:
    """CLI entrypoint for initializing the configured database."""
    settings = get_settings()
    engine = create_db_engine(settings)
    session_factory = create_session_factory(engine)
    init_database(engine, session_factory)


if __name__ == "__main__":
    main()
