"""Candidate-only observation contract and deterministic event-time policy."""
import re
import math
from backend.domain.assessment_display import haproxy_suggestion,mysql_page_suggestion

POLICY_VERSION='final-priority-v2'
QUESTION_VERSION='candidate-observable-10-v1'
INPUT_VERSION='clean-semantic-v1'
QUESTIONS=[
 ('data_loss','Does this message report database page corruption?','page_corruption','Confirmed data loss/extent requires verified live evidence.'),
 ('irreversibility','Does this message report a failed database write?','database_write_failed','Irreversibility cannot be inferred from a write failure.'),
 ('availability','Does this message report that a backend has no available servers?','backend_unavailable','Request/service impact requires measured telemetry.'),
 ('blast_radius','Does this message report a failed upstream connection?','upstream_failed','Affected pod/service counts belong to live policy.'),
 ('security','Does this message explicitly report an authentication or authorization failure?','auth_failed','A breach requires verified security evidence; never infer it from one denial.'),
 ('recovery_failure','Does this message explicitly report successful recovery?','recovered','Missing evidence is Unknown, not failed recovery; require correlation.'),
 ('escalation','Does this message report a transaction deadlock?','deadlock','Recurrence/trend is evaluated over the live window.'),
 ('cascade','Does this message report a dependency connection timeout?','dependency_timeout','A cascade requires cross-component evidence; timeout alone does not prove it.'),
 ('business_impact','Does this message report an HTTP 5xx response?','http_5xx','Business/customer impact needs measured requests and affected pods.'),
 ('urgency','Does this message report a successful operation?','successful','Urgency is the final policy result, not a cached template answer.'),
]


def reporter_valid(source,text):
 s=source.get('service')
 if any(not source.get(k) or source[k].lower()=='unknown' for k in ('service','cluster','namespace','node','pod','container','log_stream')):return False
 if source['cluster']!='local-scoring-pilot' or source['namespace']!='log-generators' or source['log_stream']!='stdout':return False
 if source['container']!='logsynth-'+s or not source['pod'].startswith('logsynth-'+s+'-'):return False
 patterns={'haproxy':r'^\d{4}-.*Z haproxy\[\d+\]:', 'mysql':r'^\d{4}-.*Z \d+ \[(?:ERROR|Note|System|Warning)\] \[MY-\d{6}\]',
 'apache':r'^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) .*\] \[[a-z_]+:',
 'nginx':r'^(?:\d{4}/\d{2}/\d{2} .* \[[a-z]+\] \d+#\d+:|\S+ - - \[[^\]]+\] "(?:GET|POST|HEAD) )',
 'redis':r'^\d{4}-.*Z redis\[\d+\]:', 'postgres':r'^\d{4}-.*Z \[\d+\] (?:ERROR|LOG|WARNING):',
 'mongodb':r'^\d{4}-.*Z [A-Z] [A-Z]+ \[conn\d+\]'}
 return bool(re.match(patterns.get(s,r'(?!)'),text))


def facts(source,original,clean,answers):
 valid=reporter_valid(source,original)
 # Correlation is event context, never part of stable observation inference.
 tx=re.search(r'\btransaction=([A-Za-z0-9_.-]+)',original)
 result=dict(valid=valid,transaction=tx[1] if tx else None,failure=False,deadlock=False,redis_save=False,recovery=False,normal=False,floor=False)
 if not valid:return result
 s=source['service'];message=clean['message'];status=clean['fields']['http_status']
 result['floor']=bool(haproxy_suggestion(source,original) or mysql_page_suggestion(source,original))
 if status is not None:
  result['failure']=status>=500;result['normal']=200<=status<400
  # Request path/user agent text cannot establish backend/corruption facts.
  return result
 result['deadlock']=s in ('mysql','postgres') and 'deadlock detected' in message.lower()
 result['redis_save']=s=='redis' and 'Background saving error:' in message
 result['recovery']=bool((s=='redis' and 'Background saving terminated with success' in message)
    or (s in ('mysql','postgres') and re.search(r'transaction retry completed successfully\b',message)))
 explicit_failure=bool(re.search(r'\b(?:failed|failure|timed out|Connection refused|No space left on device|stopped responding|connection reset)\b',message,re.I))
 result['failure']=result['floor'] or result['deadlock'] or result['redis_save'] or explicit_failure or (s=='apache' and clean['fields']['error_code'] in ('AH01102','AH01114','AH00898'))
 # Accepted observations supplement, but cannot veto explicit verified messages.
 accepted={QUESTIONS[i][2]:x['effective'] for i,x in enumerate(answers)}
 model_failure=(accepted.get('upstream_failed')=='yes' or accepted.get('dependency_timeout')=='yes' or accepted.get('auth_failed')=='yes'
  or (s in ('apache','nginx') and accepted.get('http_5xx')=='yes')
  or (s=='haproxy' and accepted.get('backend_unavailable')=='yes')
  or (s in ('mysql','postgres') and any(accepted.get(k)=='yes' for k in ('database_write_failed','deadlock','page_corruption'))))
 result['failure']=bool(result['failure'] or model_failure)
 result['normal']=(bool(re.search(r'(completed successfully|terminated with success|checkpoint complete|Successfully authenticated|ready for connections)',message)) or accepted.get('successful')=='yes') and not result['failure']
 return result


def decide(events,as_of,telemetry=None):
 """All events in one trusted (service,cluster,namespace,target) context; no I/O."""
 recent=list({e['id']:e for e in events if as_of-300<e['time']<=as_of and e['facts']['valid']}.values())
 def final(priority,reason,reason_code=None):
  result=dict(priority=priority,reason=reason,policyVersion=POLICY_VERSION,asOf=as_of,evidenceEventIds=[e['id'] for e in recent])
  if reason_code:result['reasonCode']=reason_code
  return result
 if recent and telemetry:
  if telemetry.get('authority')!='pilot-verified-telemetry':raise ValueError('Unverified telemetry authority')
  stamp=telemetry.get('time')
  if type(stamp) not in (int,float) or not math.isfinite(stamp):raise ValueError('Telemetry time must be numeric')
  if as_of-300<stamp<=as_of:
   total=telemetry.get('requests',0);failed=telemetry.get('failedRequests',0);pods=telemetry.get('affectedPods',0)
   if any(type(v)!=int or v<0 for v in (total,failed,pods)) or failed>total:raise ValueError('Invalid impact counters')
   if telemetry.get('confirmedDataLoss') is True:return final('P1','Verified data loss in the evaluation window.')
   if total>=100 and failed/total>=.5 and pods>=2:return final('P1','Verified major impact: at least 50% of 100+ measured requests failed across two or more pods.')
 failures=[e for e in recent if e['facts']['failure']]
 if any(e['facts']['floor'] for e in failures):
  symptom='HAProxy reports that a backend has no available servers.' if failures[0]['source']['service']=='haproxy' else 'MySQL InnoDB explicitly reports database page corruption.'
  return final('P2',symptom+' Investigation is required; impact and root cause are not established.')
 if failures:
  last=max(e['time'] for e in failures)
  recoveries=[e for e in recent if e['facts']['recovery'] and e['time']>last]
  deadlocks=all(e['facts']['deadlock'] for e in failures)
  redis=all(e['facts']['redis_save'] for e in failures)
  if deadlocks and len(failures)==1 and failures[0]['facts']['transaction'] and any(e['facts']['transaction']==failures[0]['facts']['transaction'] and e['source']['pod']==failures[0]['source']['pod'] for e in recoveries):
   return final('P4','An isolated deadlock was followed by a successful retry of the same transaction.','confirmed_recovery')
  if redis and any(all(f['source']['pod']==e['source']['pod'] for f in failures) for e in recoveries):
   return final('P4','Redis persistence successfully recovered on the same instance after the last save failure.','confirmed_recovery')
  if len({e['id'] for e in failures})>=3 or (len(failures)>=2 and len({e['source']['pod'] for e in failures})>=2):
   return final('P2','Repeated failure reports or failures across multiple pods in the five-minute window.')
  return final('P3','An isolated failure was reported; impact and recovery outcome are not established.')
 if any(e['facts']['normal'] for e in recent):return final('P4','A verified routine success or readiness event was reported.','routine_success')
 if events and not any(e['facts']['valid'] for e in events):
  return final('P4','Missing or untrusted source evidence.','missing_or_untrusted_source')
 return final('P4','Insufficient evidence to assign a higher priority.','insufficient_evidence')
