import json

from backend.adapters.database import transaction


class SQLiteDelivery:
    def __init__(self, db):
        self.db = db

    def reserve(self, identifier, address):
        with transaction(self.db, write=True):
            settings = self.db.execute("SELECT ses_region,ses_sender FROM app_settings WHERE id=1").fetchone()
            if settings["ses_region"] != "us-east-1" or settings["ses_sender"] != address:
                raise ValueError("Smoke test requires the authorized sender in us-east-1")
            row = self.db.execute("SELECT * FROM alert_emails WHERE id=?", (identifier,)).fetchone()
            if row is None or json.loads(row["recipient_snapshot_json"]) != [address]:
                raise ValueError("Select a digest with the authorized address as its sole recipient")
            if row["status"] != "pending" or row["attempt_count"] != 0:
                raise ValueError("Digest already attempted; do not resend this smoke test")
            self.db.execute("""UPDATE alert_emails SET status='failed',attempt_count=1,
                next_attempt_at=?,last_error='SES smoke attempt reserved; reconcile before any retry' WHERE id=?""",
                (2**62, identifier))
            return dict(subject=row["subject"], body=row["body"])

    def sent(self, identifier, provider_id):
        with transaction(self.db, write=True):
            self.db.execute("""UPDATE alert_emails SET status='sent',provider_message_id=?,
                sent_at=unixepoch(),last_error=NULL WHERE id=?""", (provider_id, identifier))

    def failed(self, identifier, error):
        with transaction(self.db, write=True):
            self.db.execute("UPDATE alert_emails SET last_error=? WHERE id=?",
                            ("SES smoke failed/uncertain; no automatic retry: " + error, identifier))


class SES:
    def __init__(self, client):
        self.client = client

    def send(self, address, message):
        response = self.client.send_email(
            FromEmailAddress=address, Destination=dict(ToAddresses=[address]),
            Content=dict(Simple=dict(Subject=dict(Data=message["subject"], Charset="UTF-8"),
                Body=dict(Text=dict(Data=message["body"], Charset="UTF-8")))))
        return response["MessageId"]
