"""Read-only, site-specific annotations; original dataset categories stay intact."""
import contextlib,re,sqlite3
from pathlib import Path
from .common import tokenize

def initialize(path,version,threshold):
    path.parent.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(path) as db:
        db.executescript('''CREATE TABLE IF NOT EXISTS excitement_scores(
          media_id TEXT,model_sha TEXT,score REAL,exciting INTEGER,payload TEXT,created REAL,
          PRIMARY KEY(media_id,model_sha));
          CREATE INDEX IF NOT EXISTS excitement_rank ON excitement_scores(model_sha,exciting,score DESC);
          CREATE TABLE IF NOT EXISTS excitement_meta(key TEXT PRIMARY KEY,value TEXT);''')
        db.executemany('insert or replace into excitement_meta values(?,?)',[('active_model',version),('threshold',str(threshold))])

class ExcitementStore:
    def __init__(self,path):
        self.path=path
        with self.db() as db:meta=dict(db.execute('select key,value from excitement_meta'))
        self.model=meta.get('active_model','');self.enabled=meta.get('release_enabled')=='true'
        if not re.fullmatch('[a-f0-9]{64}',self.model):raise ValueError('Missing excitement model version')

    @contextlib.contextmanager
    def db(self):
        db=sqlite3.connect('file:'+str(self.path)+'?mode=ro',uri=True,timeout=2);db.row_factory=sqlite3.Row
        try:yield db
        finally:db.close()

    def stats(self):
        with self.db() as db:
            scored,positive=db.execute('select count(*),coalesce(sum(exciting),0) from excitement_scores where model_sha=?',(self.model,)).fetchone()
        return {'enabled':self.enabled,'experimental':True,'parameters':98177,'scored':scored,'exciting':positive,
            'assessment':'apparent visual energy/drama in sampled frames; not temporal analysis or human ratings'}

    def search(self,collection,query,kind,sort,page,size,source):
        if not self.enabled:return {'items':[],'total':0,'limited':False,'has_more':False}
        db=collection.threads.db()
        if not getattr(collection.threads.local,'excitement_attached',False):
            db.execute('attach database ? as excitementdb',('file:'+str(self.path)+'?mode=ro',));collection.threads.local.excitement_attached=True
        if collection.yappy and not getattr(collection.threads.local,'yappy_attached',False):
            db.execute('attach database ? as yappy',('file:'+str(collection.yappy.path)+'?mode=ro',));collection.threads.local.yappy_attached=True
        columns='opaque,kind,caption,category,width,height,duration,published,likes'
        union='select '+columns+",'threads' as origin from main.media"
        if collection.yappy:union+=' union all select '+columns+",'yappy' as origin from yappy.media"
        clauses=['e.model_sha=?','e.exciting=1'];params=[self.model]
        if kind!='all':clauses.append('m.kind=?');params.append(kind)
        if source!='all':clauses.append('m.origin=?');params.append(source)
        order={'recent':'m.published desc','popular':'m.likes desc'}.get(sort,'e.score desc')
        quality_join=''
        if sort=='quality' and collection.quality:
            if not getattr(collection.threads.local,'quality_attached',False):
                db.execute('attach database ? as qualitydb',('file:'+str(collection.quality.path)+'?mode=ro',));collection.threads.local.quality_attached=True
            quality_join=' left join qualitydb.quality_scores q on q.media_id=m.opaque and q.model_sha=?'
            params=[collection.quality.model,*params];order='q.score desc,e.score desc'
        rows=db.execute('select m.*,e.score as excitement_score from ('+union+') m join excitementdb.excitement_scores e on m.opaque=e.media_id'+quality_join+' where '+' and '.join(clauses)+' order by '+order+',m.opaque limit 5001',params).fetchall()
        limited=len(rows)>5000;rows=rows[:5000];terms=tokenize(query)
        if terms:
            rows=[r for r in rows if all(any(word.startswith(term) if n==len(terms)-1 else word==term for word in tokenize(r['caption']+' '+r['category'])) for n,term in enumerate(terms))]
        total=len(rows);items=[]
        for r in rows[page*size:(page+1)*size]:
            items.append({'id':r['opaque'],'type':r['kind'],'source':r['origin'],**{k:r[k] for k in ('caption','category','width','height','duration','published','likes')},
                'media_url':'/media/'+r['opaque'],'excitement':{'score':r['excitement_score'],'experimental':True}})
        return {'items':items,'total':total,'limited':limited,'has_more':(page+1)*size<total}
