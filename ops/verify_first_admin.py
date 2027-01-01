"""Test a clean, console-first NAS deployment from its ZIP in a temporary directory."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

installer = Path(sys.argv[1])
with tempfile.TemporaryDirectory() as dest:
    env = {
        **os.environ,
        "STATE_DIR": str(Path(dest) / "data"),
        "ARCHIVE_HOST": "dadoubao.example.com",
        "DDB_PRIVATE_FIRST": "1",
        "PYTHONPATH": "",
    }
    with ZipFile(installer) as bundle:
        assert not bundle.testzip()
        bundle.extractall(dest)
    path = Path(dest) / "dadoubao/app"

    def run(*cmd, script=None):
        subprocess.run(
            [sys.executable, "manage.py", *cmd],
            input=script,
            text=True,
            cwd=path,
            env=env,
            check=True,
        )

    run("migrate", "--noinput")
    run("prepare")
    run(
        "shell",
        script="""
import json
from django.test import Client
from django.core.management.base import CommandError
from archive.management.commands.register_admin import first_admin
from archive.models import Employee,Category,Registration
from archive.common import Problem
c=Client(HTTP_HOST='dadoubao.example.com')
def post(route,**data):
    return c.post('/api/'+route,json.dumps(data),content_type='application/json',secure=True)
assert not Employee.objects.exists()
assert '上会议案' in Category.objects.values_list('name',flat=True)
assert '大豆包' in b''.join(c.get('/',secure=True).streaming_content).decode()
info=dict(name='测试',department='测试部',login='Test',password='临时测试')
assert post('register',**info).status_code==403
assert not Employee.objects.exists()
try:
    first_admin({**info,'name':'wrong'})
except Problem:
    pass
else:
    raise AssertionError("Name validation")
first_admin(info)
assert Employee.objects.get().admin
try:
    first_admin({**info,'login':'another'})
except CommandError:
    pass
else:
    raise AssertionError('Repeated setup')
assert post('login',**info).json()['user']['admin']
assert post('register',**{**info,'login':'staff'}).json()=={'pending':True}
assert Employee.objects.count()==1 and Registration.objects.count()==1
print("PASS: clean NAS, name, categories, first user via console only, login and staff approvals")
""",
    )
