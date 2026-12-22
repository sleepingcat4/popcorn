"""Memory-mapped MARISA vocabulary and posting lists with bounded BM25 ranking."""
import collections,functools,heapq,itertools,json,math,mmap,sqlite3,struct,threading
from pathlib import Path
import marisa_trie
from .common import tokenize
class SearchIndex:
 def __init__(self,root):
  self.root=Path(root);self.manifest=json.loads((self.root/'manifest.json').read_text());self.trie=marisa_trie.RecordTrie('<QI').mmap(str(self.root/'terms.marisa'))
  self.file=(self.root/'postings.bin').open('rb');self.postings=mmap.mmap(self.file.fileno(),0,access=mmap.ACCESS_READ) if self.file.seek(0,2) else None
  self.local=threading.local()
 def db(self):
  if not hasattr(self.local,'db'):
   db=sqlite3.connect('file:'+str(self.root/'catalog.sqlite3')+'?mode=ro&immutable=1',uri=True);db.row_factory=sqlite3.Row;db.execute('pragma cache_size=-1024');self.local.db=db
  return self.local.db
 def media(self,opaque):return self.db().execute('select * from media where opaque=?',(opaque,)).fetchone()
 def public(self,row):
  return {'id':row['opaque'],'type':row['kind'],'caption':row['caption'],'author':row['author'],'category':row['category'],'width':row['width'],'height':row['height'],'duration':row['duration'],'published':row['published'],'source_url':row['source_url'],'media_url':'/media/'+row['opaque']}
 def stats(self):return {k:self.manifest[k] for k in ('total','counts','categories','built_at')}
 def suggest(self,query,kind='all'):
  words=tokenize(query)
  if not words:return []
  prefix=words[-1];found=collections.Counter();kinds=('image','video') if kind=='all' else (kind,)
  for media_kind in kinds:
   for key in itertools.islice(self.trie.iterkeys(media_kind+'|'+prefix),100):
    term=key.split('|',1)[1];found[term]+=self.trie[key][0][1]
  return [term for term,_ in found.most_common(8)]
 @functools.lru_cache(maxsize=48)
 def ranked(self,query,kind):
  words=list(dict.fromkeys(tokenize(query)))[:8];kinds=('image','video') if kind=='all' else (kind,);scores=collections.defaultdict(float);masks=collections.defaultdict(int);limited=False;budget=200000
  n=sum(self.manifest['counts'].get(k,0) for k in kinds);average=self.manifest['average_length'] if kind=='all' else self.manifest.get('average_lengths',{}).get(kind,self.manifest['average_length'])
  # Document lengths are compact integers read once per candidate in batches.
  raw=collections.defaultdict(list)
  for position,word in enumerate(words):
   expansions=[];kind_budgets={k:200000//max(1,len(words))//len(kinds) for k in kinds}
   for media_kind in kinds:
    if position==len(words)-1:
     keys=list(itertools.islice(self.trie.iterkeys(media_kind+'|'+word),65));limited|=len(keys)>64;keys=keys[:64]
    else:keys=[media_kind+'|'+word] if media_kind+'|'+word in self.trie else []
    expansions.extend(keys)
   counts=collections.Counter()
   for key in expansions:counts[key.split('|',1)[1]]+=self.trie[key][0][1]
   for key in expansions:
    offset,df=self.trie[key][0];media_kind=key.split('|',1)[0];take=min(df,50000,max(0,kind_budgets[media_kind]));kind_budgets[media_kind]-=take;limited|=take<df
    idf=math.log(1+(n-min(n,counts[key.split('|',1)[1]])+.5)/(min(n,counts[key.split('|',1)[1]])+.5))
    for i in range(take):
     doc,tf=struct.unpack_from('<IH',self.postings,offset+i*6);raw[doc].append((position,tf,idf));masks[doc]|=1<<position
  needed=(1<<len(words))-1;ids=[ident for ident in raw if masks[ident]==needed]
  for start in range(0,len(ids),800):
   chunk=ids[start:start+800]
   for row in self.db().execute('select id,length from media where id in ('+','.join('?'*len(chunk))+')',chunk):
    denom=1.2*(.25+.75*row['length']/max(1,average));per_slot={}
    for pos,tf,idf in raw[row['id']]:per_slot[pos]=max(per_slot.get(pos,0),idf*tf*2.2/(tf+denom))
    scores[row['id']]=sum(per_slot.values())
  result=heapq.nlargest(5000,scores.items(),key=lambda item:(item[1],-item[0]));limited|=len(scores)>5000
  return result,limited
 def search(self,query='',kind='all',category='',sort='relevance',page=0,size=30):
  db=self.db();where=[];params=[]
  if kind!='all':where.append('kind=?');params.append(kind)
  if category:where.append('category=?');params.append(category)
  filtered=' where '+' and '.join(where) if where else ''
  if not tokenize(query):
   order={'recent':'published desc,opaque','popular':'likes desc,opaque'}.get(sort,'opaque')
   rows=db.execute('select * from media'+filtered+' order by '+order+' limit ? offset ?',(*params,size,page*size)).fetchall();total=db.execute('select count(*) from media'+filtered,params).fetchone()[0]
   return {'items':[self.public(r) for r in rows],'total':total,'has_more':(page+1)*size<total,'limited':False}
  ranked,limited=self.ranked(query,kind);weights=dict(ranked);rows=[]
  for start in range(0,len(ranked),800):
   chunk=[ident for ident,_ in ranked[start:start+800]];condition=(' and ' if filtered else ' where ')+'id in ('+','.join('?'*len(chunk))+')'
   rows.extend(db.execute('select * from media'+filtered+condition,(*params,*chunk)).fetchall())
  if sort=='recent':rows.sort(key=lambda r:(r['published'],r['opaque']),reverse=True)
  elif sort=='popular':rows.sort(key=lambda r:(r['likes'],r['opaque']),reverse=True)
  else:rows.sort(key=lambda r:(weights[r['id']],-r['id']),reverse=True)
  subset=rows[page*size:(page+1)*size]
  return {'items':[self.public(r) for r in subset],'total':len(rows),'has_more':(page+1)*size<len(rows),'limited':limited}
