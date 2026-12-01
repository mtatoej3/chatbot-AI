from common.db import Database

from .config import get_settings
from .models import SCHEMA

db = Database(get_settings().database_url, SCHEMA)
get_session = db.session
