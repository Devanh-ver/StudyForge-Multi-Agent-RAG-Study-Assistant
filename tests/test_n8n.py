import json
from pathlib import Path

def test_importable_n8n_workflow_contains_trigger_and_record_callback():
    path=Path(__file__).parents[1]/"n8n"/"workflows"/"study_assistant.json"
    workflow=json.loads(path.read_text(encoding="utf-8"));names={n["name"] for n in workflow["nodes"]}
    assert "Application Trigger" in names and "Record Application Result" in names
