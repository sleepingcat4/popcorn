#!/usr/bin/env python3
"""Root-managed, unprivileged UDS resolver. HF credentials never leave this process."""
import collections,http.server,json,os,re,socketserver,sqlite3,time,threading
from pathlib import Path
from urllib.parse import quote,urlsplit,urljoin
from urllib.request import build_opener,HTTPRedirectHandler,Request
from urllib.error import HTTPError
PINTEREST=Path('/opt/popcorn/data/pinterest/catalog.sqlite3')
KWAI=Path('/opt/popcorn/data/kwai/catalog.sqlite3')
YAPPY=Path('/opt/popcorn/data/yappy/catalog.sqlite3')
ROOT=Path('/opt/popcorn/data/index');SOCKET='/run/popcorn-resolver/resolve.sock'
class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None

def allowed(url):
 p=urlsplit(url);h=p.hostname or ''
 return p.scheme=='https' and not p.username and not p.password and not p.port and (h=='huggingface.co' or h.endswith('.huggingface.co') or h.endswith('.hf.co'))
class Resolver:
 def __init__(self):
  self.db_uri='file:'+str(ROOT/'catalog.sqlite3')+'?mode=ro&immutable=1'
  manifest=json.loads((ROOT/'manifest.json').read_text());self.revision=manifest['revision'];self.repo=manifest['repository']
  if self.repo!='teamsleeping/Threads-200K' or not re.fullmatch('[a-f0-9]{40}',self.revision):raise ValueError('Unexpected source identity')
  self.token=(Path(os.environ['CREDENTIALS_DIRECTORY'])/'hf-token').read_text().strip();self.cache=collections.OrderedDict();self.lock=threading.RLock();self.fetch_slots=threading.BoundedSemaphore(4)
 def resolve(self,ident):
  if not re.fullmatch('[a-f0-9]{24}',ident):raise ValueError('Invalid identifier')
  with self.lock:
   if ident in self.cache:
    stamp,url=self.cache[ident]
    if stamp>time.time():self.cache.move_to_end(ident);return url
    del self.cache[ident]
  db=sqlite3.connect(self.db_uri,uri=True)
  try:row=db.execute('select path from media where opaque=?',(ident,)).fetchone()
  finally:db.close()
  repo=self.repo;revision=self.revision
  if row:
   path=row[0]
   if not re.fullmatch(r'(?:photos|videos)(?:-[a-z]+)?-\d{5}/[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|webp|gif|avif|mp4|mov|webm)',path,re.I):raise ValueError('Invalid catalog path')
  else:
   found=None
   for catalog,repository,pattern in ((YAPPY,'teamsleeping/Yappy-100K',r'(?:workers/[a-z][a-z0-9-]{0,40}/)?videos-\d{5}/[a-f0-9]{32}\.mp4'),(KWAI,'teamsleeping/Kwai-100K',r'videos-\d{5}/[a-f0-9]{64}\.mp4'),(PINTEREST,'teamsleeping/Pinterest-100K',r'images-\d{5}/[a-f0-9]{32}\.(?:jpg|jpeg|png|webp|avif|gif)')):
    if not catalog.is_file():continue
    db=sqlite3.connect('file:'+str(catalog)+'?mode=ro',uri=True,timeout=10)
    try:row=db.execute('select path,revision from media where opaque=?',(ident,)).fetchone()
    finally:db.close()
    if row:
     path,revision=row;repo=repository
     if not re.fullmatch(pattern,path) or not re.fullmatch('[a-f0-9]{40}',revision):raise ValueError('Invalid source')
     found=True;break
   if not found:raise ValueError('Unknown media')
  url='https://huggingface.co/datasets/'+repo+'/resolve/'+revision+'/'+quote(path,safe='/')
  with self.fetch_slots:return self.fetch(ident,url)
 def fetch(self,ident,url):
  opener=build_opener(NoRedirect)
  for _ in range(5):
   if not allowed(url):raise ValueError('Invalid redirect')
   # Return signed CDN URLs only. No bearer credential is sent to CDN hosts.
   if urlsplit(url).hostname!='huggingface.co':
    with self.lock:
     self.cache[ident]=(time.time()+300,url)
     while len(self.cache)>2048:self.cache.popitem(last=False)
    return url
   request=Request(url,headers={'Authorization':'Bearer '+self.token,'User-Agent':'PopCorn-Resolver/1.0'},method='HEAD')
   try:
    response=opener.open(request,timeout=20);response.close();raise ValueError('Expected CDN redirect')
   except HTTPError as error:
    if error.code not in (301,302,303,307,308):raise ValueError('Source access unavailable') from None
    url=urljoin(url,error.headers.get('Location',''));error.close()
  raise ValueError('Redirect limit')

class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
 request_queue_size=64
 daemon_threads=True
class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  if self.path!='/resolve':self.send_error(404);return
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 0<n<=1024:raise ValueError('Invalid input')
   body=json.loads(self.rfile.read(n));ident=body.get('id');url=self.server.resolver.resolve(ident)
   output=json.dumps({'url':url}).encode();self.send_response(200)
  except Exception:
   output=b'{"error":"Media unavailable"}';self.send_response(503)
  self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(output)));self.end_headers();self.wfile.write(output)
if __name__=='__main__':
 socket_path=Path(SOCKET)
 if socket_path.exists():socket_path.unlink()
 with Server(SOCKET,Handler) as server:
  server.resolver=Resolver();os.chmod(SOCKET,0o660);server.serve_forever()
