"""Read-only queries over the independently refreshed Yappy metadata database."""
import contextlib,json,sqlite3
from .common import tokenize
class YappyIndex:
 def __init__(self,path,source='yappy',kind='video'):self.path=path;self.source=source;self.kind=kind
 @contextlib.contextmanager
 def db(self):
  db=sqlite3.connect('file:'+str(self.path)+'?mode=ro',uri=True,timeout=10);db.row_factory=sqlite3.Row;db.execute('begin')
  try:yield db
  finally:db.close()
 def stats(self):
  with self.db() as db:
   total=db.execute('select count(*) from media').fetchone()[0];row=db.execute("select value from state where key='refresh'").fetchone();refresh=json.loads(row[0]) if row else {}
   return {'total':total,'counts':{self.kind:total},'categories':dict(db.execute('select category,count(*) from media group by category')),'last_checked':refresh.get('last_checked'),'target':100000,'complete':total>=100000}
 def media(self,opaque):
  with self.db() as db:
   row=db.execute('select * from media where opaque=?',(opaque,)).fetchone()
   return dict(row) if row else None
 def public(self,row):
  return {'id':row['opaque'],'type':row['kind'],'source':self.source,'caption':row['caption'],'category':row['category'],'width':row['width'],'height':row['height'],'duration':row['duration'],'published':row['published'],'likes':row['likes'],'media_url':'/media/'+row['opaque']}
 def suggest(self,query,kind='all'):
  if kind not in ('all',self.kind):return []
  words=tokenize(query)
  if not words:return []
  prefix=words[-1]
  with self.db() as db:
   rows=db.execute('select term,doc from vocab where term>=? and term<? limit 128',(prefix,prefix+'\uffff')).fetchall()
  return [r[0] for r in sorted(rows,key=lambda r:(-r[1],r[0]))[:8]]
 def search(self,query='',kind='all',category='',sort='relevance',page=0,size=30):
  if kind not in ('all',self.kind):return {'items':[],'total':0,'limited':False,'has_more':False}
  conditions=[];params=[];words=list(dict.fromkeys(tokenize(query)))[:8];table='media m'
  if category:conditions.append('m.category=?');params.append(category)
  if words:
   table+=' join search on search.rowid=m.id';conditions.append('search match ?');params.append(' AND '.join('"'+w+'"'+('*' if i==len(words)-1 else '') for i,w in enumerate(words)))
  where=' where '+' and '.join(conditions) if conditions else ''
  order={'recent':'m.published desc,m.opaque','popular':'m.likes desc,m.opaque'}.get(sort,'bm25(search),m.opaque' if words else 'm.opaque')
  with self.db() as db:
   total=db.execute('select count(*) from (select m.id from '+table+where+(' limit 5001' if words else '')+')',params).fetchone()[0]
   limited=bool(words and total>5000);total=min(total,5000) if words else total
   offset=page*size;requested=size;size=min(size,max(0,total-offset))
   rows=db.execute('select m.* from '+table+where+' order by '+order+' limit ? offset ?',(*params,size,offset)).fetchall() if size else []
  return {'items':[self.public(r) for r in rows],'total':total,'limited':limited,'has_more':offset+requested<total}
