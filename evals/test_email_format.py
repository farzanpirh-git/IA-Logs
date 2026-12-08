import unittest
from unittest.mock import Mock

from backend.adapters.email_delivery import SES
from backend.application.email_format import format_email
from evals.email_previews import capture_preview, PATTERNS


class EmailFormat(unittest.TestCase):
    def incident(self,**overrides):
        return dict(dict(id=7,title=PATTERNS[1],priority='P2',cluster='eks-log-test',namespace='log-generators',
            service='apache',opened_at=1796040860,last_seen_at=1796113609),**overrides)

    def test_single_facts_and_missing_fields(self):
        result=format_email([self.incident()])
        self.assertEqual(result['subject'],'[IA-Logs][P2] eks-log-test/log-generators/apache — AH01102 upstream read error')
        self.assertIn('Apache reported an error while reading the upstream response status line from orders.example.test.',result['body'])
        self.assertIn('First observed: 2026-11-30 12:14:20 UTC',result['body'])
        self.assertIn('Last observed: 2026-12-01 08:26:49 UTC',result['body'])
        missing=format_email([self.incident(priority=None,namespace=None,opened_at=None)])
        self.assertNotIn('Priority:',missing['body']);self.assertNotIn('Namespace:',missing['body']);self.assertNotIn('First observed:',missing['body'])
        self.assertNotIn('None',missing['subject'])
        self.assertNotIn('Open incident:',missing['body'])

    def test_multi_scopes(self):
        items=[self.incident(id=i) for i in range(1,4)]
        self.assertEqual(format_email(items)['subject'],'[IA-Logs] 3 incidents — eks-log-test/log-generators/apache')
        items=[self.incident(id=i,cluster='a' if i<3 else 'b') for i in range(5)]
        self.assertEqual(format_email(items)['subject'],'[IA-Logs] 5 incidents across 2 clusters and 1 service — highest priority P2')
        self.assertEqual(format_email([self.incident(),self.incident(id=8,service='nginx')])['subject'],
                         '[IA-Logs] 2 incidents across 2 services — highest priority P2')

    def test_optional_url_header_safety_and_untrusted_request(self):
        result=format_email([self.incident(cluster='prod\r\nBcc: other@example.test')],'http://127.0.0.1:3100/')
        self.assertNotIn('\n',result['subject']);self.assertNotIn('\r',result['subject'])
        self.assertIn('Open incident: http://127.0.0.1:3100/chat?issue=7',result['body'])
        for invalid in ('javascript:alert(1)','http://[','https://host:bad','https://example.test/\nBcc:'):
            self.assertNotIn('Open incident:',format_email([self.incident()],invalid)['body'])
        literal=format_email([self.incident(service='nginx',title='GET /search?q=AH01102: error reading status line HTTP 200')])
        self.assertNotIn('reported an error while reading',literal['body'])
        with self.assertRaises(ValueError):
            format_email([])

    def test_normal_flow_capture_and_identical_ses_payload(self):
        for count in (1,3):
            message=capture_preview(count)
            self.assertEqual(message['body'].count('Incident ID:'),count)
            self.assertNotIn('{"incidents"',message['body'])
            self.assertEqual(message['recipients'],['ops@example.test'])
            client=Mock();client.send_email.return_value={'MessageId':'recording-only'}
            SES(client).send('ops@example.test',message)
            from email import policy
            from email.parser import BytesParser
            mime=BytesParser(policy=policy.default).parsebytes(client.send_email.call_args.kwargs['Content']['Raw']['Data'])
            self.assertEqual(str(mime['Subject']),message['subject'])
            self.assertEqual(mime.get_body(preferencelist=('plain',)).get_content().replace('\r\n','\n'),message['body'])
            self.assertEqual(mime.get_body(preferencelist=('html',)).get_content().strip(),message['html'])
            self.assertFalse(list(mime.iter_attachments()))
