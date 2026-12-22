from app.search import SearchIndex
from app.common import valid_media_path

def test_exact_prefix_creator_and_type_search(catalog):
 index=SearchIndex(catalog)
 assert index.search('nature')['total']==2
 assert index.search('nature fo')['total']==2
 assert index.search('forestlover')['total']==1
 assert index.search('nature',kind='video')['items'][0]['type']=='video'
 assert index.search('nature',kind='image')['total']==1
 assert index.suggest('fore')==['forest','forestlover']
def test_and_semantics_and_category_filters(catalog):
 index=SearchIndex(catalog)
 assert index.search('nature sunset')['total']==1
 assert index.search('nature fashion')['total']==0
 assert index.search('',category='nature')['total']==2
 assert index.search("'; DROP TABLE media;--")['total']==0
 assert index.stats()['total']==3

def test_browse_pagination_and_no_upstream_paths(catalog):
 index=SearchIndex(catalog);a=index.search(size=2);b=index.search(size=2,page=1)
 assert len(a['items'])==2 and a['has_more'] and len(b['items'])==1
 assert not set(x['id'] for x in a['items']).intersection(x['id'] for x in b['items'])
 for row in a['items']:
  assert 'path' not in row and 'huggingface.co' not in str(row)
  assert row['media_url'].startswith('/media/')
def test_valid_media_paths():
 assert valid_media_path('photos-b-00010/a.jpg')
 assert valid_media_path('videos-d-00001/123.mp4')
 for p in ('../etc/passwd','photos-00000/../../secret','https://evil.com/a.jpg','photos-00000/a.svg','/photos-00000/a.jpg','photos-00000\\a.jpg'):
  assert not valid_media_path(p)

def test_original_post_links_are_not_exposed_in_results(catalog):
 index=SearchIndex(catalog)
 for row in index.search()['items']:
  assert 'source_url' not in row and 'path' not in row and 'author' not in row
