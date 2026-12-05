"""MCP Server (JSON-RPC 2.0 over stdio) for NBrain UAE HIE (NABIDH, Malaffi, Riayati) HL7 v2 & FHIR R4."""
from __future__ import annotations

import json
import sys
from typing import Any

from .engine import (
    audit_adhics_readiness,
    convert_hl7v2_to_fhir_r4,
    generate_mirth_channel_xml,
    validate_emirates_id,
    validate_uae_hl7v2,
)

TOOLS = [
    {
        "name": "validate_uae_hl7v2",
        "description": "Validate an HL7 v2.5.1 clinical message (ADT/ORU) against UAE NABIDH (Dubai), Malaffi (Abu Dhabi), or Riayati (MoHAP) rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_hl7": {"type": "string", "description": "Raw pipe-delimited HL7 v2 message starting with MSH."},
                "exchange": {"type": "string", "enum": ["NABIDH", "MALAFFI", "RIAYATI"], "default": "NABIDH"},
            },
            "required": ["raw_hl7"],
        },
    },
    {
        "name": "convert_hl7v2_to_fhir_r4",
        "description": "Convert a UAE HL7 v2 clinical message into a compliant HL7 FHIR R4 Transaction Bundle (Patient, Encounter, Observation).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "raw_hl7": {"type": "string"},
                "exchange": {"type": "string", "enum": ["NABIDH", "MALAFFI", "RIAYATI"], "default": "NABIDH"},
            },
            "required": ["raw_hl7"],
        },
    },
    {
        "name": "validate_emirates_id",
        "description": "Validate a 15-digit UAE Emirates ID (784-YYYY-NNNNNNN-C) including prefix, birth year, and Luhn check digit.",
        "inputSchema": {
            "type": "object",
            "properties": {"emirates_id": {"type": "string"}},
            "required": ["emirates_id"],
        },
    },
    {
        "name": "audit_adhics_readiness",
        "description": "Score hospital/clinic technical controls against Abu Dhabi ADHICS v2 & UAE Federal Law No. 2/2019 health data residency.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tls_min_1_2": {"type": "boolean"},
                "mtls_enabled": {"type": "boolean"},
                "uae_data_residency": {"type": "boolean"},
                "audit_event_logging": {"type": "boolean"},
                "rbac_mfa_enforced": {"type": "boolean"},
                "dicom_phi_deid_for_ai": {"type": "boolean"},
            },
        },
    },
    {
        "name": "generate_mirth_channel_xml",
        "description": "Generate a Mirth Connect / NextGen Connect 4.x MLLP-to-HTTPS FHIR channel XML for NABIDH, Malaffi, or Riayati.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "channel_name": {"type": "string", "default": "NBrain_NABIDH_ADT_Outbound"},
                "exchange": {"type": "string", "default": "NABIDH"},
                "listen_port": {"type": "integer", "default": 6661},
                "endpoint_url": {"type": "string", "default": "https://staging.nabidh.gov.ae/fhir/r4/Bundle"},
            },
        },
    },
]


def handle_rpc(req: dict[str, Any]) -> dict[str, Any] | None:
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params") or {}
    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "nbrain-uae-hie-fhir", "version": "1.0.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOLS}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        try:
            if name == "validate_uae_hl7v2":
                res: Any = validate_uae_hl7v2(args["raw_hl7"], args.get("exchange", "NABIDH"))
            elif name == "convert_hl7v2_to_fhir_r4":
                res = convert_hl7v2_to_fhir_r4(args["raw_hl7"], args.get("exchange", "NABIDH"))
            elif name == "validate_emirates_id":
                res = validate_emirates_id(args["emirates_id"])
            elif name == "audit_adhics_readiness":
                res = audit_adhics_readiness(args)
            elif name == "generate_mirth_channel_xml":
                res = {"xml": generate_mirth_channel_xml(**args)}
            else:
                raise ValueError(f"Unknown tool: {name}")
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}]},
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"isError": True, "content": [{"type": "text", "text": str(exc)}]},
            }
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> None:
    if "--help" in sys.argv:
        print("NBrain UAE HIE HL7 v2 & FHIR R4 MCP Server (stdio). Website: https://nbra.in")
        return
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        resp = handle_rpc(json.loads(line))
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
