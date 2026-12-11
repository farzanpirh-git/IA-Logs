import json
import re
from email.message import EmailMessage
from email.policy import SMTP

from backend.adapters.email_payload import prepare

from backend.adapters.database import transaction


class SQLiteDelivery:
    def __init__(self, db):
        self.db = db

    def validate(self, identifier, address):
        settings = self.db.execute("SELECT ses_region,ses_sender FROM app_settings WHERE id=1").fetchone()
        if settings["ses_region"] != "us-east-1" or settings["ses_sender"] != address:
            raise ValueError("Smoke test requires the authorized sender in us-east-1")
        row = self.db.execute("SELECT * FROM alert_emails WHERE id=?", (identifier,)).fetchone()
        if row is None or json.loads(row["recipient_snapshot_json"]) != [address]:
            raise ValueError("Select a digest with the authorized address as its sole recipient")
        if row["status"] != "pending" or row["attempt_count"] != 0:
            raise ValueError("Digest already attempted; do not resend this smoke test")

    def reserve(self, identifier, address):
        self.validate(identifier,address)
        message = prepare(self.db,identifier)
        with transaction(self.db, write=True):
            self.validate(identifier,address)
            self.db.execute("""UPDATE alert_emails SET status='failed',attempt_count=1,
                next_attempt_at=?,last_error='SES smoke attempt reserved; reconcile before any retry' WHERE id=?""",
                (2**62, identifier))
        return message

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
        if message.get('html'):
            mime = EmailMessage(policy=SMTP)
            mime['Subject'] = message['subject']
            mime['From'] = address
            mime['To'] = address
            mime.set_content(message['body'])
            # Old outbox records can still reference the retired inline image.
            html = re.sub(r"""<img\b[^>]*\bsrc=["']cid:ia-logs-logo["'][^>]*>""", '', message['html'], flags=re.I)
            mime.add_alternative(html,subtype='html')
            content = dict(Raw=dict(Data=mime.as_bytes()))
        else:
            content = dict(Simple=dict(Subject=dict(Data=message["subject"], Charset="UTF-8"),
                Body=dict(Text=dict(Data=message["body"], Charset="UTF-8"))))
        response = self.client.send_email(FromEmailAddress=address,Destination=dict(ToAddresses=[address]),Content=content)
        return response["MessageId"]
