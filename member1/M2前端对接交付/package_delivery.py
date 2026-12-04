"""生成本地转交附件；不联网，不连接数据库，不发送消息。"""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import hashlib
import json
import subprocess

ROOT=Path(__file__).resolve().parents[2]
HERE=Path(__file__).resolve().parent
examples=json.loads((HERE/'mock-examples.json').read_text(encoding='utf-8'))
actual=json.loads((HERE/'current-ui-orders.mock.json').read_text(encoding='utf-8'))
assert actual['source_sha256']==hashlib.sha256((ROOT/'frontend/assets/js/m2-orders.js').read_bytes()).hexdigest()
assert actual['total']==len(actual['items'])==12
assert len(examples['order_detail']['candidate_19_column_response']['data'])==19
assert len(examples['orders_list']['candidate_minimum_response']['data']['items'][0])==15
assert len(examples['service_items']['candidate_response']['data']['items'][0])==9
body=examples['create_order']['current_page_body']
assert not set(examples['create_order']['never_send']) & body.keys()
assert {'elder_id','service_id','appointment_time','service_address'} <= body.keys()
assert all(isinstance(x['order_id'],int) for x in actual['items'])

files=list((ROOT/'frontend').glob('*.html'))+list((ROOT/'frontend/assets').rglob('*.css'))+list((ROOT/'frontend/assets').rglob('*.js'))
files+=[p for p in HERE.glob('*.*') if p.name!='本地交付校验结果.json']
files+=[ROOT/'member1'/name for name in ['V2接口契约.md','V2开发交付说明.md','V2页面改版说明.md','M5老人字段脱敏回复.md','browser_smoke.py','test_frontend.cjs']]
files+=list((ROOT/'member1/api').glob('*.py'))+list((ROOT/'member1/api').glob('*.txt'))+[ROOT/'member1/api/openapi.json']
for directory in ['v2-20261204','v2-ui-20261204']:
 files+=list((ROOT/'member1/evidence'/directory).glob('*.*'))
files=sorted(set(p for p in files if p.is_file()))
manifest={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
version=subprocess.check_output(['git','rev-parse','--short','HEAD'],cwd=ROOT,text=True).strip()
out=ROOT/f'member1/交付材料/M2前端对接_20261204_{version}.zip'
out.parent.mkdir(parents=True,exist_ok=True)
with ZipFile(out,'w',ZIP_DEFLATED) as archive:
 for file in files:archive.write(file,file.relative_to(ROOT).as_posix())
 archive.writestr('HANDOFF-SHA256.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
with ZipFile(out) as archive:
 assert archive.testzip() is None
 assert not any('/.venv/' in x or '/.git/' in x or '__pycache__' in x for x in archive.namelist())
 for file,digest in manifest.items():assert hashlib.sha256(archive.read(file)).hexdigest()==digest
report={'性质':'本地JSON及转交包完整性验证，非HTTP/数据库验收','结果':'PASS','当前页面Mock条数':len(actual['items']),'候选列数':{'订单':15,'详情':19,'项目':9},'归档文件数':len(files),'源码版本':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),'数据库操作':'未执行','远端推送':'未执行'}
(HERE/'本地交付校验结果.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,ensure_ascii=False,indent=2))
print(out)
