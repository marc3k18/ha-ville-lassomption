"""Copie locale des pages lues avec succès, pour démarrer et continuer sans Internet."""

from __future__ import annotations

import base64
from datetime import datetime
import json
from typing import Any
import zlib

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import CACHE_SAVE_DELAY, DOMAIN

STORAGE_VERSION = 1


def cache_key(method: str, url: str, params: dict[str, str] | None, data: dict[str, str] | None) -> str:
    """Clé d'une requête : méthode, adresse et paramètres."""
    return json.dumps([method, url, params or {}, data or {}], sort_keys=True, ensure_ascii=False)


class ResponseCache:
    """Les dernières réponses réussies, gardées compressées dans .storage."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Prépare la copie locale d'une entrée."""
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}.cache")
        self._pages: dict[str, dict[str, str]] = {}
        self._notes: dict[str, Any] = {}

    async def async_load(self) -> None:
        """Charge la copie gardée sur le disque. Une copie illisible est ignorée."""
        stored = await self._store.async_load()
        pages = stored.get("pages") if isinstance(stored, dict) else None
        self._pages = pages if isinstance(pages, dict) else {}
        notes = stored.get("notes") if isinstance(stored, dict) else None
        self._notes = notes if isinstance(notes, dict) else {}

    def get(self, key: str) -> tuple[str, datetime] | None:
        """La réponse gardée et son heure, ou None."""
        page = self._pages.get(key)
        if not page:
            return None
        try:
            body = zlib.decompress(base64.b64decode(page["body"])).decode("utf-8")
            saved = dt_util.parse_datetime(page["at"])
        except KeyError, TypeError, ValueError, zlib.error:
            return None
        if saved is None:
            return None
        return body, saved

    def put(self, key: str, body: str) -> None:
        """Garde une réponse réussie. L'écriture sur le disque est regroupée."""
        self._pages[key] = {
            "at": dt_util.utcnow().isoformat(),
            "body": base64.b64encode(zlib.compress(body.encode("utf-8"))).decode("ascii"),
        }
        self._store.async_delay_save(self._data, CACHE_SAVE_DELAY)

    def recall(self, name: str) -> Any:
        """Une note gardée d'un démarrage à l'autre (alertes déjà vues, etc.), ou None."""
        return self._notes.get(name)

    def remember(self, name: str, value: Any) -> None:
        """Garde une note. Rien n'est écrit sur le disque si elle n'a pas changé."""
        if self._notes.get(name) != value:
            self._notes[name] = value
            self._store.async_delay_save(self._data, CACHE_SAVE_DELAY)

    async def async_save(self) -> None:
        """Écrit tout de suite, avant un rechargement."""
        await self._store.async_save(self._data())

    def _data(self) -> dict[str, Any]:
        return {"pages": self._pages, "notes": self._notes}

    async def async_remove(self) -> None:
        """Efface la copie (entrée supprimée)."""
        self._pages = {}
        self._notes = {}
        await self._store.async_remove()
