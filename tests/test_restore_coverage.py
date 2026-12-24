import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import textwrap
import unittest
from unittest.mock import patch, MagicMock

ACTION = Path(__file__).resolve().parents[1] / 'actions/restore-coverage/action.yml'


class Restore(unittest.TestCase):
    def setUp(self):
        self.assertTrue(ACTION.is_file(), 'missing restore action')
        code = textwrap.dedent(ACTION.read_text().split("<<'PY'\n")[1]).rsplit('\nPY', 1)[0]
        self.action = {'__name__': 'test'}
        exec(code, self.action)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(TASK='web1', TOKEN='fake', GITHUB_REPOSITORY='owner/project',
                        RUNNER_TEMP=tmp.name, GITHUB_OUTPUT=str(self.root/'out'))

    def check(self, data, restored=False, status=200, receipt=None):
        data = data if isinstance(data, bytes) else gzip.compress(json.dumps(data).encode())
        proof = 'a'*40 + ':' + hashlib.sha256(data).hexdigest()
        self.env['RECEIPT'] = proof if receipt is None else receipt
        connection = MagicMock()
        response = connection.return_value.getresponse.return_value
        response.status = status
        response.read.side_effect = lambda limit: data[:limit]
        output = self.root/'out'
        output.write_text('')
        with patch('http.client.HTTPSConnection', connection):
            result = self.action['main'](self.env)
        self.assertEqual(result, int(receipt == 'failure'))
        if receipt == 'failure':
            return
        values = dict(line.split('=', 1) for line in output.read_text().splitlines())
        self.assertEqual(values['restored'], str(restored).lower())
        if not restored:
            self.assertFalse(values.get('path'))
            return
        path = Path(values['path'])
        self.assertTrue(path.is_absolute() and path.is_relative_to(self.root))
        return {p.name:p.read_text() for p in path.iterdir()}

    def test_exact_files(self):
        script = dict(scriptId='1', url='file:///work/test.js', functions=[
            dict(functionName='', ranges=[dict(startOffset=0,endOffset=32,count=1)], isBlockCoverage=True)])
        for task, files in [('web1', {'blob-1.json':'[["1","2","3",null,1,"4"],"4.0",[],[],{}]'}),
                            ('core3', {'coverage-12-123-1.json':json.dumps(dict(result=[script])),
                                       'coverage-12-123-0.json':'{"result":[]}'})]:
            self.env['TASK'] = task
            self.assertEqual(self.check(dict(task=task, files=files), True), files)

    def test_rejects_bad_reports(self):
        valid = dict(task='web1', files={'blob-1.json':'[["1","2","3",null,1,"4"],"4.0",[],[],{}]'})
        for receipt in ('failure','hosted','','success','a'*40+':'+'0'*64):
            self.check(valid, receipt=receipt)
        for data in (b'bad', gzip.compress(b'\xff'), valid | dict(task='web2'),
                     valid | dict(files={}), valid | dict(files={'../blob-1.json':'[]'}),
                     valid | dict(files={'blob-1.json':'{}'}), valid | dict(files={'blob-1.json':'['})):
            self.check(data)
        self.check(valid, status=302)
        for limit in ('COMPRESSED','EXPANDED'):
            with patch.dict(self.action,{limit:8}):
                self.check(valid)
        self.env['TASK'] = 'core2'
        for name, body in [('coverage-1-2-3.json','[]'), ('bad.json','{"result":[]}')]:
            self.check(dict(task='core2', files={name:body}))

    def test_empty_and_malformed_coverage(self):
        for body in ('[]', '[[]]', '["123456"]', '[[1,2,3]]'):
            self.check(dict(task='web1', files={'blob-1.json':body}))
        self.env['TASK'] = 'core1'
        for items in ([], [None], [{}], [dict(scriptId='12', url='x', functions=[{}])]):
            self.check(dict(task='core1', files={'coverage-1-2-3.json':json.dumps(dict(result=items))}))

    def test_large_shard(self):
        files = {'blob-1.json':'[["1","2","3",null,1,"4"],"4.0",[],[],{}]'}
        raw = json.dumps(dict(task='web1', files=files)).encode() + b' ' * (21 * 1024**2)
        self.check(gzip.compress(raw, compresslevel=0))
        self.env['TASK'] = 'core2'
        files = {'coverage-1-2-3.json':json.dumps(dict(result=[
            dict(scriptId='1', url='file:///work/test.js', functions=[])]))}
        raw = json.dumps(dict(task='core2', files=files)).encode() + b' ' * (21 * 1024**2)
        self.assertEqual(self.check(gzip.compress(raw, compresslevel=0), True), files)
