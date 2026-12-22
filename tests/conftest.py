import json,sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.build_index import schema,add,finish
import sqlite3
@pytest.fixture
def catalog(tmp_path):
 db=sqlite3.connect(tmp_path/'catalog.sqlite3');schema(db)
 rows=[{'path':'photos-00000/a.jpg','text':'Nature forest sunset','author':{'username':'forestlover'},'source_category':'nature','width':800,'height':1000,'like_count':5,'url':'https://www.threads.com/@forestlover/post/a'},
 {'path':'photos-00000/b.png','text':'Urban fashion streetwear','author':{'username':'city'},'source_category':'modeling','width':600,'height':900,'like_count':10},
 {'path':'videos-b-00000/c.mp4','text':'Nature forest waterfall','author':{'username':'river'},'source_category':'nature','width':1080,'height':1920,'duration':30}]
 for r in rows:add(db,r)
 assert not add(db,rows[0]);finish(db,tmp_path,'a'*40,['fixture.jsonl']);return tmp_path
