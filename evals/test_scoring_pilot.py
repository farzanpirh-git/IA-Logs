from contextlib import closing
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.domain.assessment_display import haproxy_suggestion, is_unassessed
from backend.domain.logs import Source
from backend.adapters.database import initialize, connect
from backend.adapters.import_store import SQLiteImportStore
from backend.adapters.reports import SQLiteReports
from backend.application.import_batch import Batch, Manifest, import_batch
from backend.application.reports import Report, dashboard, detail
from backend.application.scoring import Assessment

SOURCE = dict(service='haproxy', log_stream='stdout', cluster='local-scoring-pilot', namespace='log-generators',
              node='mac', pod='logsynth-haproxy-pilot', container='logsynth-haproxy')
TEXT = '2026-12-10T11:00:00.123Z haproxy[232]: [ALERT] backend parser-check has no server available'
ZERO = Assessment('P4','Kev weighted risk from stable template evidence; known evidence weight 0.0%. Provisional priority, insufficient evidence.',None,0)

class Fixed:
    def __init__(self, version, assessment):self.model_version=version;self.assessment=assessment;self.calls=0
    def score(self,*a,**kw):self.calls+=1;return self.assessment

class Pilot(unittest.TestCase):
    def setUp(self):
        tmp=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ,IA_LOGS_PROFILE='local',LOCAL_HAPROXY_PILOT='1',SQLITE_PATH=str(tmp/'db')))
        initialize();self.db=self.enterContext(closing(connect()));self.repo=SQLiteReports(self.db)
        self.store=SQLiteImportStore(self.db);self.report=Report(100,200,{},1,100)

    def add(self,key,pattern='pattern',source=None,scorer=None,text=TEXT):
        source=source or SOURCE
        manifest=Manifest('pilot',key,'run',key,Source(**source),(('pilot',key,'etag:1'),))
        batch=Batch({1:pattern},[(1,0,150,None,text)])
        return import_batch(manifest,lambda:batch,self.store,scorer or Fixed('kev-fixture',ZERO))

    def test_zero_is_not_generic_low_confidence_or_provisional(self):
        self.assertTrue(is_unassessed('kev-fixture',None,0,ZERO.reason))
        self.assertFalse(is_unassessed('test-stub-v1',None,0,ZERO.reason))
        self.assertFalse(is_unassessed('kev-fixture',0,.12,'known evidence weight 20.0%. Provisional priority'))
        self.assertFalse(is_unassessed('legacy',None,None,None))
        self.add('nonzero',pattern='partial evidence',scorer=Fixed('kev-nonzero',Assessment('P4','known evidence weight 20.0%. Provisional priority',0,.12)))
        self.add('missing',pattern='legacy missing metrics',scorer=Fixed('kev-legacy',Assessment('P4',ZERO.reason,None,None)))
        rows=self.repo.ranked(self.report)
        self.assertTrue(all(row['assessmentState']=='assessed' for row in rows))
        self.assertEqual(dashboard(Report(100,200,{'priority':'P4'},1,100),self.repo)['metrics']['matchingEvents'],2)
        self.assertEqual(dashboard(Report(100,200,{'priority':'unassessed'},1,100),self.repo)['metrics']['matchingEvents'],0)

    def test_full_parsed_message_and_source_required(self):
        self.assertEqual(haproxy_suggestion(SOURCE,TEXT)['backend'],'orders')
        for text in [TEXT.replace('has no server available','connection timed out'), 'request="'+TEXT+'"',TEXT+'\n'+TEXT,TEXT+' trailing',TEXT+'\n\n']:
            self.assertIsNone(haproxy_suggestion(SOURCE,text))
        for field,value in [('service','nginx'),('cluster','prod'),('namespace','other'),('container','nginx'),('log_stream','access'),('pod','untrusted')]:
            self.assertIsNone(haproxy_suggestion(dict(SOURCE,**{field:value}),TEXT))

    def test_scope_filter_buckets_and_suggestion_do_not_change_alerts(self):
        self.add('zero')
        self.add('low',pattern='HTTP 200',scorer=Fixed('fixture',Assessment('P4','assessed low',0,.9)),text='HTTP 200')
        before=list(self.db.execute('SELECT * FROM assessments'))
        all_=dashboard(self.report,self.repo)
        self.assertEqual(all_['metrics']['unassessedEvents'],1)
        self.assertEqual(all_['metrics']['investigationSuggestions'],1)
        self.assertEqual(all_['metrics']['highPriorityPatterns'],0)
        self.assertEqual(sum(b['counts']['P4'] for b in all_['buckets']),1)
        self.assertEqual(sum(b['counts']['unassessed'] for b in all_['buckets']),1)
        for priority,expected in [('P4','assessed'),('unassessed','unassessed')]:
            scope=Report(100,200,{'priority':priority},1,100);r=dashboard(scope,self.repo)
            self.assertEqual(r['metrics']['matchingEvents'],1)
            self.assertEqual(r['ranked']['items'][0]['assessmentState'],expected)
            d=detail(scope,self.repo,r['ranked']['items'][0]['template']['id'])
            self.assertEqual(d['events']['total'],1)
            self.assertEqual(d['assessments'][0]['assessmentState'],expected)
        self.assertEqual(list(self.db.execute('SELECT * FROM assessments')),before)
        self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],0)
        with patch.dict(os.environ,IA_LOGS_PROFILE='eks'):
            self.assertIsNone(dashboard(self.report,self.repo)['ranked']['items'][0]['investigationSuggestion'])
        with patch.dict(os.environ,LOCAL_HAPROXY_PILOT='0'):
            self.assertTrue(all(r['investigationSuggestion'] is None for r in self.repo.ranked(self.report)))

    def test_mixed_history_and_replay(self):
        zero=Fixed('kev-fixture',ZERO);self.add('zero',scorer=zero)
        self.assertEqual(self.add('zero',scorer=zero),'checkpoint');self.assertEqual(zero.calls,1)
        self.add('low',scorer=Fixed('other-version',Assessment('P4','known low',0,.9)))
        row=dashboard(self.report,self.repo)['ranked']['items'][0]
        self.assertEqual(row['assessmentState'],'mixed');self.assertEqual(row['unassessedEventCount'],1);self.assertFalse(row['provisional'])
        # Wrong-service same phrase cannot produce suggestion.
        self.add('spoof',pattern='spoof',source=dict(SOURCE,service='nginx',container='logsynth-nginx'))
        scope=Report(100,200,{'service':'nginx'},1,100)
        self.assertIsNone(dashboard(scope,self.repo)['ranked']['items'][0]['investigationSuggestion'])
        scope=Report(100,200,{'search':'missing'},1,100)
        self.assertEqual(dashboard(scope,self.repo)['metrics']['matchingEvents'],0)
