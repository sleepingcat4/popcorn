"""Federate completed Threads and growing Yappy without rebuilding the Threads index."""
import collections,itertools
from .search import SearchIndex
from .yappy import YappyIndex
from .common import REPO,tokenize
from .quality_store import QualityStore
from .excitement_store import ExcitementStore
class Collection:
 def __init__(self,root,yappy=None,quality=None,excitement=None):
  self.threads=SearchIndex(root);self.yappy=YappyIndex(yappy) if yappy and yappy.is_file() else None;self.quality=QualityStore(quality) if quality and quality.is_file() else None
  self.excitement=ExcitementStore(excitement) if excitement and excitement.is_file() else None
 def stats(self):
  base=self.threads.stats();extra=self.yappy.stats() if self.yappy else {'total':0,'counts':{},'categories':{},'last_checked':None,'target':100000,'complete':False}
  counts=dict(collections.Counter(base['counts'])+collections.Counter(extra['counts']));categories=dict(collections.Counter(base['categories'])+collections.Counter(extra['categories']))
  return {**base,'total':base['total']+extra['total'],'counts':counts,'categories':categories,'sources':{'threads':{'total':base['total'],'complete':True},'yappy':{k:extra[k] for k in ('total','target','complete','last_checked')}},'refresh_interval_seconds':3600,'quality':self.quality.stats() if self.quality else {'enabled':False},'excitement':self.excitement.stats() if self.excitement else {'enabled':False}}
 def media(self,opaque):
  row=self.threads.media(opaque)
  if row:return {**dict(row),'repository':REPO,'revision':self.threads.manifest['revision']}
  row=self.yappy.media(opaque) if self.yappy else None
  return {**row,'repository':'teamsleeping/Yappy-100K'} if row else None
 def suggest(self,query,kind='all',source='all'):
  a=self.threads.suggest(query,kind) if source!='yappy' else [];b=self.yappy.suggest(query,kind) if self.yappy and source!='threads' else []
  return list(dict.fromkeys(x for pair in itertools.zip_longest(a,b) for x in pair if x))[:8]
 def browse(self,kind,category,sort,page,size):
  db=self.threads.db()
  if not getattr(self.threads.local,'yappy_attached',False):
   db.execute('attach database ? as yappy',('file:'+str(self.yappy.path)+'?mode=ro',));self.threads.local.yappy_attached=True
  columns='opaque,kind,caption,category,width,height,duration,published,likes'
  union="select "+columns+",'threads' as origin from main.media union all select "+columns+",'yappy' as origin from yappy.media"
  conditions=[];params=[]
  if kind!='all':conditions.append('kind=?');params.append(kind)
  if category:conditions.append('category=?');params.append(category)
  where=' where '+' and '.join(conditions) if conditions else '';table='('+union+')'
  total=db.execute('select count(*) from '+table+where,params).fetchone()[0]
  order={'recent':'published desc,opaque','popular':'likes desc,opaque'}.get(sort,'opaque')
  rows=db.execute('select * from '+table+where+' order by '+order+' limit ? offset ?',(*params,size,page*size)).fetchall()
  items=[{'id':r['opaque'],'type':r['kind'],'source':r['origin'],**{k:r[k] for k in ('caption','category','width','height','duration','published','likes')},'media_url':'/media/'+r['opaque']} for r in rows]
  return {'items':items,'total':total,'limited':False,'has_more':(page+1)*size<total}
 def quality_browse(self,kind,category,page,size,source):
  db=self.threads.db();columns='opaque,kind,caption,category,width,height,duration,published,likes'
  if self.yappy and not getattr(self.threads.local,'yappy_attached',False):
   db.execute('attach database ? as yappy',('file:'+str(self.yappy.path)+'?mode=ro',));self.threads.local.yappy_attached=True
  if not getattr(self.threads.local,'quality_attached',False):
   db.execute('attach database ? as qualitydb',('file:'+str(self.quality.path)+'?mode=ro',));self.threads.local.quality_attached=True
  union="select "+columns+",'threads' as origin from main.media"
  if self.yappy:union+=" union all select "+columns+",'yappy' as origin from yappy.media"
  conditions=[];params=[]
  if kind!='all':conditions.append('m.kind=?');params.append(kind)
  if category:conditions.append('m.category=?');params.append(category)
  if source!='all':conditions.append('m.origin=?');params.append(source)
  where=' where '+' and '.join(conditions) if conditions else '';table='('+union+') m'
  total=db.execute('select count(*) from '+table+where,params).fetchone()[0]
  rows=db.execute('select m.* from '+table+' left join qualitydb.quality_scores q on q.media_id=m.opaque and q.model_sha=?'+where+' order by q.score desc,m.opaque limit ? offset ?',(self.quality.model,*params,size,page*size)).fetchall()
  items=[{'id':r['opaque'],'type':r['kind'],'source':r['origin'],**{k:r[k] for k in ('caption','category','width','height','duration','published','likes')},'media_url':'/media/'+r['opaque']} for r in rows]
  self.quality.decorate(items)
  return {'items':items,'total':total,'limited':False,'has_more':(page+1)*size<total}
 def search(self,query='',kind='all',category='',sort='relevance',page=0,size=30,source='all'):
  if category=='exciting':
   return self.excitement.search(self,query,kind,sort,page,size,source) if self.excitement else {'items':[],'total':0,'limited':False,'has_more':False}
  if sort=='quality':
   if self.quality:
    if not tokenize(query):return self.quality_browse(kind,category,page,size,source)
    data=self.search(query,kind,category,'relevance',0,5000,source);items=data['items'];self.quality.decorate(items)
    items.sort(key=lambda i:(i['quality']['status']=='scored',i['quality'].get('score',-1)),reverse=True)
    total=len(items);return {'items':items[page*size:(page+1)*size],'total':total,'limited':data['limited'] or data['total']>total,'has_more':(page+1)*size<total}
   sort='relevance'
  if source=='threads' or not self.yappy:
   return self.threads.search(query,kind,category,sort,page,size) if source!='yappy' else {'items':[],'total':0,'limited':False,'has_more':False}
  if source=='yappy':return self.yappy.search(query,kind,category,sort,page,size)
  if not tokenize(query):return self.browse(kind,category,sort,page,size)
  end=(page+1)*size;pool=min(end,5000)
  a=self.threads.search(query,kind,category,sort,0,pool);b=self.yappy.search(query,kind,category,sort,0,pool)
  ranked=[(rank,item) for data in (a,b) for rank,item in enumerate(data['items'])]
  if sort=='recent':ranked.sort(key=lambda pair:(pair[1]['published'],pair[1]['id']),reverse=True)
  elif sort=='popular':ranked.sort(key=lambda pair:(pair[1]['likes'],pair[1]['id']),reverse=True)
  else:ranked.sort(key=lambda pair:(pair[0],pair[1]['id']))
  total=a['total']+b['total'];return {'items':[item for rank,item in ranked[page*size:end]],'total':total,'limited':a['limited'] or b['limited'],'has_more':end<total}
