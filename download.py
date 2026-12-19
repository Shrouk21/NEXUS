"""Download and verify the EU tender collection. Requires Python 3.10+."""
import json, hashlib, urllib.parse, urllib.request, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
base=Path(__file__).resolve().parent
index=json.loads((base/'snapshot.json').read_text(encoding='utf-8'))
dest=(base/'eu').resolve()
def obtain(item):
    name=item['path']
    path=(dest/name).resolve()
    if not path.is_relative_to(dest): raise ValueError('Invalid path')
    def good(data): return hashlib.sha256(data).hexdigest()==item['sha256']
    if path.exists():
        if good(path.read_bytes()):return
        raise ValueError('Existing file differs from release. Move it aside first: '+name)
    path.parent.mkdir(exist_ok=True,parents=True)
    for rev in (index['revision'],'main',index['revision']):
        try:
            url='https://huggingface.co/datasets/tmskss/eu-tenders-with-questions-for-agentic-checklist-filling/resolve/'+rev+'/'+urllib.parse.quote(name)
            with urllib.request.urlopen(url, timeout=60) as response: data=response.read()
            if not good(data):raise ValueError('File does not match reference checksum')
            tmp=path.with_suffix(path.suffix+'.part')
            tmp.write_bytes(data)
            tmp.replace(path)
            print('Downloaded',name,flush=True)
            return
        except Exception as err:
            last=err
            time.sleep(1)
    raise RuntimeError('Retry download later for '+name) from last
with ThreadPoolExecutor(4) as pool:
    list(pool.map(obtain,index['files']))
print('Verified all files. Run python retrieval.py to calculate the baseline.')
