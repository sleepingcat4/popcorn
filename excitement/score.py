"""Score existing cached media without altering originals or source datasets."""
import argparse,json,sqlite3,time
from pathlib import Path
from PIL import Image
from quality.worker import frames
from .runtime import ExcitementRuntime
from app.excitement_store import initialize

def main():
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,default=Path('excitement/runs/pilot-v1'))
    p.add_argument('--sources',type=Path,default=Path('quality/data/pilot-v1/sources.jsonl'))
    p.add_argument('--db',type=Path,default=Path('excitement/data/scores.sqlite3'));a=p.parse_args()
    runtime=ExcitementRuntime(a.model);version=runtime.config['checkpoint_sha256']
    initialize(a.db,version,runtime.config['threshold_selected_on_validation'])
    with sqlite3.connect(a.db) as db:db.execute('insert or replace into excitement_meta values(?,?)',('release_enabled','true' if runtime.config['experimental_release_gate_passed'] else 'false'))
    rows=[json.loads(line) for line in a.sources.read_text().splitlines()]
    errors=[];completed=0
    for row in rows:
        with sqlite3.connect(a.db) as db:
            if db.execute('select 1 from excitement_scores where media_id=? and model_sha=?',(row['opaque'],version)).fetchone():continue
        try:
            path=Path(row['local_cache'])
            if row['kind']=='video':
                import subprocess
                probe=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','json',str(path)],capture_output=True,check=True,timeout=20)
                duration=float(json.loads(probe.stdout)['format']['duration']);result=runtime.score(frames(path,duration))
            else:
                with Image.open(path) as im:result=runtime.score([im])
            with sqlite3.connect(a.db) as db:db.execute('insert or replace into excitement_scores values(?,?,?,?,?,?)',
                (row['opaque'],version,result['score'],int(result['exciting']),json.dumps(result),time.time()))
            completed+=1
        except Exception as exc:errors.append({'id':row['opaque'],'error':type(exc).__name__})
        if completed%25==0:print(json.dumps({'scored':completed,'errors':len(errors)}),flush=True)
    with sqlite3.connect(a.db) as db:
        scored,positive=db.execute('select count(*),coalesce(sum(exciting),0) from excitement_scores where model_sha=?',(version,)).fetchone()
    result={'scored':scored,'exciting':positive,'errors':errors,'model_sha':version,'release_gate_passed':runtime.config['experimental_release_gate_passed']}
    (a.model/'existing-media-summary.json').write_text(json.dumps(result,indent=2));print(json.dumps(result),flush=True)

if __name__=='__main__':main()
