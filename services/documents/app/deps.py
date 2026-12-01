from __future__ import annotations

import httpx

from common.db import Database
from common.http_client import InternalClient

from .config import get_settings
from .models import SCHEMA
from .queue import IndexQueue
from .storage import FileStorage

settings = get_settings()
db = Database(settings.database_url, SCHEMA)
get_session = db.session
storage = FileStorage(settings.files_root)
index_queue = IndexQueue(settings.rabbitmq_url, settings.index_queue)
ai_client = InternalClient(settings.ai_service_url, timeout=httpx.Timeout(120.0, connect=3.0))
