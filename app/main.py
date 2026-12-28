"""PopCorn API and same-origin, bounded-memory media streaming. No media cache."""
import asyncio,contextlib,mimetypes,os,re,sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from urllib.parse import quote,urlsplit,urljoin
import httpx
from fastapi import FastAPI,HTTPException,Query,Request
from fastapi.responses import FileResponse,JSONResponse,Response,StreamingResponse,HTMLResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from .collection import Collection
from .common import REPO
from . import seo
ROOT=Path(__file__).resolve().parents[1];INDEX=Path(os.environ.get('POPCORN_INDEX_DIR',ROOT/'data/index'));YAPPY=Path(os.environ.get('POPCORN_YAPPY_DB',ROOT/'data/yappy/catalog.sqlite3'));QUALITY=Path(os.environ['POPCORN_QUALITY_DB']) if os.environ.get('POPCORN_QUALITY_DB') else None
KWAI=Path(os.environ.get('POPCORN_KWAI_DB',ROOT/'data/kwai/catalog.sqlite3'))
EXCITEMENT=Path(os.environ['POPCORN_EXCITEMENT_DB']) if os.environ.get('POPCORN_EXCITEMENT_DB') else None

def allowed_upstream(url):
 p=urlsplit(str(url));host=p.hostname or ''
 return p.scheme=='https' and not p.username and not p.password and not p.port and (host=='huggingface.co' or host.endswith('.huggingface.co') or host.endswith('.hf.co'))
def bounded_range(value,video):
 if not value:return 'bytes=0-8388607' if video else None
 if len(value)>100:raise HTTPException(416,'Unsupported byte range')
 m=re.fullmatch(r'bytes=(\d*)-(\d*)',value)
 if not m or not any(m.groups()):raise HTTPException(416,'Unsupported byte range')
 a,b=m.groups()
 if not a:return 'bytes=-'+str(min(int(b),8388608))
 start=int(a);end=min(int(b),start+8388607) if b else start+8388607
 if end<start:raise HTTPException(416,'Invalid byte range')
 return f'bytes={start}-{end}'
@asynccontextmanager
async def lifespan(app):
 app.state.index=Collection(INDEX,YAPPY,QUALITY,EXCITEMENT,kwai=KWAI);app.state.client=httpx.AsyncClient(timeout=httpx.Timeout(30,connect=10),limits=httpx.Limits(max_connections=40,max_keepalive_connections=20),follow_redirects=False)
 socket=os.environ.get('POPCORN_RESOLVER_SOCKET')
 app.state.resolver=httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=socket),timeout=30) if socket else None
 app.state.media_slots=asyncio.Semaphore(32);app.state.search_slots=asyncio.Semaphore(3)
 yield
 await app.state.client.aclose()
 if app.state.resolver is not None:await app.state.resolver.aclose()
app=FastAPI(title='PopCorn',docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
@app.middleware('http')
async def headers(request,call_next):
 response=await call_next(request)
 if request.url.path.startswith(('/api/','/media/')) or response.status_code>=400:response.headers['X-Robots-Tag']='noindex, follow'
 if request.url.path.startswith('/media/') and re.fullmatch('[a-f0-9]{24}',request.url.path.rsplit('/',1)[-1]):response.headers['Link']='<'+seo.BASE+'/view/'+request.url.path.rsplit('/',1)[-1]+'>; rel="canonical"'
 response.headers['X-Content-Type-Options']='nosniff';response.headers['Referrer-Policy']='no-referrer'
 response.headers['Content-Security-Policy']="default-src 'self'; img-src 'self' data:; media-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
 return response
@app.get('/api/health')
def health(request:Request):return {'status':'ok','indexed':request.app.state.index.stats()['total']}
@app.get('/api/stats')
def stats(request:Request):return request.app.state.index.stats()
@app.get('/api/search')
async def search(request:Request,q:str=Query('',max_length=160),kind:Literal['all','image','video']='all',category:str=Query('',max_length=80),sort:Literal['relevance','recent','popular','quality']='relevance',page:int=Query(0,ge=0,le=20000),size:int=Query(30,ge=1,le=60),source:Literal['all','threads','yappy','kwai']='all'):
 async with request.app.state.search_slots:
  data=await run_in_threadpool(request.app.state.index.search,q,kind,category,sort,page,size,source)
  if request.app.state.index.quality:
   try:await run_in_threadpool(request.app.state.index.quality.decorate,data['items'],True)
   except sqlite3.Error:await run_in_threadpool(request.app.state.index.quality.decorate,data['items'],False)
   data['quality']=request.app.state.index.quality.stats()
  return data
@app.get('/api/suggest')
def suggest(request:Request,q:str=Query('',min_length=2,max_length=100),kind:Literal['all','image','video']='all',source:Literal['all','threads','yappy','kwai']='all'):return {'suggestions':request.app.state.index.suggest(q,kind,source)}
@app.get('/api/quality')
def quality_lookup(request:Request,ids:str=Query('',max_length=1500)):
 store=request.app.state.index.quality
 if not store:return {'items':{},'enabled':False}
 values=ids.split(',') if ids else []
 if len(values)>60 or any(not re.fullmatch('[a-f0-9]{24}',i) for i in values):raise HTTPException(422,'Invalid media identifiers')
 return {'items':store.lookup(values),'enabled':True,'stats':store.stats()}
@app.get('/api/quality/{opaque}')
def quality_item(opaque:str,request:Request):
 if not re.fullmatch('[a-f0-9]{24}',opaque) or request.app.state.index.media(opaque) is None:raise HTTPException(404,'Media not found')
 store=request.app.state.index.quality
 if not store:return {'status':'disabled'}
 return store.lookup([opaque],True)[opaque]
@app.api_route('/media/{opaque}',methods=['GET','HEAD'])
async def media(opaque:str,request:Request):
 if not re.fullmatch(r'[a-f0-9]{24}',opaque):raise HTTPException(404,'Media not found')
 row=await run_in_threadpool(request.app.state.index.media,opaque)
 if row is None:raise HTTPException(404,'Media not found')
 video=row['kind']=='video';method=request.method;byte_range=bounded_range(request.headers.get('range'),video) if method=='GET' else None
 revision=row['revision'];repository=row['repository'];url=f'https://huggingface.co/datasets/{repository}/resolve/{revision}/'+quote(row['path'],safe='/')
 if not allowed_upstream(url):raise HTTPException(502,'Media unavailable')
 try:await asyncio.wait_for(request.app.state.media_slots.acquire(),timeout=3)
 except asyncio.TimeoutError:raise HTTPException(503,'Media is busy; please retry')
 upstream=None;released=False
 def release_slot():
  nonlocal released
  if not released:request.app.state.media_slots.release();released=True
 try:
  if request.app.state.resolver is not None:
   resolved=await request.app.state.resolver.post('http://resolver/resolve',json={'id':opaque})
   if resolved.status_code!=200:raise HTTPException(503,'Media temporarily unavailable')
   url=resolved.json().get('url','')
   if not allowed_upstream(url):raise HTTPException(502,'Media unavailable')
  upstream_headers={'User-Agent':'PopCorn/1.0','Accept-Encoding':'identity'}
  if byte_range:upstream_headers['Range']=byte_range
  for _ in range(6):
   upstream=await request.app.state.client.send(request.app.state.client.build_request(method,url,headers=upstream_headers),stream=True)
   if upstream.status_code not in (301,302,303,307,308):break
   nxt=urljoin(url,upstream.headers.get('location',''));await upstream.aclose();upstream=None
   if not allowed_upstream(nxt):raise HTTPException(502,'Media unavailable')
   url=nxt
  if upstream is None or upstream.status_code in (301,302,303,307,308):raise HTTPException(502,'Media unavailable')
  if upstream.status_code not in (200,206):
   status=upstream.status_code
   if status==416:raise HTTPException(416,'Byte range unavailable')
   raise HTTPException(404 if status in (404,410) else 503 if status==429 else 502,'Media unavailable')
  length=int(upstream.headers.get('content-length','0'))
  if method=='GET' and length>(8388608 if video else 64*1024**2):raise HTTPException(502,'Media response exceeds transfer limit')
  if method=='GET' and video and byte_range and upstream.status_code!=206:raise HTTPException(502,'Byte-range playback unavailable')
  mime=mimetypes.guess_type(row['path'])[0] or ('video/mp4' if video else 'image/jpeg')
  safe_headers={k:v for k,v in upstream.headers.items() if k.lower() in ('content-length','content-range','accept-ranges','etag','last-modified')}
  safe_headers.update({'Content-Type':mime,'Cache-Control':'private, no-store','Content-Disposition':'inline','X-Content-Type-Options':'nosniff'})
  if method=='HEAD':
   status=upstream.status_code;await upstream.aclose();release_slot();return Response(status_code=status,headers=safe_headers)
  async def chunks():
   try:
    total=0
    async for chunk in upstream.aiter_raw(65536):
     total+=len(chunk)
     if total>(8388608 if video else 64*1024**2):break
     yield chunk
   finally:
    try:await asyncio.shield(upstream.aclose())
    finally:release_slot()
  return StreamingResponse(chunks(),status_code=upstream.status_code,headers=safe_headers,media_type=mime)
 except Exception as error:
  if upstream is not None:await upstream.aclose()
  release_slot()
  if isinstance(error,HTTPException):raise
  raise HTTPException(502,'Media temporarily unavailable') from None
@app.get('/',response_class=HTMLResponse)
def homepage(request:Request):return HTMLResponse(seo.root_page((ROOT/'web/index.html').read_text(),request.app.state.index,request.query_params))
@app.get('/robots.txt')
def robots():return Response('User-agent: *\nAllow: /\nSitemap: '+seo.BASE+'/sitemap.xml\n',media_type='text/plain')
@app.get('/sitemap.xml')
def sitemap(request:Request):return Response(seo.sitemap_index(request.app.state.index),media_type='application/xml',headers={'Cache-Control':'public, max-age=300'})
@app.get('/sitemaps/pages.xml')
def pages_sitemap(request:Request):return Response(seo.pages_sitemap(request.app.state.index),media_type='application/xml')
@app.get('/sitemaps/items-{page}.xml')
def item_sitemap(page:int,request:Request):
 if page<1 or page>(request.app.state.index.stats()['total']+seo.SITEMAP_SIZE-1)//seo.SITEMAP_SIZE:raise HTTPException(404,'Sitemap not found')
 ids=seo.sitemap_rows(request.app.state.index,(page-1)*seo.SITEMAP_SIZE,seo.SITEMAP_SIZE)
 if not ids:raise HTTPException(404,'Sitemap not found')
 return Response(seo.urlset([seo.BASE+'/view/'+ident for ident in ids]),media_type='application/xml',headers={'Cache-Control':'public, max-age=300'})
@app.get('/browse/{slug}',response_class=HTMLResponse)
def browse(slug:str,request:Request,page:int=Query(1,ge=1,le=20000)):
 document=seo.browse_page(request.app.state.index,slug,page)
 if document is None:raise HTTPException(404,'Collection page not found')
 return HTMLResponse(document)
@app.get('/topics/{slug}',response_class=HTMLResponse)
def topic(slug:str,request:Request,page:int=Query(1,ge=1,le=20000)):
 document=seo.browse_page(request.app.state.index,slug,page,topic=True)
 if document is None:raise HTTPException(404,'Topic page not found')
 return HTMLResponse(document)
@app.get('/view/{opaque}',response_class=HTMLResponse)
def view(opaque:str,request:Request):
 if not re.fullmatch('[a-f0-9]{24}',opaque):raise HTTPException(404,'Media page not found')
 document=seo.view_page(request.app.state.index,opaque)
 if document is None:raise HTTPException(404,'Media page not found')
 return HTMLResponse(document)
app.mount('/assets',StaticFiles(directory=ROOT/'web'),name='assets')
