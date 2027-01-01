"""Run with the project Python. Uses only a temporary private installation."""

import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as temp:
    base = Path(temp)
    state = base / "first"

    def run(*args, source=None):
        env = {**os.environ, "STATE_DIR": str(state), "ARCHIVE_HOST": ""}
        subprocess.run(
            [sys.executable, "manage.py", *args],
            cwd=root,
            env=env,
            input=source,
            text=True,
            check=True,
        )

    run("migrate", "archive", "0002")
    run(
        "shell",
        source="""
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.contrib.auth.hashers import make_password
from archive.accounts import vault
from archive.records import path
apps=MigrationExecutor(connection).loader.project_state([("archive","0002_work_version")]).apps
Department,Employee,Record,Audit,Work=[apps.get_model("archive",name) for name in ("Department","Employee","Record","Audit","Work")]
dep=Department.objects.create(name='业务部')
user=Employee.objects.create(login='staff',name='周',admin=True,password=make_password('sample-local-password'),otp=vault.encrypt(b'sample').decode(),department=dep)
f=Record.objects.create(title='年度报表',category='对外报送',name='report.txt',size=4,author=user.name,department=dep,owner=user)
f.departments.add(dep)
path(f).write_bytes(b'data')
Audit.objects.create(actor='staff',action='上传',target=f.title)
Work.objects.create(title="协作稿",kind="sheet",author=user.name,owner=user)
""",
    )
    run("migrate", "--noinput")
    run("prepare")
    with tarfile.open(base / "state.tar", "w") as tar:
        tar.add(state, arcname=".")
    state = base / "restored"
    with tarfile.open(base / "state.tar") as tar:
        tar.extractall(state, filter="data")
    run("migrate", "--noinput")
    run("prepare")
    run(
        "shell",
        source="""
from archive.models import Work, Record, Audit
from archive.accounts import vault
from archive.records import path
from django.contrib.auth.hashers import check_password
from django.db import connection
assert connection.cursor().execute("PRAGMA integrity_check").fetchone()==('ok',)
f=Record.objects.get()
assert f.folder.name=="对外报送"
assert Work.objects.get().folder_id is None
assert f.departments.get()==f.owner.department
assert check_password("sample-local-password",f.owner.password)
assert vault.decrypt(f.owner.otp.encode())==b'sample'
assert path(f).read_bytes()==b'data'
assert Audit.objects.get().target==f.title
assert Work.objects.get().owner==f.owner
print("Migration, restart and offline restore passed.")
""",
    )
