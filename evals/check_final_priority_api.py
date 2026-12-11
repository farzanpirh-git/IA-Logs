"""Verify pilot via Next.js only. Credentials stay in the ignored pilot directory."""
import argparse
from datetime import datetime,timedelta,timezone
import http.cookiejar
from http.client import RemoteDisconnected
import json
from pathlib import Path
import secrets
import time
from urllib.parse import urlencode
from urllib.request import Request,build_opener,HTTPCookieProcessor
from urllib.error import URLError, HTTPError

def main():
 p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--url',required=True);a=p.parse_args()
 jar=http.cookiejar.CookieJar();client=build_opener(HTTPCookieProcessor(jar));csrf=None
 def api(path,data=None,method=None):
  headers={'Content-Type':'application/json'}
  if csrf:headers['X-CSRF-Token']=csrf
  with client.open(Request(a.url+'/api/v1'+path,headers=headers,data=json.dumps(data).encode() if data is not None else None,method=method),timeout=30) as r:return json.load(r)
 credential=a.archive/'access.json';existing=json.loads(credential.read_text()) if credential.exists() else None
 for attempt in range(60):
  try:session=api('/auth/login',dict(username='admin',password=existing['password'] if existing else 'admin'));break
  except HTTPError as error:
   if error.code < 500 or attempt==59:raise
   time.sleep(2)
  except (URLError, TimeoutError, RemoteDisconnected):
   if attempt==59:raise
   time.sleep(2)
 csrf=session['csrfToken']
 if session['account']['mustChangePassword']:
  password=secrets.token_urlsafe(18)
  # Save privately before rotation so a transport failure is recoverable.
  credential.write_text(json.dumps(dict(username='admin',password=password),indent=2)+'\n');credential.chmod(0o600)
  session=api('/account',dict(currentPassword='admin',newPassword=password),method='PATCH');csrf=session['csrfToken']
 cases=json.loads((a.archive/'cases.json').read_text());stamps=[datetime.fromisoformat(c['generatedAt']) for c in cases]
 start=(min(stamps)-timedelta(minutes=4)).replace(second=0,microsecond=0);end=(max(stamps)+timedelta(minutes=2)).replace(second=0,microsecond=0)
 utc=lambda x:x.astimezone(timezone.utc).isoformat().replace('+00:00','Z')
 scope={'from':utc(start),'to':utc(end),'pageSize':100}
 report=api('/dashboard?'+urlencode(scope));assert report['metrics']['matchingEvents']==sum(c['rawLines'] for c in cases)
 assert sum(sum(b['counts'].values()) for b in report['buckets'])==report['metrics']['matchingEvents']
 checks=[]
 for case in cases:
  query=dict(scope,service=case['service'],pod=case['pod'])
  filtered=api('/dashboard?'+urlencode(query));assert filtered['metrics']['matchingEvents']==case['rawLines'],(case,filtered)
  for row in filtered['ranked']['items']:
   assert row['priority']==case['expectedFinal'],(case['case'],row)
   assert 'investigationSuggestion' not in row
   detail=api('/templates/'+row['template']['id']+'?'+urlencode(query))
   assert detail['assessments']==[]
   manifest=json.loads((a.archive/case['manifest']).read_text())
   raw_lines=(a.archive/case['rawKey']).read_text().splitlines()
   for event in detail['events']['items']:
    assert event['originalText'].rstrip('\n') in raw_lines
    for field in ['cluster','namespace','node','pod','container','service']:
     assert event['source'][field]==manifest[field]
    assert event['source']['logStream']==manifest['log_stream']
   assert all('assessmentId' not in e and 'investigationSuggestion' not in e for e in detail['events']['items'])
   for forbidden in ['modelVersion','confidence','scoringSetVersion','known evidence weight','ruleId','finalReason','reasonCode','unassessedEventCount','assessmentState']:
    assert forbidden not in json.dumps(detail),forbidden
   (a.archive/(case['case']+'-final-detail.json')).write_text(json.dumps(detail,indent=2)+'\n')
  checks.append(dict(case=case['case'],expected=case['expectedFinal'],passed=True))
 counts={}
 for priority in ['P1','P2','P3','P4']:
  filtered=api('/dashboard?'+urlencode(dict(scope,priority=priority)))
  assert all(r['priority']==priority for r in filtered['ranked']['items'])
  assert sum(sum(b['counts'].values()) for b in filtered['buckets'])==filtered['metrics']['matchingEvents']
  assert all(sum(v for k,v in b['counts'].items() if k!=priority)==0 for b in filtered['buckets'])
  counts[priority]=filtered['metrics']['matchingEvents']
 assert counts['P4']>0
 assert 'unassessedEvents' not in report['metrics']
 assert all(set(b['counts'])=={'P1','P2','P3','P4'} for b in report['buckets'])
 priorities=[r['priority'] for r in report['ranked']['items']]
 assert priorities==sorted(priorities)
 legacy=api('/dashboard?'+urlencode(dict(scope,priority='unassessed')))
 assert legacy['metrics']['matchingEvents']==counts['P4'] and legacy['scope']['priority']=='P4'
 assert sum(counts.values())==report['metrics']['matchingEvents']
 result=dict(cases=checks,metrics=report['metrics'],finalEventCounts=counts,fromUTC=scope['from'],toUTC=scope['to'],dashboardURL=a.url+'/?'+urlencode(dict(preset='custom',**{'from':start.strftime('%Y-%m-%dT%H:%M'),'to':end.strftime('%Y-%m-%dT%H:%M')})))
 (a.archive/'candidate-api-acceptance.json').write_text(json.dumps(result,indent=2)+'\n')
 (a.archive/'dashboard-final.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(result))

if __name__=='__main__':main()
