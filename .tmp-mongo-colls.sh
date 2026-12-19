#!/bin/bash
echo "=AUTH-ADMIN-DOMAIN="
kubectl exec -n ci kr-mongodb-0 -- mongo -u root -p zadig --authenticationDatabase admin --quiet --eval "db.getSiblingDB('zadig').getCollectionNames().join(String.fromCharCode(10))" 2>&1 | head -30
echo "=COUNTS="
kubectl exec -n ci kr-mongodb-0 -- mongo -u root -p zadig --authenticationDatabase admin --quiet --eval "var d=db.getSiblingDB('zadig'); d.getCollectionNames().forEach(function(c){print(c+' '+d[c].count())})" 2>&1 | head -40