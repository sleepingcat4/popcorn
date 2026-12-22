import json,sqlite3,time
from pathlib import Path
import pytest
from concurrent.futures import ThreadPoolExecutor
import threading
from fastapi.testclient import TestClient
from app.quality_store import initialize,QualityStore
from app.collection import Collection
from app import main
MODEL='a'*64
@pytest.fixture
def quality_db(tmp_path,catalog):
 path=tmp_path/'quality/catalog.sqlite3';initialize(path,MODEL);c=Collection(catalog)
 items=c.search()['items']
 with sqlite3.connect(path) as db:
  for item,score in zip(items[:2],[25.,90.]):db.execute('insert into quality_scores values(?,?,?,?,?,?)',(item['id'],MODEL,score,100-score,json.dumps({'frames':1}),time.time()))
 return path
def test_quality_sort_keeps_unscored_items_unrated(catalog,quality_db):
 c=Collection(catalog,quality=quality_db);data=c.search(sort='quality')
 assert data['total']==3 and [i['quality'].get('score') for i in data['items']]==[90.,25.,None]
 assert data['items'][2]['quality']['status']=='unscored'
 assert c.stats()['quality']['scored']==2
def test_quality_filters_and_query_relevance_pool(catalog,quality_db):
 c=Collection(catalog,quality=quality_db)
 images=c.search(kind='image',source='threads',sort='quality');assert images['total']==2
 data=c.search('nature',sort='quality');assert data['total']==2 and all('nature' in i['caption'].lower() for i in data['items'])
 assert c.search(source='yappy',sort='quality')['total']==0
 assert c.search(sort='quality',page=1,size=2)['items'][0]['quality']['status']=='unscored'
def test_model_versions_and_queue_dedup(quality_db):
 store=QualityStore(quality_db);ident='f'*24
 store.queue([ident,ident]);store.queue([ident])
 with store.db() as db:
  assert db.execute('select count(*) from quality_jobs where media_id=?',(ident,)).fetchone()[0]==1
  with db:db.execute('insert into quality_scores values(?,?,?,?,?,?)',(ident,'b'*64,100,0,'{}',time.time()))
 assert store.lookup([ident])[ident]['status']=='queued'
 assert store.stats()['scored']==2
def test_concurrent_claims_never_duplicate_a_job(quality_db):
 store=QualityStore(quality_db);ident='f'*24;store.queue([ident]);barrier=threading.Barrier(2)
 def claim():barrier.wait();return store.claim_next()
 with ThreadPoolExecutor(max_workers=2) as pool:results=list(pool.map(lambda _:claim(),range(2)))
 jobs=[row for row in results if row is not None]
 assert len(jobs)==1 and jobs[0]['media_id']==ident
 with store.db() as db:assert db.execute('select attempts,state from quality_jobs where media_id=?',(ident,)).fetchone()[:]==(1,'working')
def test_new_worker_scores_are_visible_without_a_restart(catalog,quality_db):
 collection=Collection(catalog,quality=quality_db);items=collection.search(sort='quality')['items'];ident=items[-1]['id']
 assert items[-1]['quality']['status']=='unscored'
 with sqlite3.connect(quality_db) as db:db.execute('insert into quality_scores values(?,?,?,?,?,?)',(ident,MODEL,99,1,'{"frames":1}',time.time()))
 refreshed=collection.search(sort='quality')['items'];assert refreshed[0]['id']==ident and refreshed[0]['quality']['score']==99
def test_queue_has_a_hard_pending_cap(quality_db):
 store=QualityStore(quality_db)
 with store.db() as db,db:db.executemany('insert into quality_jobs(media_id,model_sha,created,updated) values(?,?,?,?)',[(f'{n:024x}',MODEL,0,0) for n in range(5000)])
 store.queue(['f'*24]);assert store.lookup(['f'*24])['f'*24]['status']=='unscored'
 assert store.stats()['pending']==5000
def test_quality_api_and_no_false_rich_ratings(catalog,quality_db,monkeypatch):
 monkeypatch.setattr(main,'INDEX',catalog);monkeypatch.setattr(main,'YAPPY',None);monkeypatch.setattr(main,'QUALITY',quality_db)
 with TestClient(main.app) as c:
  data=c.get('/api/search?sort=quality').json();assert data['items'][0]['quality']['score']==90
  ident=data['items'][0]['id'];assert c.get('/api/quality/'+ident).json()['status']=='scored'
  assert c.get('/api/quality',params={'ids':ident}).json()['stats']['experimental']
  assert c.get('/api/quality?ids=bad').status_code==422
  assert c.get('/api/quality/'+('f'*24)).status_code==404
  page=c.get('/view/'+ident);assert 'Experimental technical quality' in page.text and 'AggregateRating' not in page.text
  assert 'Quality · experimental' in c.get('/').text
