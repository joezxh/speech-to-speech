from app.db.database import SessionLocal
from sqlalchemy import text
import re

db = SessionLocal()
try:
    rows = db.execute(text("SELECT workload_id, model FROM ops_workload WHERE machine_id='pipeline-1' AND kind='pipeline'" )).fetchall()
    for wl_id, model_raw in rows:
        print(f'workload_id={wl_id}')
        print(f'  raw   = {model_raw!r}')
        bad = re.compile(r'[,\s]+')
        good = re.compile(r'(?:[,\s]*·[,\s]*|[,\s]+)')
        print(f'  bad   = {[x for x in bad.split(model_raw or "") if x]!r}')
        print(f'  good  = {[x for x in good.split(model_raw or "") if x]!r}')
finally:
    db.close()
