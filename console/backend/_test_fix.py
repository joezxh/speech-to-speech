from app.db.database import SessionLocal
from app.services.pipe_agent_sync_service import on_heartbeat
import datetime

db = SessionLocal()
try:
    before = db.execute(text('''
        SELECT reported_at FROM pipe_engine_snapshot WHERE machine_id='pipeline-1'
    ''')).fetchone()
    print(f'before reported_at: {before[0]}')
    
    on_heartbeat(db, 'pipeline-1', '65f029d3bf865683')
    
    db.close()
    db = SessionLocal()
    after = db.execute(text('''
        SELECT reported_at FROM pipe_engine_snapshot WHERE machine_id='pipeline-1'
    ''')).fetchone()
    now = datetime.datetime.now(datetime.timezone.utc)
    age = (now - after[0]).total_seconds()
    print(f'after  reported_at: {after[0]}  age={age:.0f}s')
finally:
    db.close()
