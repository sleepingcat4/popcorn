import json,sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from email.message import Message
from urllib.error import HTTPError
import pytest
from fastapi.testclient import TestClient
from deploy.yappy_indexer import initialize,add_batch,normalize,verify_media,refresh
from app.collection import Collection
from app.search import SearchIndex
from app import main
from deploy import resolver

def record(ident='a'*32,sha='b'*64):
 return {'id':ident,'path':'workers/primary-priority/videos-00000/'+ident+'.mp4','sha256':sha,'bytes':100,'collected_at':'2026-01-03T00:00:00Z','source_metadata':{'description':'Nature forest in the snow','likesCount':99,'creator':{'nickname':'private-name'}},'probe':{'format':{'duration':'12.5'},'streams':[{'codec_type':'video','width':720,'height':1280}]}}
@pytest.fixture
def yappy(tmp_path):
 root=tmp_path/'yappy';db=initialize(root);add_batch(db,'workers/primary-priority/metadata-00000/batch-00000001.jsonl','blob1','c'*40,[record()]);db.close();return root/'catalog.sqlite3'

def test_normalization_and_fixed_paths():
 r=normalize(record(),'c'*40)
 assert r['duration']==12.5 and r['width']==720 and r['kind']=='video'
 assert 'private-name' not in str(r) and 'source_url' not in r
 for path in ('../etc/passwd','workers/../videos-00000/'+('a'*32)+'.mp4','https://evil.org/video.mp4'):
  row=record();row['path']=path
  with pytest.raises(ValueError):normalize(row,'c'*40)

def test_batch_atomicity_dedup_and_immutable_shards(tmp_path):
 db=initialize(tmp_path/'index');r=record()
 assert add_batch(db,'batch1','blob1','c'*40,[r])==1
 assert add_batch(db,'batch1','blob1','c'*40,[r])==0
 assert add_batch(db,'batch2','blob2','d'*40,[record('d'*32)])==0 # same content hash
 assert db.execute('select count(*) from media').fetchone()[0]==1
 with pytest.raises(ValueError):add_batch(db,'batch1','changed','c'*40,[r])
 bad=record('e'*32,'f'*64);bad['path']='../bad'
 with pytest.raises(ValueError):add_batch(db,'batch3','blob3','c'*40,[record('1'*32,'2'*64),bad])
 assert db.execute('select count(*) from media').fetchone()[0]==1
 assert db.execute("select count(*) from batches where path='batch3'").fetchone()[0]==0
 db.close()

def test_hf_presence_size_and_sha_required():
 row=record();api=Mock();api.get_paths_info.return_value=[SimpleNamespace(path=row['path'],size=100,lfs=SimpleNamespace(sha256='b'*64))]
 verify_media(api,[row],'c'*40)
 api.get_paths_info.return_value=[]
 with pytest.raises(ValueError):verify_media(api,[row],'c'*40)
 api.get_paths_info.return_value=[SimpleNamespace(path=row['path'],size=100,lfs=SimpleNamespace(sha256='f'*64))]
 with pytest.raises(ValueError):verify_media(api,[row],'c'*40)

def test_unchanged_revision_needs_no_metadata_rescan(yappy):
 db=sqlite3.connect(yappy)
 previous={'revision':'c'*40,'indexed':1,'pending_shards':0,'last_checked':1,'target':100000}
 db.execute('insert into state values(?,?)',('refresh',json.dumps(previous)));db.commit();db.close()
 api=Mock();api.dataset_info.return_value=SimpleNamespace(sha='c'*40)
 with patch('deploy.yappy_indexer.shutil.disk_usage',return_value=SimpleNamespace(free=8*1024**3)),patch('deploy.yappy_indexer.HfApi',return_value=api),patch('deploy.yappy_indexer.shards',side_effect=AssertionError('unexpected rescan')):
  result=refresh(yappy.parent,'test-only-token')
 assert result['indexed']==1 and result['last_checked']>1
 api.get_paths_info.assert_not_called()

def test_federated_filters_pagination_and_old_ids(catalog,yappy):
 collection=Collection(catalog,yappy);original=SearchIndex(catalog).search()['items']
 assert collection.stats()['total']==4
 assert collection.search(source='threads')['total']==3
 assert collection.search(source='yappy')['total']==1
 assert collection.search(kind='image')['total']==2
 assert collection.search('nature',source='yappy')['total']==1
 assert collection.search('nature',sort='popular')['items'][0]['source']=='yappy'
 assert {r['id'] for r in collection.search(source='threads')['items']}=={r['id'] for r in original}
 a=collection.search(size=3);b=collection.search(size=3,page=1)
 assert len(a['items'])==3 and len(b['items'])==1 and not {x['id'] for x in a['items']}&{x['id'] for x in b['items']}
 row=collection.search(source='yappy')['items'][0]
 assert not {'path','repository','revision','author','source_url'}&row.keys()
 assert collection.media(row['id'])['repository']=='teamsleeping/Yappy-100K'

def test_new_upload_visible_without_restart(catalog,yappy):
 collection=Collection(catalog,yappy);assert collection.search()['total']==4
 db=initialize(yappy.parent);add_batch(db,'batch-new','new-blob','d'*40,[record('1'*32,'2'*64)]);db.close()
 assert collection.stats()['total']==5 and collection.search()['total']==5
 assert collection.search(source='yappy',size=1,page=1)['items']
 assert len(collection.search(source='yappy',size=3,page=0)['items'])==2

def test_api_routes_yappy_and_source_validation(catalog,yappy,monkeypatch):
 monkeypatch.setattr(main,'INDEX',catalog);monkeypatch.setattr(main,'YAPPY',yappy)
 with TestClient(main.app) as c:
  assert c.get('/api/health').json()['indexed']==4
  assert c.get('/api/search?source=yappy').json()['items'][0]['source']=='yappy'
  assert c.get('/api/search?source=other').status_code==422
  assert 'Collection in progress' in c.get('/assets/app.js').text

def test_resolver_scopes_yappy_to_verified_catalog(catalog,yappy,tmp_path,monkeypatch):
 monkeypatch.setattr(resolver,'ROOT',catalog);monkeypatch.setattr(resolver,'YAPPY',yappy)
 credential=tmp_path/'credentials';credential.mkdir();(credential/'hf-token').write_text('test-only-token');monkeypatch.setenv('CREDENTIALS_DIRECTORY',str(credential));r=resolver.Resolver()
 db=sqlite3.connect(yappy);ident=db.execute('select opaque from media').fetchone()[0];db.close()
 headers=Message();headers['Location']='https://us.aws.cdn.hf.co/file?signed=temporary';opener=Mock();opener.open.side_effect=HTTPError('https://huggingface.co/source',302,'redirect',headers,None)
 with patch('deploy.resolver.build_opener',return_value=opener):assert r.resolve(ident).startswith('https://us.aws.cdn.hf.co/')
 req=opener.open.call_args.args[0]
 assert req.full_url.startswith('https://huggingface.co/datasets/teamsleeping/Yappy-100K/resolve/'+('c'*40)+'/workers/primary-priority/')
 assert req.get_header('Authorization')=='Bearer test-only-token'


def test_low_disk_preserves_existing_index_before_network(yappy):
 with patch('deploy.yappy_indexer.shutil.disk_usage',return_value=SimpleNamespace(free=1024)),patch('deploy.yappy_indexer.HfApi',side_effect=AssertionError('unexpected network')):
  with pytest.raises(RuntimeError,match='Disk reserve'):
   refresh(yappy.parent,'test-only-token')
 db=sqlite3.connect(yappy);assert db.execute('select count(*) from media').fetchone()[0]==1;db.close()
