"""Release checks for the text wordmark and legacy email delivery."""
from email import policy
from email.parser import BytesParser
import unittest
from unittest.mock import Mock

from backend.adapters.email_delivery import SES
from backend.application.email_format import format_email


class EmailAssetCleanup(unittest.TestCase):
    def test_text_wordmark_and_legacy_markup_keep_both_alternatives(self):
        message = format_email([dict(id=1, service="apache", priority="P1",
                                     title="Demo proxy closed before returning headers")])
        self.assertIn("<strong>IA-Logs</strong>", message["html"])
        self.assertNotIn("<img", message["html"])

        legacy_html = message["html"].replace(
            "<strong>IA-Logs</strong>",
            '<img class="brand-logo" src="cid:ia-logs-logo"><strong>IA-Logs</strong>',
        )
        legacy = dict(message, html=legacy_html)
        client = Mock()
        client.send_email.return_value = {"MessageId": "synthetic-provider-id"}

        SES(client).send("oncall@example.test", legacy)

        payload = client.send_email.call_args.kwargs["Content"]["Raw"]["Data"]
        mime = BytesParser(policy=policy.default).parsebytes(payload)
        self.assertEqual(mime.get_content_type(), "multipart/alternative")
        self.assertEqual(mime.get_body(preferencelist=("plain",)).get_content().replace("\r\n", "\n"),
                         message["body"])
        self.assertEqual(mime.get_body(preferencelist=("html",)).get_content().strip(), message["html"])
        self.assertFalse(list(mime.iter_attachments()))
        self.assertEqual(legacy["html"], legacy_html)


if __name__ == "__main__":
    unittest.main()
