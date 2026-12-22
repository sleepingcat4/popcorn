"""One predeclared refinement: more train negatives and fresh held-out test data."""
import concurrent.futures,hashlib,io,json,random,time
from pathlib import Path
import httpx
from PIL import Image,ImageOps
from .prepare import ROOT as ORIGINAL,REPO
ROOT=Path('excitement/data/emoset-v2')

def main():
    ROOT.mkdir(parents=True,exist_ok=True);client=httpx.Client(timeout=60,follow_redirects=True)
    original=[json.loads(line) for line in (ORIGINAL/'manifest.jsonl').read_text().splitlines()]
    revision=original[0]['revision'];known={r['image_id'] for r in original};candidates={}
    rows=[{**r,'image':'../emoset-v1/'+r['image']} for r in original if r['split']!='test']
    for path in sorted(ORIGINAL.glob('page-train-*.json')):
        for item in json.loads(path.read_text()):
            row=item['row']
            if row['label']!=3 and row['image_id'] not in known:candidates[row['image_id']]=row
    extras=list(candidates.values());random.Random(31).shuffle(extras);pending=[('train',r) for r in extras[:1600]]
    for split,start,stop in [('val',400,800),('test',400,1200)]:
        for offset in range(start,stop,100):
            cached=ROOT/f'page-{split}-{offset}.json'
            if cached.exists():batch=json.loads(cached.read_text())
            else:
                for attempt in range(10):
                    response=client.get('https://datasets-server.huggingface.co/rows',params={'dataset':REPO,'config':'default','split':split,'offset':offset,'length':100})
                    if response.status_code==429:
                        delay=max(60,int(response.headers.get('retry-after','60')));print(json.dumps({'rate_limit_wait':delay}),flush=True);time.sleep(delay);continue
                    response.raise_for_status();batch=response.json()['rows'];cached.write_text(json.dumps(batch));time.sleep(3);break
                else:raise RuntimeError('Dataset endpoint remains rate limited')
            pending.extend((split,item['row']) for item in batch)
    def fetch(task):
        split,row=task;target=ROOT/'images'/(row['image_id']+'.jpg');target.parent.mkdir(exist_ok=True)
        receipt=target.with_suffix('.json')
        if target.exists() and receipt.exists():return json.loads(receipt.read_text())
        for attempt in range(6):
            try:
                response=client.get(row['image']['src'])
                if response.status_code==429:time.sleep(max(60,int(response.headers.get('retry-after','60'))));continue
                response.raise_for_status();raw=response.content
                if len(raw)>20*1024**2:raise ValueError('Image cap')
                with Image.open(io.BytesIO(raw)) as im:ImageOps.pad(ImageOps.exif_transpose(im).convert('RGB'),(192,192),color=(124,116,104)).save(target,quality=95)
                result={'split':split,'label':int(row['label']==3),'emotion':row['emotion'],'image_id':row['image_id'],
                    'repo':REPO,'revision':revision,'sha256':hashlib.sha256(raw).hexdigest(),'image':str(target.relative_to(ROOT))}
                receipt.write_text(json.dumps(result));return result
            except Exception:
                if attempt==5:raise
                time.sleep(min(60,2**attempt))
        raise RuntimeError('Image remained rate limited')
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for i,row in enumerate(pool.map(fetch,pending),1):
            rows.append(row)
            if i%100==0:print(json.dumps({'new_images':i,'total_new':len(pending)}),flush=True)
    seen=set();unique=[]
    for row in rows:
        if row['sha256'] in seen:continue
        seen.add(row['sha256']);unique.append(row)
    (ROOT/'manifest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in unique))
    (ROOT/'provenance.json').write_text(json.dumps({'refinement':'1600 new negative training images; 400 additional validation; 800 fresh test images. Original v1 test excluded entirely.',
        'terms':'EmoSet upstream non-commercial research; no image redistribution.','revision':revision,'rows':len(unique),'duplicates_removed':len(rows)-len(unique)},indent=2))
    print(json.dumps({'complete':len(unique)}),flush=True)

if __name__=='__main__':main()
