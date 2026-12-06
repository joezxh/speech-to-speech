from app.db.database import SessionLocal
from app.services import machine_relation_service
import json

db = SessionLocal()
try:
    detail = machine_relation_service.build_relation_detail(db, 'pipeline-1')
    ulm = sum(1 for m in detail['models'] if not m['inRegistry'])
    uvs = sum(1 for s in detail['services'] if not s['verifiedAt'] or s['agentState'] != 'ok')
    print('unlinked_models  (from detail): %d' % ulm)
    print('unverified_services (from detail): %d' % uvs)
    print()
    print('=== MODEL ROWS ===')
    for m in detail['models']:
        print('  %-40s inRegistry=%s' % (m['modelId'], m['inRegistry']))
finally:
    db.close()
