"""`make seed`: load the demo data into the database in DATABASE_URL, if it is empty."""

import asyncio

from app.core.database import close_database, create_tables
from app.services.seed_service import load_demo_data


async def main() -> None:
    try:
        await create_tables()
        loaded = await load_demo_data()
    finally:
        await close_database()
    print("Demo data loaded." if loaded else "Nothing changed: the database already has data.")


if __name__ == "__main__":
    asyncio.run(main())
