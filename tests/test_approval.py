def test_approval_required_for_distribution(client):
    result=client.post("/api/workflows/email",json={"job_id":"missing","recipient":"student@example.test"})
    assert result.status_code==409

def test_generate_requires_selected_documents(client):
    assert client.post("/api/generate",params={"topic":"Biology"}).status_code==422

def test_teacher_token_is_enforced(client):
    assert client.post("/api/jobs/missing/approval",json={"decision":"approve"}).status_code==401
