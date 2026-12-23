import json,sqlite3
from html.parser import HTMLParser
from xml.etree import ElementTree as ET
import pytest
from fastapi.testclient import TestClient
from app import main,seo
from scripts.build_index import schema,add,finish

class Links(HTMLParser):
 def __init__(self):super().__init__();self.urls=[]
 def handle_starttag(self,tag,attrs):
  if tag=='a' and (url:=dict(attrs).get('href')):self.urls.append(url)
@pytest.fixture
def client(catalog,monkeypatch):
 monkeypatch.setattr(main,'INDEX',catalog);monkeypatch.setattr(main,'YAPPY',None)
 with TestClient(main.app) as c:yield c
def test_home_has_real_content_and_identical_bot_html(client):
 response=client.get('/');assert response.status_code==200
 links=Links();links.feed(response.text)
 assert len({url for url in links.urls if url.startswith('/view/')})==3
 assert '/browse/images' in links.urls and '/browse/yappy' in links.urls
 assert 'Nature forest sunset' in response.text and 'forestlover' not in response.text
 assert response.text==client.get('/',headers={'User-Agent':'Googlebot'}).text
 assert 'application/ld+json' in response.text
 assert '/topics/nature' in links.urls and '/topics/modeling' in links.urls
 assert 'max-image-preview:large' in response.text
def test_public_pages_do_not_advertise_the_project_repository(client):
 item=client.get('/api/search?size=1').json()['items'][0]['id']
 for path in ('/','/browse/images','/browse/videos','/topics/nature','/view/'+item):
  response=client.get(path);assert response.status_code==200
  assert 'github.com/sleepingcat4/popcorn' not in response.text
  assert 'Open source' not in response.text and 'Open project' not in response.text
  assert 'href="/browse/images"' in response.text and 'href="/browse/videos"' in response.text
  assert '<meta property="og:site_name" content="PopCorn">' in response.text
def test_structured_data_keeps_text_without_script_injection():
 value={'name':'A <scene> & a </script><script>caption</script>'}
 encoded=seo.ld_json(value)
 assert '</script>' not in encoded and json.loads(encoded)==value
def test_robots_and_chunked_sitemaps(client):
 robots=client.get('/robots.txt');assert robots.status_code==200 and 'Allow: /' in robots.text and seo.BASE+'/sitemap.xml' in robots.text
 root=ET.fromstring(client.get('/sitemap.xml').text);ns={'s':'http://www.sitemaps.org/schemas/sitemap/0.9'}
 urls=[node.text for node in root.findall('s:sitemap/s:loc',ns)]
 assert seo.BASE+'/sitemaps/pages.xml' in urls and seo.BASE+'/sitemaps/items-1.xml' in urls
 items=ET.fromstring(client.get('/sitemaps/items-1.xml').text)
 assert len(items.findall('s:url/s:loc',ns))==3
 assert client.get('/sitemaps/items-0.xml').status_code==404
 assert client.get('/sitemaps/items-2.xml').status_code==404
 assert client.get('/sitemaps/items-99999999999999999999999999999999.xml').status_code==404
 assert client.get('/api/search').headers['x-robots-tag'].startswith('noindex')
def test_media_pages_render_real_image_or_video_without_upstream_links(client):
 for kind in ('image','video'):
  item=client.get('/api/search?kind='+kind).json()['items'][0];response=client.get('/view/'+item['id'])
  assert response.status_code==200 and '/media/'+item['id'] in response.text
  assert f'<{ "img" if kind=="image" else "video"} ' in response.text
  assert seo.BASE+'/view/'+item['id'] in response.text
  assert 'huggingface.co' not in response.text and 'threads.com' not in response.text and 'forestlover' not in response.text
  if kind=='video':assert 'nodownload' in response.text and 'VideoObject' not in response.text
 assert client.get('/view/invalid').status_code==404
 assert client.get('/view/'+('f'*24)).status_code==404
def test_collection_topics_and_search_query_indexing(client):
 assert client.get('/browse/images').status_code==200
 assert client.get('/topics/nature').status_code==200
 assert client.get('/topics/nonexistent').status_code==404
 assert client.get('/browse/nonexistent').status_code==404
 assert client.get('/browse/images?page=2').status_code==404
 response=client.get('/',params={'q':'<script>alert(1)</script>'})
 assert 'content="noindex,follow"' in response.text and '<script>alert(1)</script>' not in response.text
 assert '&lt;script&gt;' in response.text
def test_paginated_browse_has_real_next_links_and_self_canonical(tmp_path,monkeypatch):
 root=tmp_path/'paged';root.mkdir();db=sqlite3.connect(root/'catalog.sqlite3');schema(db)
 for n in range(35):add(db,{'path':f'photos-00000/{n}.jpg','text':f'Test landscape {n}','source_category':'nature'})
 finish(db,root,'a'*40,['fixture']);monkeypatch.setattr(main,'INDEX',root);monkeypatch.setattr(main,'YAPPY',None)
 with TestClient(main.app) as c:
  first=c.get('/browse/images');assert 'href="/browse/images?page=2"' in first.text
  second=c.get('/browse/images?page=2');assert second.status_code==200
  assert 'rel="canonical" href="'+seo.BASE+'/browse/images?page=2"' in second.text
  assert 'href="/browse/images"' in second.text and 'Next page' not in second.text
