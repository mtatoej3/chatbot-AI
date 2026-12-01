from __future__ import annotations

import httpx

from common.db import Database
from common.http_client import InternalClient

from .config import get_settings
from .models import SCHEMA

settings = get_settings()
db = Database(settings.database_url, SCHEMA)
get_session = db.session
AI_TIMEOUT = httpx.Timeout(connect=3.0, read=300.0, write=30.0, pool=10.0)
ai_client = InternalClient(settings.ai_service_url, timeout=AI_TIMEOUT)
documents_client = InternalClient(settings.document_service_url, timeout=httpx.Timeout(15.0, connect=3.0))
