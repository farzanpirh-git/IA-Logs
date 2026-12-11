import unittest
from pathlib import Path
import json
from backend.domain.assessment_display import mysql_page_suggestion
from evals.clean_scoring_evidence import clean_evidence
from evals.test_scoring_pilot import SOURCE, Pilot, Fixed, ZERO
from unittest.mock import patch
from backend.application.reports import dashboard

MYSQL=dict(SOURCE,service='mysql',container='logsynth-mysql',pod='logsynth-mysql-eval')
TEXT='2026-12-11T12:00:00.123Z 42 [ERROR] [MY-013183] [InnoDB] Diagnostic test: buffer page is corrupted.'

class Evidence(unittest.TestCase):
 def test_literal_fields_and_no_pid_time(self):
  x=clean_evidence('mysql',TEXT,'irrelevant')
  self.assertEqual(x['fields']['error_code'],'MY-013183');self.assertEqual(x['fields']['component'],'InnoDB')
  self.assertNotIn('2026-',x['state']);self.assertNotIn('42 [ERROR]',x['state'])
  raw='192.0.2.1 - - [11/Dec/2026:12:00:00 +0000] "GET /ready HTTP/1.1" 200 123 "-" "pilot"'
  x=clean_evidence('nginx',raw,'status <:NUM:>');self.assertEqual(x['fields']['http_status'],200)
  erased='192.0.2.1 - - [<:NUM:>] "GET /ready HTTP/1.1" <:NUM:> <:NUM:> "-" "pilot"'
  x=clean_evidence('nginx',None,erased);self.assertIsNone(x['fields']['http_status']);self.assertIn('unknown',x['state'])
  x=clean_evidence('mysql',None,'<:NUM:> [ERROR] [MY<:NUM:>] [InnoDB] buffer page is corrupted.')
  self.assertIsNone(x['fields']['error_code'])
 def test_time_pid_changes_do_not_change_clean_evidence(self):
  self.assertEqual(clean_evidence('mysql',TEXT,'x'),clean_evidence('mysql',TEXT.replace('12:00:00.123','13:11:12.999').replace('Z 42 ','Z 99 '),'x'))
 def test_source_spoof_stays_wrong_source_but_pid_is_cleaned(self):
  x=clean_evidence('redis',TEXT,'x');self.assertEqual(x['service'],'redis');self.assertNotIn('42 [ERROR]',x['message'])
  self.assertIsNone(mysql_page_suggestion(dict(MYSQL,service='redis'),TEXT))
 def test_narrow_rule(self):
  self.assertEqual(mysql_page_suggestion(MYSQL,TEXT)['ruleId'],'local-mysql-page-corruption-v1')
  for field,value in [('service','nginx'),('pod','other'),('container','wrong'),('cluster','prod'),('log_stream','access')]:
   self.assertIsNone(mysql_page_suggestion(dict(MYSQL,**{field:value}),TEXT))
  for text in [TEXT+' extra',TEXT+'\n'+TEXT,'request='+TEXT,TEXT.replace('buffer page is corrupted.','page check is pending.'),TEXT.replace('[ERROR]','[Note]')]:self.assertIsNone(mysql_page_suggestion(MYSQL,text))
 def test_catalog_frozen_and_heldout(self):
  data=json.loads(Path('/app/evals/fixtures/scoring-seven-services.json').read_text());self.assertEqual(len(data['cases']),28)
  self.assertEqual(sum(c['split']=='heldout' for c in data['cases']),7)
  self.assertEqual(len({c['service'] for c in data['cases']}),7)

class Projection(Pilot):
 @patch.dict('os.environ',LOCAL_MYSQL_PILOT='0')
 def test_mysql_flag_and_projection_are_separate(self):
  self.add('mysql',source=MYSQL,text=TEXT)
  self.assertIsNone(self.repo.ranked(self.report)[0]['investigationSuggestion'])
  with patch.dict('os.environ',LOCAL_MYSQL_PILOT='1'):
   self.assertEqual(self.repo.ranked(self.report)[0]['investigationSuggestion']['ruleId'],'local-mysql-page-corruption-v1')
   self.assertEqual(dashboard(self.report,self.repo)['metrics']['highPriorityPatterns'],0)
   with patch.dict('os.environ',IA_LOGS_PROFILE='eks'):
    self.assertIsNone(self.repo.ranked(self.report)[0]['investigationSuggestion'])
  self.assertEqual(self.db.execute('SELECT count(*) FROM alert_emails').fetchone()[0],0)
