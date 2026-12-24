"""Federate completed Threads and growing Yappy without rebuilding the Threads index."""
import collections,itertools
from .search import SearchIndex
from .yappy import YappyIndex
from .common import REPO,tokenize
from .quality_store import QualityStore
from .excitement_store import ExcitementStore
class Collection:
 def __init__(self,root,yappy=None,quality=None,excitement=None,kwai=None,pinterest=None):
  self.threads=SearchIndex(root);self.yappy=YappyIndex(yappy) if yappy and yappy.is_file() else None;self.quality=QualityStore(quality) if quality and quality.is_file() else None
  self.kwai=YappyIndex(kwai,'kwai') if kwai and kwai.is_file() else None
  self.pinterest=YappyIndex(pinterest,'pinterest','image') if pinterest and pinterest.is_file() else None
  self.extras={k:v for k,v in [('yappy',self.yappy),('kwai',self.kwai),('pinterest',self.pinterest)] if v}
  self.excitement=ExcitementStore(excitement) if excitement and excitement.is_file() else None
 def stats(self):
  base=self.threads.stats();counts=collections.Counter(base['counts']);categories=collections.Counter(base['categories']);total=base['total'];sources={'threads':{'total':total,'complete':True}}
  for name in ('yappy','kwai','pinterest'):
   idx=self.extras.get(name);extra=idx.stats() if idx else {'total':0,'counts':{},'categories':{},'last_checked':None,'target':100000,'complete':False}
   total+=extra['total'];counts.update(extra['counts']);categories.update(extra['categories']);sources[name]={k:extra[k] for k in ('total','target','complete','last_checked')}
  return {**base,'total':total,'counts':dict(counts),'categories':dict(categories),'sources':sources,'refresh_interval_seconds':3600,'quality':self.quality.stats() if self.quality else {'enabled':False},'excitement':self.excitement.stats() if self.excitement else {'enabled':False}}
 def media(self,opaque):
  row=self.threads.media(opaque)
  if row:return {**dict(row),'repository':REPO,'revision':self.threads.manifest['revision']}
  for name,index in self.extras.items():
   row=index.media(opaque)
   if row:return {**row,'repository':'teamsleeping/'+{'yappy':'Yappy-100K','kwai':'Kwai-100K','pinterest':'Pinterest-100K'}[name]}
  return None
 def suggest(self,query,kind='all',source='all'):
  indexes={'threads':self.threads,**self.extras};results=[idx.suggest(query,kind) for name,idx in indexes.items() if source in ('all',name)]
  return list(dict.fromkeys(x for group in itertools.zip_longest(*results) for x in group if x))[:8]
 def union(self,columns='opaque,kind,caption,category,width,height,duration,published,likes'):
  db=self.threads.db();table='select '+columns+",'threads' as origin from main.media"
  for name,index in self.extras.items():
   flag=name+'_attached'
   if not getattr(self.threads.local,flag,False):
    db.execute('attach database ? as '+name,('file:'+str(index.path)+'?mode=ro',));setattr(self.threads.local,flag,True)
   table+=' union all select '+columns+",'"+name+"' as origin from "+name+'.media'
  return table
 def browse(self,kind,category,sort,page,size):
  db=self.threads.db()
  union=self.union()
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
  if not getattr(self.threads.local,'quality_attached',False):
   db.execute('attach database ? as qualitydb',('file:'+str(self.quality.path)+'?mode=ro',));self.threads.local.quality_attached=True
  union=self.union()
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
  indexes={'threads':self.threads,**self.extras}
  if source!='all':
   return indexes[source].search(query,kind,category,sort,page,size) if source in indexes else {'items':[],'total':0,'limited':False,'has_more':False}
  if not self.extras:return self.threads.search(query,kind,category,sort,page,size)
  if not tokenize(query):return self.browse(kind,category,sort,page,size)
  end=(page+1)*size;pool=min(end,5000)
  results=[idx.search(query,kind,category,sort,0,pool) for idx in indexes.values()]
  ranked=[(rank,item) for data in results for rank,item in enumerate(data['items'])]
  if sort=='recent':ranked.sort(key=lambda pair:(pair[1]['published'],pair[1]['id']),reverse=True)
  elif sort=='popular':ranked.sort(key=lambda pair:(pair[1]['likes'],pair[1]['id']),reverse=True)
  else:ranked.sort(key=lambda pair:(pair[0],pair[1]['id']))
  total=sum(d['total'] for d in results);return {'items':[item for rank,item in ranked[page*size:end]],'total':total,'limited':any(d['limited'] for d in results),'has_more':end<total}
