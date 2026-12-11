"""The candidate is unavailable outside an explicitly enabled local profile."""
import os
from backend.domain.candidate_priority import POLICY_VERSION

def enabled():
    return os.environ.get('IA_LOGS_PROFILE')=='local' and os.environ.get('CANDIDATE_PRIORITY_POLICY')==POLICY_VERSION
