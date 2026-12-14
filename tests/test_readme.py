import json
import re
from pathlib import Path

README = Path(__file__).resolve().parent.parent / "README.md"


def _text() -> str:
    return README.read_text(encoding="utf-8")


def test_readme_documenta_comandos():
    text = _text()
    assert "uv run pytest" in text
    assert "uv run mcp dev" in text


def test_readme_snippet_mcp_json_valido():
    blocks = re.findall(r"```json\n(.*?)```", _text(), re.DOTALL)
    assert blocks
    data = json.loads(blocks[0])
    server = data["mcpServers"]["mcp-devops-iox"]
    assert server["command"] == "uv"
    assert "--directory" in server["args"]


def test_readme_avisa_que_nao_aplica_terraform():
    text = _text()
    assert "não executa `terraform apply`" in text
    assert "Engenheiro" in text
