from ..logging import LOGGER
from .localdb import DB_FILE, AsyncIOMotorClient

_mongo_async_ = AsyncIOMotorClient()
mongodb = _mongo_async_.Anon
LOGGER(__name__).info(f"Local database ready: {DB_FILE}")
