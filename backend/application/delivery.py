from typing import Protocol


class DeliveryStore(Protocol):
    def reserve(self, identifier: int, address: str) -> dict: ...
    def sent(self, identifier: int, provider_id: str) -> None: ...
    def failed(self, identifier: int, error: str) -> None: ...


class EmailSender(Protocol):
    def send(self, address: str, message: dict) -> str: ...


def smoke_delivery(store: DeliveryStore, sender: EmailSender, identifier: int, address: str):
    message = store.reserve(identifier, address)
    try:
        provider_id = sender.send(address, message)
    except Exception as error:
        store.failed(identifier, str(error))
        raise
    store.sent(identifier, provider_id)
    return dict(digest_id=identifier, status="sent", provider_message_id=provider_id)
