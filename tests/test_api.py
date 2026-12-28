import httpx,pytest
from fastapi.testclient import TestClient
from app import main
class Chunks(httpx.AsyncByteStream):
 def __init__(self,body):self.body=body
 async def __aiter__(self):yield self.body

@pytest.fixture
def client(catalog,monkeypatch):
 monkeypatch.setattr(main,'INDEX',catalog);monkeypatch.setattr(main,'YAPPY',None)
 with TestClient(main.app) as c:yield c

def test_api_health_and_parameter_validation(client):
 assert client.get('/api/health').json()['indexed']==3
 assert client.get('/api/search?kind=private').status_code==422
 assert client.get('/api/search?page=-1').status_code==422
 assert client.get('/api/search?q='+('a'*161)).status_code==422
 assert client.get('/media/not-a-valid-id').status_code==404
 assert client.get('/').headers['content-security-policy'].startswith("default-src 'self'")

def install_transport(client,handler):
 import asyncio
 # TestClient's event loop owns the production AsyncClient; replace it in that loop.
 async def replace():
  await main.app.state.client.aclose();main.app.state.client=httpx.AsyncClient(transport=httpx.MockTransport(handler))
 client.portal.call(replace)

def test_streamed_images_do_not_expose_upstream_redirect_or_headers(client):
 requests=[]
 def upstream(r):
  requests.append(r)
  if len(requests)==1:return httpx.Response(302,headers={'Location':'https://cas-bridge.xethub.hf.co/file?secret=signed'})
  return httpx.Response(200,stream=Chunks(b'fake-image'),headers={'Content-Type':'image/jpeg','Link':'https://huggingface.co/private','X-Upstream':'sensitive','Set-Cookie':'token=secret'})
 install_transport(client,upstream);opaque=client.get('/api/search?kind=image').json()['items'][0]['id'];r=client.get('/media/'+opaque)
 assert r.status_code==200 and r.content==b'fake-image'
 assert r.headers['x-robots-tag']=='noindex, follow'
 assert r.headers['link']=='<https://popcorn.sleeping-ai.com/view/'+opaque+'>; rel="canonical"'
 for k in ('location','x-upstream','set-cookie'):assert k not in r.headers
 assert 'huggingface.co' not in str(r.headers) and 'signed' not in str(r.headers)
 assert not any('authorization' in r.headers for r in requests)
 assert main.app.state.media_slots._value==32

def test_video_range_is_bounded_and_preserved(client):
 seen=[]
 def upstream(r):
  seen.append(r.headers.get('range'));return httpx.Response(206,stream=Chunks(b'chunk'),headers={'Content-Range':'bytes 0-4/20000000','Accept-Ranges':'bytes','Content-Type':'video/mp4'})
 install_transport(client,upstream);opaque=client.get('/api/search?kind=video').json()['items'][0]['id'];r=client.get('/media/'+opaque,headers={'Range':'bytes=0-'})
 assert seen==['bytes=0-8388607'];assert r.status_code==206 and r.headers['content-range']=='bytes 0-4/20000000'
 assert main.app.state.media_slots._value==32

def test_untrusted_redirect_is_not_followed(client):
 seen=[]
 def upstream(r):seen.append(str(r.url));return httpx.Response(302,headers={'Location':'http://127.0.0.1/private'})
 install_transport(client,upstream);opaque=client.get('/api/search').json()['items'][0]['id'];r=client.get('/media/'+opaque)
 assert r.status_code==502 and len(seen)==1
 assert main.app.state.media_slots._value==32

def test_head_does_not_stream_and_releases_capacity(client):
 def upstream(r):return httpx.Response(200,headers={'Content-Length':'100','Content-Type':'image/jpeg'})
 install_transport(client,upstream);opaque=client.get('/api/search?kind=image').json()['items'][0]['id'];r=client.head('/media/'+opaque)
 assert r.status_code==200 and not r.content and r.headers['content-length']=='100'
 assert main.app.state.media_slots._value==32

def test_invalid_ranges_and_allowlist():
 for value in ('bytes=4-1','bytes=0-1,4-5','arbitrary','bytes=-'):
  with pytest.raises(main.HTTPException):main.bounded_range(value,True)
 assert main.bounded_range('bytes=-999999999',True)=='bytes=-8388608'
 assert main.allowed_upstream('https://us.aws.cdn.hf.co/file')
 for url in ('https://huggingface.co.evil.org/file','https://user:pass@huggingface.co/file','http://huggingface.co/file','https://huggingface.co:8000/file'):assert not main.allowed_upstream(url)

def test_viewer_omits_external_post_links_and_uses_local_logo(client):
 response=client.get('/');assert 'viewer-source' not in response.text;assert '/assets/popcorn-kernel.png' in response.text;assert 'viewer-author' not in response.text;assert '/assets/logo.js' not in response.text

def test_stream_headers_request_inline_no_store(client):
 install_transport(client,lambda r:httpx.Response(200,stream=Chunks(b'image'),headers={'Content-Type':'image/jpeg'}))
 opaque=client.get('/api/search?kind=image').json()['items'][0]['id'];response=client.get('/media/'+opaque)
 assert response.headers['content-disposition']=='inline';assert response.headers['cache-control']=='private, no-store'
