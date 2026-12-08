"""EMAIL-LAYOUT: reference layout with recorded scope and safe advisory actions."""
from html import unescape
import re
import unittest
from urllib.parse import parse_qs,urlsplit

from backend.application.email_diagnostics import candidates
from backend.application.email_format import format_email, incident_links
from evals.email_previews import capture_preview, PATTERNS


class EmailLayout(unittest.TestCase):
    def incident(self,**overrides):
        return dict(dict(id=9,group_id=2,title=PATTERNS[1],priority='P1',service='apache',
            cluster='eks-log-test',namespace='log-generators',pod='reporting-proxy-1',container='apache',
            opened_at=1796040860,last_seen_at=1796113609,window_start=1796040564,window_end=1796040864,matching_events=5),**overrides)

    def test_subjects_stay_the_same_as_previously_approved(self):
        # These are the subject formats already reviewed before this layout change.
        self.assertEqual(format_email([self.incident(id=n) for n in (1,2,3)])['subject'],
                         '[IA-Logs] 3 incidents — eks-log-test/log-generators/apache')
        self.assertEqual(format_email([self.incident()])['subject'],
                         '[IA-Logs][P1] eks-log-test/log-generators/apache — AH01102 upstream read error')

    def test_one_header_and_stored_provisional_badges(self):
        single=format_email([self.incident(priority='P4',provisional=True)])['html']
        self.assertIn('P4 · Low · Provisional',single)
        self.assertIn('border-top:5px solid #465e79',single)
        multi=format_email([self.incident(priority='P4',provisional=True),self.incident(id=10)])['html']
        self.assertEqual(multi.count("<strong>IA-Logs</strong>"),1)
        self.assertEqual(multi.count('>Incident Alert</span>'),1)
        self.assertEqual(multi.count('data-section="incident"'),2)
        self.assertIn('Highest priority',multi)
        self.assertIn('border-top:5px solid #b5122c',multi)

    def test_only_recorded_window_count_no_screenshot_or_global_metrics(self):
        message=format_email([self.incident(raw_logs_scanned=148420,compression_percent=99.9,baseline=18,affected_replicas=4,total_replicas=6)])
        self.assertIn('MATCHING EVENTS · 5 min ALERT WINDOW',message['html'])
        self.assertIn('Matching events in alert window: 5',message['body'])
        for unsupported in ('148420','148,420','99.9','18x','Affected Pods','replicas','RAW LOGS SCANNED','COMPRESSED TEMPLATES'):
            self.assertNotIn(unsupported,message['html'])
        self.assertIn('width:100%;padding:14px',message['html'])  # lone tile fills row
        for values in (dict(matching_events=None),dict(window_start=None),dict(window_end=None),dict(matching_events=-1)):
            self.assertNotIn('data-section="metrics"',format_email([self.incident(**values)])['html'])

    def test_source_template_and_existing_authenticated_action_routes(self):
        message=format_email([self.incident()],'https://logs.example.test/workspace')
        self.assertIn('Reporting service: apache',message['body'])
        self.assertIn('Upstream dependency: orders.example.test',message['body'])
        self.assertIn('Template ID: 2',message['body'])
        self.assertIn('background:#10182d;color:#edf4ff',message['html'])
        self.assertIn('white-space:pre-wrap',message['html'])
        self.assertIn('Open incident in IA-Logs',message['html']);self.assertIn('Ask AI Copilot',message['html'])
        primary,chat=incident_links('https://logs.example.test/workspace',self.incident())
        query=parse_qs(urlsplit(primary).query)
        self.assertEqual(query['pattern'],['2']);self.assertEqual(query['cluster'],['eks-log-test'])
        self.assertEqual(query['from'],['2026-11-30T12:14']);self.assertEqual(query['to'],['2026-12-01T08:27'])
        self.assertEqual(chat,'https://logs.example.test/workspace/chat?issue=9')
        self.assertNotIn('Ask AI Copilot',format_email([self.incident(group_id=None)],'https://logs.example.test')['html'])
        self.assertNotIn('Ask AI Copilot',format_email([self.incident()])['html'])
        unrelated=format_email([self.incident(title='GET /?request=AH01102: error reading status line from remote server invented.test HTTP 200')])
        self.assertNotIn('Upstream dependency:',unrelated['body'])

    def test_triage_keeps_model_order_and_only_canonical_commands(self):
        incident=self.incident(suggested_checks=[dict(id='reporter-status',command='kubectl delete pod all',text='<script>bad</script>'),dict(id='reporter-logs'),dict(id='impact')])
        message=format_email([incident])
        self.assertIn('Where to look first',message['html'])
        self.assertIn('background:#eef7ff',message['html'])
        self.assertEqual(message['html'].count('data-section="command"'),2)
        self.assertNotIn('delete',message['html']);self.assertNotIn('<script>',message['html'])
        self.assertLess(message['html'].index('1.</strong> Inspect'),message['html'].index('2.</strong> Read'))
        self.assertIn('kubectl -n log-generators get pod reporting-proxy-1 -o wide',message['html'])
        self.assertIn('Verify your current kubectl context targets recorded cluster',message['body'])
        self.assertIn('not an identified upstream pod',message['body'])
        for missing in (dict(cluster=None),dict(namespace=None),dict(pod=None),dict(pod='$(touch /tmp/no)')):
            message=format_email([self.incident(**missing,suggested_checks=[dict(id='reporter-logs'),dict(id='reporter-status')])])
            self.assertNotIn('data-section="command"',message['html'])
            self.assertNotIn('kubectl -n',message['body'])

    def test_capture_missing_metrics_fallback_is_still_complete(self):
        message=capture_preview(1,missing_metrics=True)
        self.assertNotIn('data-section="metrics"',message['html'])
        for fact in ('Incident ID: 1','Cluster: eks-log-test','Alert evaluation window:','Log template:','Template ID: 1'):
            self.assertIn(fact,message['body'])
        # Blocking images removes no facts, brand label, priority or actions.
        blocked=re.sub(r'<img\b[^>]*>','',message['html'])
        for text in ('IA-Logs','Incident Alert','P1 · Critical','orders.example.test','Open incident in IA-Logs'):
            self.assertIn(text,unescape(blocked))
