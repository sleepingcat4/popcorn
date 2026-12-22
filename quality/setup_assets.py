"""Download pinned, official OpenCV BRISQUE assets with checksum verification."""
import argparse,hashlib,json
from pathlib import Path
import httpx
COMMIT='2f5266f0489c8d32f23ce6d564a67ea7b2278a35'
CHECKSUMS={'brisque_model_live.yml':'4c44c7eec9e5139830c0bb0e4a044c9cd351ba5bbc9e3798beca3243e2782ff4','brisque_range_live.yml':'a18427f4f7ad087524bd0d63389649a3899b51ca6d44a4d5f8d8171f1f914a9c'}
def main():
 p=argparse.ArgumentParser();p.add_argument('--assets',type=Path,default=Path('quality/assets'));a=p.parse_args();a.assets.mkdir(parents=True,exist_ok=True);manifest={}
 with httpx.Client(timeout=60,follow_redirects=True) as client:
  for name,expected in CHECKSUMS.items():
   path=a.assets/name;url=f'https://raw.githubusercontent.com/opencv/opencv_contrib/{COMMIT}/modules/quality/samples/{name}'
   data=path.read_bytes() if path.exists() else client.get(url).raise_for_status().content
   if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('BRISQUE checksum mismatch')
   if not path.exists():path.write_bytes(data)
   manifest[name]={'url':url,'sha256':expected,'bytes':len(data)}
 (a.assets/'sources.json').write_text(json.dumps(manifest,indent=2));print('Pinned BRISQUE assets ready')
if __name__=='__main__':main()
