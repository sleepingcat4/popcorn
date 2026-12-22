"""Bounded local research sample. Upstream EmoSet terms prohibit redistribution."""
import concurrent.futures,hashlib,io,json,time
from pathlib import Path
import httpx
from PIL import Image,ImageOps

ROOT=Path('excitement/data/emoset-v1')
REPO='Woleek/EmoSet-118K'

def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    client=httpx.Client(timeout=60,follow_redirects=True)
    revision=client.get('https://huggingface.co/api/datasets/'+REPO).json()['sha']
    rows=[]
    cached=ROOT/'enumerated.json'
    if cached.exists():rows=json.loads(cached.read_text())
    else:
        def page(task):
            split,offset=task
            params={'dataset':REPO,'config':'default','split':split,'offset':offset,'length':100}
            pagefile=ROOT/f'page-{split}-{offset}.json'
            if pagefile.exists():return split,json.loads(pagefile.read_text())
            for attempt in range(12):
                try:
                    response=client.get('https://datasets-server.huggingface.co/rows',params=params)
                    if response.status_code==429:
                        pause=max(60,min(300,int(response.headers.get('retry-after','60'))))
                        print(json.dumps({'rate_limited':True,'wait_seconds':pause}),flush=True);time.sleep(pause);continue
                    response.raise_for_status();batch=response.json()['rows'];pagefile.write_text(json.dumps(batch));time.sleep(2);return split,batch
                except Exception:
                    if attempt==11:raise
                    time.sleep(min(60,2**attempt))
        counts={0:0,1:0}
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            for base in range(0,20000,400):
                for split,batch in pool.map(page,[('train',offset) for offset in range(base,base+400,100)]):
                    for item in batch:
                        row=item['row'];label=int(row['label']==3)
                        if counts[label]>=1200:continue
                        counts[label]+=1;rows.append({'split':split,'label':label,'emotion':row['emotion'],
                            'image_id':row['image_id'],'url':row['image']['src'],'repo':REPO,'revision':revision})
                print(json.dumps({'enumerated':len(rows),'class_counts':counts}),flush=True)
                if min(counts.values())>=1200:break
            if min(counts.values())<1200:raise RuntimeError('Insufficient labeled examples')
            for split,batch in pool.map(page,[(s,o) for s in ('val','test') for o in range(0,400,100)]):
                for item in batch:
                    row=item['row'];rows.append({'split':split,'label':int(row['label']==3),'emotion':row['emotion'],
                        'image_id':row['image_id'],'url':row['image']['src'],'repo':REPO,'revision':revision})
        cached.write_text(json.dumps(rows))
    def download(row):
        target=ROOT/'images'/(row['image_id']+'.jpg');target.parent.mkdir(exist_ok=True)
        receipt=target.with_suffix('.json')
        if receipt.exists() and target.exists():return json.loads(receipt.read_text())
        for attempt in range(4):
            try:
                response=client.get(row['url']);response.raise_for_status();raw=response.content
                if len(raw)>20*1024*1024:raise ValueError('Image exceeds cap')
                with Image.open(io.BytesIO(raw)) as im:
                    im=ImageOps.exif_transpose(im).convert('RGB')
                    im=ImageOps.pad(im,(192,192),color=(124,116,104));im.save(target,quality=95)
                result={k:v for k,v in row.items() if k!='url'}
                result.update(sha256=hashlib.sha256(raw).hexdigest(),image=str(target.relative_to(ROOT)))
                receipt.write_text(json.dumps(result));return result
            except Exception as exc:
                if attempt==3:return {'error':str(exc)[:150],'image_id':row['image_id']}
                time.sleep(2**attempt)
    results=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for row in pool.map(download,rows):
            results.append(row)
            if len(results)%100==0:print(json.dumps({'downloaded':len(results),'total':len(rows)}),flush=True)
    # Keep one exact original image only, including across benchmark splits.
    seen=set();manifest=[];skips=[]
    for row in results:
        if 'error'in row or row.get('sha256') in seen:skips.append(row);continue
        seen.add(row['sha256']);manifest.append(row)
    (ROOT/'manifest.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in manifest))
    (ROOT/'skipped.json').write_text(json.dumps(skips,indent=2))
    (ROOT/'provenance.json').write_text(json.dumps({'repo':REPO,'revision':revision,'upstream':'https://github.com/JingyuanYY/EmoSet',
        'terms':'Upstream non-commercial research only; no redistribution of dataset or altered variants.',
        'sampling':'First bounded pages of balanced training classes; natural val/test original splits. Not a random full-dataset evaluation.',
        'positive':'EmoSet excitement label; imperfect proxy for general visual excitement','rows':len(manifest)},indent=2))
    print(json.dumps({'complete':len(manifest),'skipped':len(skips)}),flush=True)

if __name__=='__main__':main()
