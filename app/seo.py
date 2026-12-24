"""The same server-rendered, crawlable public content for humans and crawlers."""
import datetime,html,json,math,re
from urllib.parse import urlencode
from xml.sax.saxutils import escape as xml_escape
BASE='https://pop-corn.sleeping-ai.com'
SITEMAP_SIZE=10000
COLLECTIONS={'images':('Images','image','all'),'videos':('Videos','video','all'),'threads':('Threads collection','all','threads'),'yappy':('Yappy videos','video','yappy'),'kwai':('Kwai videos','video','kwai'),'pinterest':('Pinterest images','image','pinterest')}
def e(value):return html.escape(str(value or ''),quote=True)
def nice(value):return str(value).replace('_',' ').replace('-',' ').title()
def topic_counts(index):
 stats=index.stats();counts=dict(stats['categories']);excitement=stats.get('excitement',{})
 if excitement.get('enabled') and excitement.get('exciting',0)>0:counts['exciting']=excitement['exciting']
 return counts
def title_for(item):
 caption=' '.join((item.get('caption') or '').split())
 return caption[:90] if caption else ({'yappy':'Yappy','kwai':'Kwai','pinterest':'Pinterest'}.get(item.get('source'),'Threads'))+' '+('video' if item['type']=='video' else 'image')+' · '+item['id'][:8]
def ld_json(value):return json.dumps(value,ensure_ascii=False).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
def duration(value):
 if not value:return ''
 try:value=float(value)
 except (ValueError,TypeError):return ''
 if not math.isfinite(value) or value<=0:return ''
 seconds=round(value);return f'{seconds//60}:{seconds%60:02d}'
def card(item):
 label=title_for(item);url='/view/'+item['id'];source={'yappy':'Yappy','kwai':'Kwai','pinterest':'Pinterest'}.get(item.get('source'),'Threads')
 if item['type']=='image':
  dimensions=''
  if item.get('width') and item.get('height'):dimensions=f' width="{int(item["width"])}" height="{int(item["height"])}"'
  media=f'<img src="{e(item["media_url"])}" alt="{e(label)}" loading="lazy" decoding="async" draggable="false"{dimensions}>'
 else:media=f'<span class="video-preview"><span class="play-symbol" aria-hidden="true">▶</span><span class="video-caption">{e(label)}</span></span><span class="duration">{e(duration(item.get("duration")))}</span>'
 caption=f'<p class="card-caption">{e(item.get("caption"))}</p>' if item.get('caption') else ''
 return f'<article class="media-card"><a class="media-button" href="{url}" aria-label="{e(label)}">{media}</a><div class="card-info">{caption}<span class="card-tag">{source} · {e(nice(item["category"]))}</span><a class="seo-detail-link" href="{url}">View {"video" if item["type"]=="video" else "image"} →</a></div></article>'
def links():
 return '<nav class="crawl-nav" aria-label="Browse collections"><a href="/">Discover</a>'+''.join(f'<a href="/browse/{key}">{e(value[0])}</a>' for key,value in COLLECTIONS.items())+'</nav>'
def topic_links(index):
 counts=topic_counts(index)
 names=sorted((name for name in counts if name!='general' and re.fullmatch('[a-z][a-z0-9_-]{0,60}',name)),key=lambda name:(name!='exciting',-counts[name],name))[:10]
 return '<nav class="crawl-nav" aria-label="Browse topics">'+''.join(f'<a href="/topics/{e(name)}">{e(nice(name))}</a>' for name in names)+'</nav>' if names else ''
def website_schema():
 return {'@context':'https://schema.org','@type':'WebSite','@id':BASE+'/#website','url':BASE+'/','name':'PopCorn','alternateName':'PopCorn by Sleeping AI','inLanguage':'en','publisher':{'@type':'Organization','name':'Sleeping AI','url':'https://www.sleeping-ai.com/'}}
def root_page(template,index,params):
 query=params.get('q','')[:160];kind=params.get('type','all');source=params.get('source','all');category=params.get('topic','')[:80];sort=params.get('sort','relevance')
 if kind not in ('all','image','video'):kind='all'
 if source not in ('all','threads','yappy','kwai','pinterest'):source='all'
 if sort not in ('relevance','recent','popular','quality'):sort='relevance'
 if source=='yappy':
  category=category if category=='exciting' else '';kind='video' if kind=='image' else kind
 data=index.search(query,kind,category,sort,0,30,source)
 rendered=''.join(card(item) for item in data['items'])
 template=template.replace('id="query" name="q"','id="query" name="q" value="'+e(query)+'"')
 result=template.replace('<div id="results" class="masonry"></div>','<div id="results" class="masonry">'+rendered+'</div>')
 result=result.replace('Getting things ready…',f'{data["total"]:,} matching items' if not data['limited'] else 'Top matching items')
 result=result.replace('<section class="results-section"',links()+topic_links(index)+'<section class="results-section"')
 if any(params.get(key) for key in ('q','type','source','topic','sort','page')):result=result.replace('content="index,follow,max-image-preview:large"','content="noindex,follow"')
 result=result.replace('</head>','<link rel="stylesheet" href="/assets/seo.css"><script type="application/ld+json">'+ld_json(website_schema())+'</script></head>')
 result=result.replace('Enable JavaScript to search and explore the media collection.','You can browse collections and open media without JavaScript. Enable it for live search filters.')
 return result
def shell(title,description,path,body,schema=None,noindex=False):
 return f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{e(title)} · PopCorn · Sleeping AI</title><meta name="description" content="{e(description[:180])}"><meta name="robots" content="{'noindex,follow' if noindex else 'index,follow,max-image-preview:large'}"><link rel="canonical" href="{BASE}{e(path)}"><meta property="og:title" content="{e(title)} · PopCorn"><meta property="og:description" content="{e(description[:180])}"><meta property="og:site_name" content="PopCorn"><meta property="og:type" content="website"><meta property="og:url" content="{BASE}{e(path)}"><meta property="og:image" content="{BASE}/assets/popcorn-kernel.png"><link rel="icon" href="/assets/popcorn-kernel.png" type="image/png"><link rel="stylesheet" href="/assets/style.css"><link rel="stylesheet" href="/assets/seo.css"><script src="/assets/viewer.js" defer></script><script type="application/ld+json">{ld_json(schema or website_schema())}</script></head><body><div class="ambient" aria-hidden="true"><i></i><i></i><i></i></div><header class="site-header"><a class="parent-brand" href="https://www.sleeping-ai.com/">Sleeping AI ↗</a><nav aria-label="Collections"><a href="/browse/images">Images</a><a href="/browse/videos">Videos</a></nav></header><main><a class="seo-brand" href="/"><img src="/assets/popcorn-kernel.png" width="64" height="64" alt=""><span>PopCorn</span></a>{links()}{body}</main><footer><span class="footer-brand">PopCorn <span>by Sleeping AI</span></span><p>In-app viewing. Captions and categories are from the source collection.</p><div><a href="mailto:research@sleeping-ai.com">Corrections &amp; removals</a></div></footer></body></html>'''
def browse_page(index,slug,page,topic=False):
 if topic:
  if not re.fullmatch('[a-z][a-z0-9_-]{0,60}',slug) or slug=='general' or slug not in topic_counts(index):return None
  title=nice(slug);kind='all';source='all';category=slug;path='/topics/'+slug
 else:
  if slug not in COLLECTIONS:return None
  title,kind,source=COLLECTIONS[slug];category='';path='/browse/'+slug
 data=index.search('',kind,category,'relevance',page-1,30,source)
 if not data['items'] and page>1:return None
 canonical=path+(f'?page={page}' if page>1 else '')
 pagination='<nav class="pagination" aria-label="Result pages">'
 if page>1:pagination+=f'<a href="{path}{"?page="+str(page-1) if page>2 else ""}">← Previous page</a>'
 pagination+=f'<span>Page {page}</span>'
 if data['has_more']:pagination+=f'<a href="{path}?page={page+1}">Next page →</a>'
 pagination+='</nav>'
 count=f'{data["total"]:,} items'
 if category=='exciting':count+=' · Experimental visual energy/drama from sampled frames; no temporal analysis or human ratings'
 if source in ('yappy','kwai','pinterest'):
  yappy=index.stats()['sources'][source];count+=f' · In progress toward {yappy["target"]:,} {"images" if source=="pinterest" else "videos"} · Refreshes hourly' if not yappy['complete'] else ' · Collection complete'
 topics=''
 if not topic and source!='yappy':topics='<nav class="crawl-nav" aria-label="Source topics">'+''.join(f'<a href="/topics/{e(k)}">{e(nice(k))}</a>' for k in topic_counts(index) if k!='general' and re.fullmatch('[a-z][a-z0-9_-]{0,60}',k))+'</nav>'
 body=f'<section class="seo-heading"><h1>{e(title)}</h1><p>{e(count)}</p><form class="seo-search" action="/" method="get"><label class="sr-only" for="browse-query">Search PopCorn</label><input id="browse-query" name="q" type="search" placeholder="Search captions and topics" maxlength="160" enterkeyhint="search"><button class="outline-button" type="submit">Search</button></form></section>{topics}<section class="masonry" aria-label="Media results">'+''.join(card(i) for i in data['items'])+'</section>'+pagination
 schema={'@context':'https://schema.org','@type':'CollectionPage','name':title,'url':BASE+canonical,'isPartOf':{'@id':BASE+'/#website'},'mainEntity':{'@type':'ItemList','itemListElement':[{'@type':'ListItem','position':(page-1)*30+n+1,'url':BASE+'/view/'+item['id']} for n,item in enumerate(data['items'])]}}
 return shell(title+(f' · Page {page}' if page>1 else ''),f'Browse {title.lower()} on PopCorn. Search images and videos and view them inside Sleeping AI’s discovery collection.',canonical,body,schema)
def view_page(index,opaque):
 row=index.media(opaque)
 if not row:return None
 source={'teamsleeping/Yappy-100K':'yappy','teamsleeping/Kwai-100K':'kwai','teamsleeping/Pinterest-100K':'pinterest'}.get(row['repository'],'threads')
 item={**row,'id':opaque,'type':row['kind'],'source':source};title=title_for(item);media='/media/'+opaque;path='/view/'+opaque
 caption=row['caption'];description=caption or f'View this {row["kind"]} from the {source.title()} collection inside PopCorn.'
 if row['kind']=='image':content=f'<img src="{media}" alt="{e(title)}" draggable="false" decoding="async">'
 else:content=f'<video src="{media}" controls playsinline preload="none" controlslist="nodownload noremoteplayback" disablepictureinpicture disableremoteplayback>Your browser does not support video playback.</video>'
 facts=[]
 if row.get('width') and row.get('height'):facts.append(f'{row["width"]} × {row["height"]}')
 if row.get('duration'):facts.append(duration(row['duration']))
 if row.get('published'):facts.append(row['published'][:10])
 body=f'<article class="seo-item"><div class="seo-media">{content}<span class="viewer-watermark">PopCorn · Sleeping AI</span></div><div class="seo-item-info"><p class="eyebrow">{e(source.title())} · {e(row["kind"].upper())}</p><h1>{e(title)}</h1><p class="seo-caption">{e(caption or "No caption was included in the source metadata.")}</p><p class="facts">{e(" · ".join(facts))}</p><a class="outline-button" href="/browse/{source}">Browse the collection →</a></div></article>'
 if index.quality:
  q=index.quality.lookup([opaque])[opaque]
  text='Experimental technical quality: '+str(round(q['score']))+'/100' if q['status']=='scored' else 'Technical quality has not been scored yet.'
  block=f'<section class="seo-quality"><p id="quality-value">{e(text)}</p><p>Experimental spatial estimate, not a human rating. Video motion and aesthetics are not assessed.</p><button class="outline-button" id="quality-check" data-quality-id="{opaque}">Estimate quality</button></section>'
  body=body.replace('</div></article>',block+'</div></article>')
 schema={'@context':'https://schema.org','@type':'WebPage','name':title,'description':description[:180],'url':BASE+path,'isPartOf':{'@id':BASE+'/#website'}}
 if row['kind']=='image':schema['primaryImageOfPage']={'@type':'ImageObject','contentUrl':BASE+media}
 # Do not invent unique video thumbnails or publish incomplete VideoObject markup.
 return shell(title,description,path,body,schema)
def sitemap_rows(index,offset,limit):
 db=index.threads.db();table=index.union('opaque')
 return [r[0] for r in db.execute('select opaque from ('+table+') order by opaque limit ? offset ?',(limit,offset))]
def sitemap_index(index):
 count=math.ceil(index.stats()['total']/SITEMAP_SIZE);urls=[BASE+'/sitemaps/pages.xml']+[BASE+f'/sitemaps/items-{n}.xml' for n in range(1,count+1)]
 return '<?xml version="1.0" encoding="UTF-8"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<sitemap><loc>'+xml_escape(url)+'</loc></sitemap>' for url in urls)+'</sitemapindex>'
def urlset(urls):return '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join('<url><loc>'+xml_escape(url)+'</loc></url>' for url in urls)+'</urlset>'
def pages_sitemap(index):
 return urlset([BASE+'/']+[BASE+'/browse/'+k for k in COLLECTIONS]+[BASE+'/topics/'+k for k in topic_counts(index) if k!='general' and re.fullmatch('[a-z][a-z0-9_-]{0,60}',k)])
