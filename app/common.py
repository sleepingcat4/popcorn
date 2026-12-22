import re,unicodedata
from pathlib import PurePosixPath
REPO='teamsleeping/Threads-200K'
STOP=set('a an the and or of to in on at for from by with is are was were this that it its be my your our you i me we'.split())
def tokenize(text):
 return [w for w in re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',str(text or '')).casefold(),re.UNICODE) if len(w)>=2 and w not in STOP][:256]
def valid_media_path(path):
 if not isinstance(path,str) or len(path)>300 or '\\' in path or '\x00' in path:return False
 p=PurePosixPath(path)
 if p.is_absolute() or '..' in p.parts or len(p.parts)!=2:return False
 return bool(re.fullmatch(r'(?:photos|videos)(?:-[a-z]+)?-\d{5}',p.parts[0])) and bool(re.fullmatch(r'[A-Za-z0-9_.-]+\.(?:jpg|jpeg|png|webp|gif|avif|mp4|mov|webm)',p.parts[1],re.I))
