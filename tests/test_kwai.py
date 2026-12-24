import json
from deploy.kwai_indexer import initialize,add_batch,normalize
from app.collection import Collection
from app import seo
import pytest

def record():
 return {'video_id':'123456789','path':'videos-00000/'+('a'*64)+'.mp4','sha256':'a'*64,'bytes':100,'categories':['nature'],'video':{'width':720,'height':1280,'duration':12},'metadata':{'public_feed_metadata':{'caption':'Forest wildlife','likeCount':5}}}

def test_kwai_federation_and_crawlable_routes(catalog,tmp_path):
 root=tmp_path/'kwai';db=initialize(root);assert add_batch(db,'metadata/batch-000001.jsonl','blob','c'*40,[record()])==1;db.close()
 c=Collection(catalog,kwai=root/'catalog.sqlite3')
 assert c.stats()['sources']['kwai']['total']==1
 assert c.search(source='kwai',kind='image')['total']==0
 result=c.search('forest',source='kwai');item=result['items'][0]
 assert item['source']=='kwai' and item['category']=='nature'
 assert c.media(item['id'])['repository']=='teamsleeping/Kwai-100K'
 assert item['id'] in seo.sitemap_rows(c,0,20)
 assert 'Kwai videos' in seo.browse_page(c,'kwai',1)
 assert 'Kwai' in seo.view_page(c,item['id'])
 assert c.search()['total']==4
 assert 'path' not in item and 'repository' not in item

def test_kwai_content_addressed_path_required():
 row=record();row['path']='videos-00000/'+('b'*64)+'.mp4'
 with pytest.raises(ValueError):normalize(row,'c'*40)

def test_multiple_source_aliases_share_verified_content():
 from unittest.mock import Mock
 from types import SimpleNamespace
 from deploy.kwai_indexer import verify_media
 r=record();alias={**r,'video_id':'987654321'}
 api=Mock();api.get_paths_info.return_value=[SimpleNamespace(path=r['path'],size=100,lfs=SimpleNamespace(sha256=r['sha256']))]
 verify_media(api,[r,alias],'c'*40)
 assert len(api.get_paths_info.call_args.args[1])==1
