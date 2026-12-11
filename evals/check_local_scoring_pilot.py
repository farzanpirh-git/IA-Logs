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
 start=(min(stamps)-timedelta(minutes=1)).replace(second=0,microsecond=0);end=(max(stamps)+timedelta(minutes=1)).replace(second=0,microsecond=0)
 utc=lambda x:x.astimezone(timezone.utc).isoformat().replace('+00:00','Z')
 scope={'from':utc(start),'to':utc(end),'cluster':'local-scoring-pilot','namespace':'log-generators','pageSize':100}
 report=api('/dashboard?'+urlencode(scope));assert report['metrics']['matchingEvents']==sum(c['rawLines'] for c in cases),report['metrics']
 assert sum(sum(b['counts'].values()) for b in report['buckets'])==sum(c['rawLines'] for c in cases)
 checks=[]
 for case in cases:
  search=case['error'];query=dict(scope,service=case['service'],**({'pod':case['pod']} if case.get('pod') and case.get('split') else {'search':search}))
  filtered=api('/dashboard?'+urlencode(query));assert filtered['metrics']['matchingEvents']==case['rawLines'],(case,filtered)
  suggestion_count=0
  for row in filtered['ranked']['items']:
   detail=api('/templates/'+row['template']['id']+'?'+urlencode(query))
   assert detail['events']['total']==row['eventCount']
   if case['expectedSuggestion']:
    suggestion=row['investigationSuggestion'];assert suggestion['priority']=='P2' and suggestion['ruleId']==case.get('expectedRule','local-haproxy-no-server-v1')
    assert suggestion['customerImpact']=='unknown' and suggestion['rootCause']=='unknown';suggestion_count+=1
   else:assert row['investigationSuggestion'] is None
   for assessment in detail['assessments']:
    if assessment['score'] is None and assessment['confidence']==0:assert assessment['assessmentState']=='unassessed'
   for event in detail['events']['items']:
    assert bool(event['investigationSuggestion'])==case['expectedSuggestion']
    assert event['source']['service']==case['service']
    if case.get('manifest'):
     manifest=json.loads((a.archive/case['manifest']).read_text())
     for field in ['cluster','namespace','node','pod','container']:
      assert event['source'][field]==manifest[field]
     assert event['source']['logStream']==manifest.get('log_stream','unknown')
     original_lines=(a.archive/case['rawKey']).read_text().splitlines()
     assert event['originalText'].rstrip('\n') in original_lines
   (a.archive/(case['case']+'-detail.json')).write_text(json.dumps(detail,indent=2)+'\n')
  checks.append(dict(case=case['case'],events=case['rawLines'],suggestions=suggestion_count,passed=True))
 unassessed=api('/dashboard?'+urlencode(dict(scope,priority='unassessed')))
 p4=api('/dashboard?'+urlencode(dict(scope,priority='P4')))
 assert unassessed['metrics']['matchingEvents']==report['metrics']['unassessedEvents']
 assert sum(b['counts']['unassessed'] for b in p4['buckets'])==0
 assert report['metrics']['investigationSuggestions']==sum(c['expectedSuggestion'] for c in cases)
 (a.archive/'dashboard.json').write_text(json.dumps(report,indent=2)+'\n')
 result=dict(cases=checks,metrics=report['metrics'],fromUTC=scope['from'],toUTC=scope['to'],dashboardURL=a.url+'/?'+urlencode(dict(preset='custom',**{'from':start.strftime('%Y-%m-%dT%H:%M'),'to':end.strftime('%Y-%m-%dT%H:%M')},cluster='local-scoring-pilot',namespace='log-generators')))
 (a.archive/'acceptance.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
 # No session/cookies/password printed or copied into versioned reports.

if __name__=='__main__':main()
