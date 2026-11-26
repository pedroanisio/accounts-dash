"""Services the person adds to the built-in list."""
from __future__ import annotations

from ..domain.errors import NotFound
from ..domain.models import Registry, Service
from ..domain.registry import new_id
from ..domain.validation import clean_service
from ..ports import RegistryStore


def _find(data: Registry, service_id: str) -> Service:
    service = next((s for s in data["services"] if s["id"] == service_id), None)
    if service is None:
        raise NotFound("That service no longer exists.")
    return service


def add_service(store: RegistryStore, raw: dict) -> Service:
    with store.transaction() as data:
        name, url = clean_service(raw, data)
        service: Service = {"id": new_id(), "name": name, "url": url}
        data["services"].append(service)
    return service


def update_service(store: RegistryStore, service_id: str, raw: dict) -> Service:
    with store.transaction() as data:
        service = _find(data, service_id)
        name, url = clean_service(raw, data, skip_id=service["id"])
        # Accounts follow the rename, and the new URL if they still had the old one.
        for acc in data["accounts"]:
            if acc["service"].lower() == service["name"].lower():
                acc["service"] = name
                if acc["url"] == service["url"]:
                    acc["url"] = url
        service.update(name=name, url=url)
        return service


def delete_service(store: RegistryStore, service_id: str) -> None:
    """Accounts keep the service name they have."""
    with store.transaction() as data:
        data["services"].remove(_find(data, service_id))
