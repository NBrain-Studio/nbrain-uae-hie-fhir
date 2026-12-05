# Install NBrain UAE HIE (NABIDH / Malaffi / Riayati) MCP Server

Zero-dependency Python 3.10+ MCP server for validating UAE healthcare HL7 v2.5.1 messages, converting to FHIR R4 Bundles, checking 15-digit Emirates IDs (`784-...`), auditing Abu Dhabi ADHICS v2 controls, and generating Mirth Connect 4.x channels.

## Quick Setup (Cline / Claude Desktop / Cursor / Antigravity)

1. Clone and install:
```bash
git clone https://github.com/NBrain-Studio/nbrain-uae-hie-fhir.git
cd nbrain-uae-hie-fhir
pip install -e .
```

2. Add to `mcpServers`:
```json
{
  "mcpServers": {
    "nbrain-uae-hie-fhir": {
      "command": "python",
      "args": ["-m", "nbrain_uae_hie.mcp_server"]
    }
  }
}
```
