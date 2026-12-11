"""Read-only assessment interpretation; never changes scoring or alert eligibility."""
import re

# Versioned Kev reason is the existing persisted coverage field. Null metrics on
# deterministic/legacy assessments alone do not establish zero accepted evidence.
ZERO_EVIDENCE_REASON = 'known evidence weight 0.0%'


def is_unassessed(model_version, score, confidence, reason):
    return (model_version.startswith('kev-') and score is None and confidence == 0
            and ZERO_EVIDENCE_REASON in (reason or ''))


_HAPROXY = re.compile(
    r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z '
    r'haproxy\[\d+\]: \[ALERT\] backend (?P<backend>[A-Za-z0-9][A-Za-z0-9_.-]{0,63}) '
    r'has no server available\.?'
)


def haproxy_suggestion(source, original_text):
    """Called only by explicitly enabled local report projection, on raw events."""
    expected = dict(service='haproxy', log_stream='stdout', cluster='local-scoring-pilot',
                    namespace='log-generators', container='logsynth-haproxy')
    if any(source[k] != v for k, v in expected.items()):
        return None
    if not source['pod'].startswith('logsynth-haproxy-'):
        return None
    match = _HAPROXY.fullmatch(original_text.removesuffix('\n'))
    if not match:
        return None
    backend = match['backend']
    return dict(priority='P2', label='P2 · Investigate', ruleId='local-haproxy-no-server-v1',
                source='Local HAProxy availability rule', backend=backend,
                reason=f'HAProxy reports that backend {backend} has no available server. Investigate backend availability.',
                customerImpact='unknown', rootCause='unknown')


_MYSQL_PAGE = re.compile(
    r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z \d+ '
    r'\[ERROR\] \[MY-\d{6}\] \[InnoDB\] '
    r'(?:Assertion failure: buffer page is corrupted\.|'
    r'Page corruption detected in page \d+ of tablespace [A-Za-z0-9][A-Za-z0-9_.-]{0,63}\.)'
)


def mysql_page_suggestion(source, original_text):
    """Local-only advisory rule; requires the MySQL reporter and explicit page claim."""
    expected = dict(service='mysql', log_stream='stdout', cluster='local-scoring-pilot',
                    namespace='log-generators', container='logsynth-mysql')
    if any(source[k] != v for k, v in expected.items()):
        return None
    if not source['pod'].startswith('logsynth-mysql-'):
        return None
    if not _MYSQL_PAGE.fullmatch(original_text.removesuffix('\n')):
        return None
    return dict(priority='P2', label='P2 · Investigate', ruleId='local-mysql-page-corruption-v1',
                source='Local MySQL page-corruption rule', backend='unknown',
                reason='MySQL InnoDB explicitly reports database page corruption. Investigate the recorded corruption; customer impact and root cause are unknown.',
                customerImpact='unknown', rootCause='unknown')
