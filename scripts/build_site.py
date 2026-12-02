import shutil
from common import ROOT
out=ROOT/'.site'
if out.exists(): shutil.rmtree(out)
out.mkdir()
for filename in ('index.html','config.json'): shutil.copy2(ROOT/filename,out/filename)
for folder in ('assets','data'): shutil.copytree(ROOT/folder,out/folder)
(out/'.nojekyll').touch()
print('Static site packaged without code, credentials or build dependencies.')
