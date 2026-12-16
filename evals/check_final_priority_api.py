"""Verify final priorities through Next.js after one-time setup, using explicit private credentials."""
import argparse
from datetime import datetime,timedelta,timezone
import http.cookiejar
from http.client import RemoteDisconnected
import json
from pathlib import Path
import os
import stat
from ipaddress import ip_address
import time
from urllib.parse import urlencode,urlsplit
from urllib.request import Request,build_opener,HTTPCookieProcessor,HTTPRedirectHandler
from urllib.error import URLError, HTTPError

class SetupError(ValueError):
 """Safe, non-secret evaluator setup errors suitable for CLI output."""


class NoLoginRedirects(HTTPRedirectHandler):
 def redirect_request(self, request, fp, code, message, headers, newurl):
  return None


def private_credentials(path):
 """Read caller-supplied credentials without creating or updating private files."""
 try:
  fd=os.open(path,os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
  with os.fdopen(fd,'r',encoding='utf-8') as source:
   info=os.fstat(source.fileno())
   if not stat.S_ISREG(info.st_mode) or info.st_uid!=os.getuid() or info.st_mode & 0o077:
    raise SetupError('Credential file must be a current-user-owned regular file with owner-only permissions (chmod 600).')
   if info.st_size>16384:
    raise SetupError('Credential file exceeds the 16 KiB limit.')
   data=json.loads(source.read(16385))
 except SetupError:
  raise
 except (OSError,UnicodeError,ValueError):
  raise SetupError('Cannot read a valid private JSON credential file.') from None
 if (not isinstance(data,dict) or not isinstance(data.get('username'),str)
     or not data['username'].strip() or len(data['username'])>100
     or not isinstance(data.get('password'),str) or not 1<=len(data['password'])<=1024):
  raise SetupError('Credential file requires nonempty string username and password fields within the supported limits.')
 return data['username'],data['password']


def validate_url(value):
 try:
  url=urlsplit(value)
  host=url.hostname or ''
  loopback=host=='localhost' or host.endswith('.localhost')
  try:loopback=loopback or ip_address(host).is_loopback
  except ValueError:pass
  if (not host or url.username is not None or url.password is not None or url.query or url.fragment
      or url.scheme not in ('http','https') or (url.scheme=='http' and not loopback)
      or any(c.isspace() or ord(c)<32 for c in value)):
   raise ValueError
  if url.port is not None and not 1<=url.port<=65535:raise ValueError
 except ValueError:
  raise SetupError('Use an HTTPS or loopback HTTP URL without credentials, query or fragment.') from None
 return value.rstrip('/')


def authenticate(client,url,username,password,attempts=60):
 """Use normal login only; setup and account rotation remain operator-owned."""
 for attempt in range(attempts):
  try:
   request=Request(url+'/api/v1/auth/login',headers={'Content-Type':'application/json'},
                   data=json.dumps(dict(username=username,password=password)).encode(),method='POST')
   with client.open(request,timeout=30) as response:session=json.load(response)
   if (not isinstance(session,dict) or not isinstance(session.get('account'),dict)
       or not isinstance(session.get('csrfToken'),str) or not session['csrfToken']
       or type(session['account'].get('mustChangePassword')) is not bool):
    raise SetupError('Login returned an invalid session response.')
   if session['account']['mustChangePassword']:
    raise SetupError('Complete password rotation through the normal account flow before running the eval.')
   return session
  except HTTPError as error:
   status=error.code;error.close()
   if status in (401,403):
    raise SetupError('Login rejected. Complete the one-time setup first or supply the existing account credentials explicitly.') from None
   if 300<=status<400:raise SetupError('Login redirect rejected; supply the direct application URL.') from None
   if status<500 or attempt==attempts-1:
    raise SetupError('Login failed; check the application and supplied credential source.') from None
  except (URLError,TimeoutError,RemoteDisconnected):
   if attempt==attempts-1:raise SetupError('Application was not reachable for login.') from None
  except (ValueError,UnicodeError) as error:
   if isinstance(error,SetupError):raise
   raise SetupError('Login returned an invalid session response.') from None
  time.sleep(2)
 raise SetupError('Application was not reachable for login.')


def main():
 p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--url',required=True);p.add_argument('--credentials-file',type=Path,required=True,help='Explicit owner-only JSON credential file; never pass a password or setup token as an argument.');a=p.parse_args()
 try:
  a.url=validate_url(a.url)
  username,password=private_credentials(a.credentials_file)
  jar=http.cookiejar.CookieJar();client=build_opener(HTTPCookieProcessor(jar),NoLoginRedirects())
  session=authenticate(client,a.url,username,password)
 except SetupError as error:p.exit(1,str(error)+'\n')
 csrf=session['csrfToken']
 def api(path,data=None,method=None):
  headers={'Content-Type':'application/json'}
  if csrf:headers['X-CSRF-Token']=csrf
  with client.open(Request(a.url+'/api/v1'+path,headers=headers,data=json.dumps(data).encode() if data is not None else None,method=method),timeout=30) as r:return json.load(r)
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
