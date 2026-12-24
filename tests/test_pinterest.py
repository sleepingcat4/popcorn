from types import SimpleNamespace
from unittest.mock import Mock,patch
from email.message import Message
from urllib.error import HTTPError
import pytest
from fastapi.testclient import TestClient
from deploy.pinterest_indexer import initialize,add_batch,normalize,verify_media
from app.collection import Collection
from app import seo,main
from deploy import resolver

def record():
 return {'id':'a'*32,'path':'images-00000/'+('a'*32)+'.jpg','category':'womens-fashion','image':{'sha256':'b'*64,'bytes':100,'width':736,'height':1104},'source_metadata':{'title':'Blue summer outfit','description':'Street style','pinner':{'username':'private-name'},'repin_count':9}}
@pytest.fixture
def pinterest(tmp_path):
 root=tmp_path/'pinterest';db=initialize(root);assert add_batch(db,'metadata/batch-00000001.jsonl.gz','blob','c'*40,[record()])==1;db.close();return root/'catalog.sqlite3'

def test_image_search_filters_and_crawlable_pages(catalog,pinterest):
 c=Collection(catalog,pinterest=pinterest)
 assert c.stats()['counts']['image']==3 and c.stats()['sources']['pinterest']['total']==1
 assert c.search(source='pinterest',kind='video')['total']==0
 item=c.search('summer',source='pinterest')['items'][0]
 assert item['type']=='image' and item['source']=='pinterest'
 assert c.media(item['id'])['repository']=='teamsleeping/Pinterest-100K'
 assert 'private-name' not in str(item) and 'path' not in item
 assert 'Pinterest images' in seo.browse_page(c,'pinterest',1)
 assert '/media/'+item['id'] in seo.view_page(c,item['id'])
 assert item['id'] in seo.sitemap_rows(c,0,10)
 assert seo.browse_page(c,'womens-fashion',1,topic=True)
 assert c.suggest('sum',source='pinterest')==['summer']

def test_pin_integrity_required():
 r=record();api=Mock();api.get_paths_info.return_value=[SimpleNamespace(path=r['path'],size=100,lfs=SimpleNamespace(sha256='b'*64))]
 verify_media(api,[r],'c'*40)
 api.get_paths_info.return_value=[]
 with pytest.raises(ValueError):verify_media(api,[r],'c'*40)
 r['path']='../private.jpg'
 with pytest.raises(ValueError):normalize(r,'c'*40)

def test_pinterest_api_and_resolver(catalog,pinterest,tmp_path,monkeypatch):
 monkeypatch.setattr(main,'INDEX',catalog);monkeypatch.setattr(main,'PINTEREST',pinterest)
 with TestClient(main.app) as client:
  data=client.get('/api/search?source=pinterest').json();assert data['total']==1
  ident=data['items'][0]['id'];assert client.get('/api/search?source=pinterest&kind=video').json()['total']==0
 monkeypatch.setattr(resolver,'ROOT',catalog);monkeypatch.setattr(resolver,'PINTEREST',pinterest)
 cred=tmp_path/'cred';cred.mkdir();(cred/'hf-token').write_text('test-only-token');monkeypatch.setenv('CREDENTIALS_DIRECTORY',str(cred))
 headers=Message();headers['Location']='https://cdn.hf.co/image?signed=temporary';opener=Mock();opener.open.side_effect=HTTPError('https://huggingface.co/source',302,'redirect',headers,None)
 with patch('deploy.resolver.build_opener',return_value=opener):
  assert resolver.Resolver().resolve(ident).startswith('https://cdn.hf.co/')
 assert '/datasets/teamsleeping/Pinterest-100K/resolve/'+('c'*40)+'/' in opener.open.call_args.args[0].full_url
