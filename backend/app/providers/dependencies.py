from functools import lru_cache

from app.config import get_settings
from app.providers.router import ProviderRouter


@lru_cache
def get_provider_router() -> ProviderRouter:
    return ProviderRouter(get_settings())
