curl -X POST http://localhost:8022/memories \
  -H "Content-Type: application/json" \
  -H "X-Storage-Name: bruno" \
  -H "X-Storage-Key: 2USikC3QULnOnAnr0FQ4j5nxCgFAROMiqFaxhUAfK9E" \
  -d '{
        "content": "User is building a budgeting app called CashBudee",
        "metadata": {"source": "wiki"}
      }'

# Search memories
curl "http://localhost:8022/memories/search?q=capital&k=3" \
  -H "X-Storage-Name: bruno" \
  -H "X-Storage-Key: 2USikC3QULnOnAnr0FQ4j5nxCgFAROMiqFaxhUAfK9E"

  ---

curl -X POST http://localhost:8022/storages \
  -H "Content-Type: application/json" \
  -d '{"storage_name":"bruno"}'

curl -X DELETE http://localhost:8022/memories/b4d063a6-02ef-4224-801d-ac027da1e2a9 \
  -H "X-Storage-Name: demo" \
  -H "X-Storage-Key: WKUhS_p_CU7Kah24b3Vt9nLe7oJel4k-28L7R1reaHw"

curl -X POST http://memory-api:8000/memories \
  -H "Content-Type: application/json" \
  -H "X-Storage-Name: bruno" \
  -H "X-Storage-Key: 2USikC3QULnOnAnr0FQ4j5nxCgFAROMiqFaxhUAfK9E" \
  -d '{
        "content": "User is building a budgeting app called CashBudee",
        "metadata": {"source": "wiki"}
      }'
