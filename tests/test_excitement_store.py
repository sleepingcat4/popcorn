import json,sqlite3,time
from app.collection import Collection
from app import seo
from app.quality_store import initialize as initialize_quality

def store(tmp_path,catalog,enabled=True):
    path=tmp_path/'excitement.sqlite3';model='e'*64
    collection=Collection(catalog);items=collection.search()['items']
    with sqlite3.connect(path) as db:
        db.executescript('CREATE TABLE excitement_meta(key TEXT PRIMARY KEY,value TEXT);CREATE TABLE excitement_scores(media_id TEXT,model_sha TEXT,score REAL,exciting INTEGER,payload TEXT,created REAL);')
        db.executemany('insert into excitement_meta values(?,?)',[('active_model',model),('release_enabled','true' if enabled else 'false')])
        for item,score,positive in zip(items,[90,20,80],[1,0,1]):db.execute('insert into excitement_scores values(?,?,?,?,?,?)',(item['id'],model,score,positive,'{}',time.time()))
        db.execute('insert into excitement_scores values(?,?,?,?,?,?)',(items[1]['id'],'f'*64,99,1,'{}',time.time()))
    return path

def test_excitement_is_optional_and_release_gated(tmp_path,catalog):
    assert Collection(catalog).search(category='exciting')['total']==0
    path=store(tmp_path,catalog,False)
    c=Collection(catalog,excitement=path)
    assert not c.stats()['excitement']['enabled']
    assert c.search(category='exciting')['items']==[]

def test_positive_only_versioned_and_original_categories_preserved(tmp_path,catalog):
    path=store(tmp_path,catalog);c=Collection(catalog,excitement=path)
    results=c.search(category='exciting')
    assert results['total']==2
    assert [i['excitement']['score'] for i in results['items']]==[90,80]
    assert all(i['category']!='exciting' for i in results['items'])
    assert c.search(category='exciting',source='yappy')['total']==0
    assert c.search(category='exciting',page=1,size=1)['items'][0]['excitement']['score']==80
    assert c.search(category='exciting',query='nonexistent')['total']==0
    assert c.search()['total']==3
    assert c.stats()['excitement']['scored']==3
    page=seo.browse_page(c,'exciting',1,topic=True)
    assert 'Experimental visual energy/drama' in page
    assert '/topics/exciting' in seo.pages_sitemap(c)
    assert 'href="/topics/exciting"' in seo.topic_links(c)

def test_quality_sort_inside_exciting_respects_both_models(tmp_path,catalog):
    excitement=store(tmp_path,catalog);quality=tmp_path/'quality.sqlite3';initialize_quality(quality,'a'*64)
    candidates=Collection(catalog,excitement=excitement).search(category='exciting')['items']
    with sqlite3.connect(quality) as db:
        for item,score in zip(candidates,[10,90]):db.execute('insert into quality_scores values(?,?,?,?,?,?)',(item['id'],'a'*64,score,100-score,'{}',time.time()))
    c=Collection(catalog,excitement=excitement,quality=quality)
    results=c.search(category='exciting',sort='quality')['items']
    assert [i['id'] for i in results]==[candidates[1]['id'],candidates[0]['id']]
    assert c.search(category='exciting',sort='quality',query='nonexistent')['total']==0
