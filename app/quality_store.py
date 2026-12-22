"""Small site-only score/queue store. The web process never loads ML libraries."""
import contextlib,json,re,sqlite3,time
from pathlib import Path
def initialize(path,model_sha):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 db=sqlite3.connect(path,timeout=10)
 db.executescript('''
 CREATE TABLE IF NOT EXISTS quality_scores(media_id TEXT,model_sha TEXT,score REAL,brisque REAL,payload TEXT,created REAL,PRIMARY KEY(media_id,model_sha));
 CREATE TABLE IF NOT EXISTS quality_jobs(media_id TEXT,model_sha TEXT,state TEXT DEFAULT 'queued',attempts INTEGER DEFAULT 0,due REAL DEFAULT 0,error TEXT,created REAL,updated REAL,PRIMARY KEY(media_id,model_sha));
 CREATE INDEX IF NOT EXISTS quality_jobs_due ON quality_jobs(state,due,created);
 CREATE INDEX IF NOT EXISTS quality_best ON quality_scores(model_sha,score DESC,media_id);
 CREATE TABLE IF NOT EXISTS quality_meta(key TEXT PRIMARY KEY,value TEXT);
 ''')
 with db:db.execute('insert or replace into quality_meta values(?,?)',('active_model',model_sha))
 db.close()
class QualityStore:
 def __init__(self,path,model_sha=None,timeout=2):
  self.path=Path(path);self.timeout=timeout
  with self.db() as db:
   row=db.execute("select value from quality_meta where key='active_model'").fetchone()
  self.model=model_sha or (row[0] if row else '')
  if not re.fullmatch('[a-f0-9]{64}',self.model):raise ValueError('Missing active quality model')
 @contextlib.contextmanager
 def db(self):
  db=sqlite3.connect(self.path,timeout=self.timeout);db.row_factory=sqlite3.Row
  try:yield db
  finally:db.close()
 def queue(self,ids):
  ids=list(dict.fromkeys(i for i in ids if re.fullmatch('[a-f0-9]{24}',i)))[:60];now=time.time()
  with self.db() as db,db:
   db.execute('BEGIN IMMEDIATE')
   pending=db.execute("select count(*) from quality_jobs where model_sha=? and state in ('queued','working')",(self.model,)).fetchone()[0]
   for ident in ids[:max(0,5000-pending)]:db.execute('insert or ignore into quality_jobs(media_id,model_sha,created,updated) values(?,?,?,?)',(ident,self.model,now,now))
 def claim_next(self):
  with self.db() as db,db:
   db.execute('BEGIN IMMEDIATE')
   job=db.execute("select * from quality_jobs where model_sha=? and state in ('queued','failed') and attempts<3 and due<=? order by created limit 1",(self.model,time.time())).fetchone()
   if job:db.execute("update quality_jobs set state='working',attempts=attempts+1,updated=? where media_id=? and model_sha=?",(time.time(),job['media_id'],self.model))
  return job
 def lookup(self,ids,enqueue=False):
  ids=list(dict.fromkeys(ids))
  if not ids:return {}
  if enqueue:self.queue(ids)
  result={ident:{'status':'unscored','experimental':True} for ident in ids}
  with self.db() as db:
   for start in range(0,len(ids),500):
    chunk=ids[start:start+500];placeholders=','.join('?'*len(chunk));args=(*chunk,self.model)
    for row in db.execute('select media_id,state,error from quality_jobs where media_id in ('+placeholders+') and model_sha=?',args):result[row['media_id']]={'status':row['state'],'experimental':True}
    for row in db.execute('select * from quality_scores where media_id in ('+placeholders+') and model_sha=?',args):
     payload=json.loads(row['payload']);result[row['media_id']]={'status':'scored','score':row['score'],'brisque':row['brisque'],'frames':payload.get('frames'),'experimental':True,'assessment':'spatial patch quality; not temporal or aesthetic validation'}
  return result
 def decorate(self,items,enqueue=False):
  scores=self.lookup([i['id'] for i in items],enqueue)
  for item in items:item['quality']=scores[item['id']]
  return items
 def stats(self):
  with self.db() as db:
   scored=db.execute('select count(*) from quality_scores where model_sha=?',(self.model,)).fetchone()[0];jobs=dict(db.execute('select state,count(*) from quality_jobs where model_sha=? group by state',(self.model,)))
  return {'enabled':True,'experimental':True,'parameters':929893,'model_version':self.model[:12],'scored':scored,'pending':jobs.get('queued',0)+jobs.get('working',0),'failed':jobs.get('failed',0),'assessment':'spatial quality; not human aesthetics or video motion'}
