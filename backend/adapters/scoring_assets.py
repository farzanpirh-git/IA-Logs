"""Build-time packaging of the exact existing Kev scoring artifact revision."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

REPOSITORY = 'onnx-community/kev-0.6b-ONNX'
REVISION = '5a827091b3d58fe4fdfc02a5a5b2ce364047d678'


def package(destination):
    from huggingface_hub import snapshot_download
    root=Path(destination)
    snapshot_download(REPOSITORY,revision=REVISION,local_dir=root,
                      allow_patterns=['config.json','tokenizer.json','onnx/model_q4.onnx*'])
    shutil.rmtree(root/'.cache',ignore_errors=True)
    for name in ('config.json','tokenizer.json','onnx/model_q4.onnx'):
        if not (root/name).is_file():
            raise ValueError('Missing pinned scoring asset: '+name)
    manifest=dict(repository=REPOSITORY,revision=REVISION,files={})
    for path in sorted(root.rglob('*')):
        if path.is_file():
            with path.open('rb') as handle:
                digest=hashlib.file_digest(handle,'sha256').hexdigest()
            manifest['files'][str(path.relative_to(root))]=dict(sha256=digest,bytes=path.stat().st_size)
    (root/'assets.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps(dict(packaged=True,revision=REVISION,files=list(manifest['files']))))


if __name__=='__main__':
    package(sys.argv[1])
