# Persistence and integrations

Implement application-owned ports. Keep SQLite mappings and migrations, LogAn/Parquet decoding, ONNX inference, chat HTTP, digest delivery and storage lifecycle operations independently replaceable. Select local or cloud adapters at startup.

Before adding an adapter, capture its external input/output shape, invalid data and failure behavior. Verify SQLite using a temporary real database. Compare local and cloud adapter contracts with fakes or captured fixtures. Use DB-01 through DB-02, LOGAN-01, SCORE-01, CHAT-01, DELIVERY-01 and STORAGE-01 as applicable.
