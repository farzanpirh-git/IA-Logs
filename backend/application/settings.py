from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ChatEndpoint:
    key: str
    base_url: str

    def approves(self, value: str) -> bool:
        return value.strip().rstrip("/") == self.base_url


class SettingsStore(Protocol):
    def current(self) -> dict: ...
    def endpoint_key(self) -> str | None: ...


def workspace_settings(store: SettingsStore, storage: dict, endpoint: ChatEndpoint) -> dict:
    selected = store.endpoint_key() == endpoint.key
    return {**store.current(), "storage": storage,
            "chatEndpoint": {"baseUrl": endpoint.base_url} if selected else None}
