"""Validate rendered M4B manifests without a Kubernetes cluster or API calls."""
import json
from pathlib import Path
import sys
import yaml


def check(path):
    objects=list(yaml.safe_load_all(Path(path).read_text()))
    resources={(obj['kind'],obj['metadata']['name']):obj for obj in objects if obj}
    pod=resources['Deployment','ia-logs-backend']['spec']['template']['spec']
    assert pod['serviceAccountName']=='ia-logs-backend'
    assert pod['nodeSelector']=={'ia-logs-role':'apps'}
    assert pod['securityContext']['runAsNonRoot'] and pod['securityContext']['fsGroup']==10001
    init=pod['initContainers'];assert len(init)==1
    assert init[0]['command']==['python','-m','backend.adapters.database']
    env={item['name']:item for item in init[0]['env']}
    assert env['BOOTSTRAP_ADMIN_PASSWORD']['valueFrom']['secretKeyRef']['key']=='bootstrap-admin-password'
    for container in pod['containers']:
        names={item['name']:item for item in container['env']}
        assert names['SQLITE_PATH']['value']=='/data/ia-logs.sqlite'
        assert names['IA_LOGS_PROFILE']['value']=='eks'
        assert 'BOOTSTRAP_ADMIN_PASSWORD' not in names
        assert container['volumeMounts']==[dict(name='sqlite',mountPath='/data')]
        assert init[0]['image']==pod['containers'][0]['image']
    worker=next(c for c in pod['containers'] if c['name']=='worker')
    assert worker['command']==['python','-m','backend.worker.queue']
    config=resources['ConfigMap','ia-logs-backend-env']['data']
    assert config['EMAIL_DELIVERY_MODE']=='capture' and config['SCORER']=='kev'
    assert config['CAPTURE_DIR']=='/data/captured-emails'
    assert config['CHAT_BASE_URL']=='http://ia-logs-gemma:8080/v1' and config['CHAT_MODEL_ID']=='gemma-3-1b-it'
    assert config['SQLITE_PATH']=='/data/ia-logs.sqlite'
    assert not any(key in config for key in ('AWS_PROFILE','AWS_ACCESS_KEY_ID','AWS_SECRET_ACCESS_KEY','BOOTSTRAP_ADMIN_PASSWORD'))
    assert resources['ConfigMap','ia-logs-frontend-env']['data']['API_ORIGIN']=='http://ia-logs-backend:8000'
    assert resources['StorageClass','ia-logs-gp3']['volumeBindingMode']=='WaitForFirstConsumer'
    assert resources['PersistentVolumeClaim','ia-logs-sqlite']['spec']['accessModes']==['ReadWriteOnce']
    for name in ('ia-logs-frontend','ia-logs-gemma'):
        assert resources['Deployment',name]['spec']['template']['spec']['automountServiceAccountToken'] is False
    print(json.dumps(dict(passed=True,case='M4B-IMAGES-HELM',resources=len(resources),init_before_api_worker=True,
                          shared_sqlite=True,pod_identity=True,email='capture',secret_only_in_init=True)))


if __name__=='__main__':
    check(sys.argv[1])
