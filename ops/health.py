import http.client
import os

conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=4)
conn.request("GET", "/api/session", headers={"Host": os.environ["ARCHIVE_HOST"]})
if conn.getresponse().status != 200:
    raise SystemExit(1)
