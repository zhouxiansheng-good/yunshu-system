"""Offline end-user checks. Models supply examples, never host commands or test code."""
from __future__ import annotations

import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from autonomous_isolation import invoke
import completion_gate

# These are the fixed offline runners used by Yunshu. Never pull or execute an image chosen by a model.
IMAGES = {
    'python': 'sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016',
    'node': 'sha256:c20202e30389495313c0525dea9595a486ff2b09dda6bdf40bf95706e2498a54',
}
ENTRY = {'python': 'main.py', 'node': 'main.mjs'}


def filename(value):
    if not (isinstance(value, str) and re.fullmatch(r'[\w-][\w .-]{0,76}\.[\w]{1,10}', value)
            and not re.match(r'^(?:con|prn|aux|nul|com[0-9]|lpt[0-9]) *\.', value, re.I)
            and value.casefold() not in ('sitecustomize.py', 'usercustomize.py', 'package.json', 'verify.py', 'verify.mjs', '验收记录.json')):
        raise ValueError(f'需要独立文件名，收到 {str(value)[:90]}')
    return value


def valid_files(files, allowed=None):
    if not isinstance(files, list) or len(files) > 20:
        raise ValueError("文件清单无效。")
    found = set()
    size = 0
    for row in files:
        if not isinstance(row, dict) or set(row) != {'name', 'text'} or not isinstance(row['text'], str):
            raise ValueError("文件必须包含名称和文本。")
        name = filename(row['name'])
        if name.casefold() in found or (allowed is not None and name not in allowed):
            raise ValueError(f"文件重复或超出交付清单：{name}")
        found.add(name.casefold())
        size += len(row['text'].encode())
        if '\0' in row['text'] or size > 320000:
            raise ValueError("交付文本超出限制或含空字符。")
    return files


def cases_for(plan, value):
    cases = value['cases']
    if not isinstance(cases, list) or not 3 <= len(cases) <= 16:
        raise ValueError('验收需包含正常、边界和反例。')
    inputs = set()
    for case in cases:
        if (not isinstance(case, dict) or set(case) != {'kind','criterion','args','stdin','inputs','outputs','stdout','exit','stderr_contains','absent'}
                or case['kind'] not in ('normal','boundary','negative')
                or type(case['criterion']) is not int or not 1 <= case['criterion'] <= len(plan['checks'])
                or not isinstance(case['args'], list) or len(case['args']) > 20
                or type(case['exit']) is not int or not 0 <= case['exit'] <= 125
                or any(not isinstance(t, str) or '\0' in t or len(t)>24000 for t in
                       [case['stdin'], case['stdout'], case['stderr_contains'], *case['args']])
                or not isinstance(case['absent'],list) or any(not filename(n) for n in case['absent'])):
            raise ValueError("验收样例的参数、标准或返回值无效。")
        for key in ('inputs', 'outputs'):
            valid_files(case[key])
        if not (case['stdout'] or case['outputs'] or case['exit']):
            raise ValueError("正常结果必须可观测。")
        inputs.add(json.dumps([case['args'], case['stdin'], case['inputs']], sort_keys=True))
    if (len(inputs) < 3 or {c['kind'] for c in cases} != {'normal','boundary','negative'}
            or {c['criterion'] for c in cases} != set(range(1,len(plan['checks'])+1))
            or not any(c['kind']=='normal' and c['exit']==0 for c in cases)):
        raise ValueError("缺少独立输入、成功样例或有验收项未覆盖。")
    return cases


# The program runs in its own process and temp directory, with only examples as input.
_PYTHON = r'''
from pathlib import Path
import json, subprocess, sys, tempfile, unittest

class Checks(unittest.TestCase):
    def perform(self, c):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for f in c['inputs']:
                (root/f['name']).write_bytes(f['text'].encode())
            p=subprocess.run([sys.executable, '-B', '-X', 'utf8', '/work/main.py', *c['args']],
                 cwd=root, input=c['stdin'].encode(), capture_output=True, timeout=6)
            self.assertEqual(p.returncode,c['exit'],p.stderr.decode('utf-8','replace')[-1400:])
            self.assertIn(c.get('stderr_contains',''),p.stderr.decode('utf-8','replace'))
            if c['stdout'] or not c['outputs']:
                self.assertEqual(p.stdout.decode().replace('\r\n','\n').rstrip('\n'),c['stdout'].replace('\r\n','\n').rstrip('\n'))
            for name in c.get('absent',[]):
                self.assertFalse((root/name).exists(), name)
            for f in c['inputs']:
                self.assertEqual((root/f['name']).read_bytes(),f['text'].encode())
            for f in c['outputs']:
                path=root/f['name']
                self.assertTrue(path.is_file() and not path.is_symlink(), f['name'])
                self.assertEqual(path.read_text(encoding='utf-8'), f['text'].replace('\r\n','\n'))
for i,c in enumerate(json.loads(Path('/work/cases.json').read_text('utf8'))):
    setattr(Checks,'test_%02d_%s_%d'%(i,c['kind'],c['criterion']),lambda self,c=c:self.perform(c))
'''
_NODE = r'''
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {spawnSync} from 'node:child_process';
import {join} from 'node:path';
const lf=s=>s.replace(/\r\n/g,'\n');
for(const [i,c] of JSON.parse(fs.readFileSync('/work/cases.json','utf8')).entries()){
 test(i+' '+c.kind+' '+c.criterion,()=>{
   const cwd=fs.mkdtempSync('/tmp/check-');
   for(const f of c.inputs)fs.writeFileSync(join(cwd,f.name),f.text);
   const p=spawnSync(process.execPath,['/work/main.mjs',...c.args],{cwd,input:c.stdin,encoding:'utf8',timeout:6000});
   assert.equal(p.status,c.exit,p.stderr?.slice(-1400));
   assert.ok(p.stderr.includes(c.stderr_contains??''));
   if(c.stdout||!c.outputs.length)assert.equal(lf(p.stdout).replace(/\n+$/,''),lf(c.stdout).replace(/\n+$/,''));
   for(const path of c.absent??[])assert.ok(!fs.existsSync(join(cwd,path)));
   for(const f of c.inputs)assert.equal(fs.readFileSync(join(cwd,f.name),'utf8'),f.text);
   for(const f of c.outputs){
     const path=join(cwd,f.name);
     assert.ok(fs.lstatSync(path).isFile());
     assert.equal(lf(fs.readFileSync(path,'utf8')),lf(f.text));
   }
 });
}
'''


def run(api, runtime, files, cases):
    """Run the same frozen examples on a clean copy on every attempt, including reuse."""
    with TemporaryDirectory(prefix='yunshu-cases-') as tmp:
        root = Path(tmp).resolve()
        node = runtime == 'node'
        test = 'verify.mjs' if node else 'verify.py'
        for f in valid_files(files):
            if f['name'].casefold() == 'cases.json':
                raise ValueError("样例清单不能由执行者提供。")
            (root/f['name']).write_bytes(f['text'].encode())
        (root/test).write_bytes((_NODE if node else _PYTHON).encode())
        (root/'cases.json').write_bytes(api.canonical(cases))
        paths = [api.artifact(root,p.name) for p in sorted(root.iterdir())]
        receipt = invoke(root, test, paths, IMAGES[runtime], None if node else completion_gate._TEST_RUNNER)
        if receipt['status'] == 'pass' and not (receipt['tests'] == receipt['passed'] == len(cases)):
            receipt.update(status='fail',output="独立样例没有全部执行。")
        return {**receipt, 'cases_sha256':api.digest(cases), 'files_sha256':api.digest(files),
                'checker':api.digest(_NODE if node else _PYTHON)}
