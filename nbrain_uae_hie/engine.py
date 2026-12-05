"""Core validation, HL7 v2.5.1 <-> FHIR R4 conversion, ADHICS v2 audit, and Mirth Connect XML generator
for UAE Health Information Exchanges:
- NABIDH (Dubai Health Authority - DHA)
- Malaffi (Department of Health - Abu Dhabi / ADHICS v2)
- Riayati (UAE Federal MoHAP National Unified Medical Record - NUMR)

Author: Eng. Nadeem Mohamed Badr Eldin (https://nadeembadr.com | https://nbra.in)
License: MIT
"""
from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any
from xml.sax.saxutils import escape as xml_escape

EMIRATES_ID_OID = "urn:oid:2.16.840.1.113883.3.8791"
UAE_HIE_PROFILES = {
    "NABIDH": {
        "authority": "Dubai Health Authority (DHA)",
        "hl7_version": "2.5.1",
        "required_segments_adt": ["MSH", "EVN", "PID", "PV1"],
        "required_segments_oru": ["MSH", "PID", "OBR", "OBX"],
        "coding_systems": ["ICD-10-CM", "CPT", "LOINC", "SNOMED-CT"],
    },
    "MALAFFI": {
        "authority": "Department of Health - Abu Dhabi (DoH)",
        "hl7_version": "2.5.1",
        "required_segments_adt": ["MSH", "EVN", "PID", "PV1", "IN1"],
        "required_segments_oru": ["MSH", "PID", "PV1", "OBR", "OBX"],
        "coding_systems": ["ICD-10-AM", "CPT-4", "LOINC", "SNOMED-CT"],
    },
    "RIAYATI": {
        "authority": "UAE Ministry of Health and Prevention (MoHAP - NUMR)",
        "hl7_version": "2.5.1",
        "required_segments_adt": ["MSH", "EVN", "PID", "PV1"],
        "required_segments_oru": ["MSH", "PID", "OBR", "OBX"],
        "coding_systems": ["ICD-10", "CPT", "LOINC", "SNOMED-CT"],
    },
}


def luhn_emirates_id_check(digits_15: str) -> int:
    """Calculate the Luhn check digit for the first 14 digits of a 15-digit UAE Emirates ID (784...)."""
    if len(digits_15) < 14 or not digits_15[:14].isdigit():
        raise ValueError("Expected at least 14 numeric digits starting with 784")
    total = 0
    for idx, ch in enumerate(digits_15[:14]):
        d = int(ch)
        if idx % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - (total % 10)) % 10


def validate_emirates_id(raw_id: str) -> dict[str, Any]:
    """Validate UAE Emirates ID (784-YYYY-NNNNNNN-C) structure, birth year plausibility, and Luhn check digit."""
    cleaned = re.sub(r"[\s\-]", "", (raw_id or "").strip())
    issues: list[str] = []
    if not re.fullmatch(r"\d{15}", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "formatted": raw_id,
            "country_prefix": cleaned[:3] if len(cleaned) >= 3 else "",
            "birth_year": None,
            "expected_check_digit": None,
            "issues": ["Emirates ID must contain exactly 15 digits (784-YYYY-NNNNNNN-C)."],
        }
    if not cleaned.startswith("784"):
        issues.append("Country ISO numeric prefix must be 784 (United Arab Emirates).")
    birth_year = int(cleaned[3:7])
    if birth_year < 1900 or birth_year > 2100:
        issues.append(f"Birth year segment {birth_year} is outside valid range 1900..2100.")
    expected_cd = luhn_emirates_id_check(cleaned)
    actual_cd = int(cleaned[14])
    if actual_cd != expected_cd:
        issues.append(f"Luhn check digit mismatch: got {actual_cd}, expected {expected_cd}.")

    formatted = f"{cleaned[:3]}-{cleaned[3:7]}-{cleaned[7:14]}-{cleaned[14]}"
    return {
        "valid": len(issues) == 0,
        "normalized": cleaned,
        "formatted": formatted,
        "country_prefix": cleaned[:3],
        "birth_year": birth_year,
        "expected_check_digit": expected_cd,
        "issues": issues,
    }


def parse_hl7v2_message(raw_hl7: str) -> dict[str, Any]:
    """Parse an HL7 v2.x pipe-delimited clinical message into structured segments and byte/line offsets."""
    lines = [ln.strip() for ln in re.split(r"\r\n|\r|\n", (raw_hl7 or "").strip()) if ln.strip()]
    if not lines or not lines[0].startswith("MSH"):
        raise ValueError("Invalid HL7 v2 message: first segment must start with MSH")

    field_sep = lines[0][3] if len(lines[0]) > 3 else "|"
    enc_chars = lines[0][4:8] if len(lines[0]) >= 8 else "^~\\&"
    comp_sep = enc_chars[0] if enc_chars else "^"

    segments: list[dict[str, Any]] = []
    offset = 0
    for line in lines:
        parts = line.split(field_sep)
        seg_name = parts[0]
        if seg_name == "MSH":
            fields = ["MSH", field_sep] + parts[1:]
        else:
            fields = parts
        segments.append(
            {
                "segment": seg_name,
                "raw": line,
                "offset": offset,
                "length": len(line),
                "fields": fields,
            }
        )
        offset += len(line) + 1

    msh_fields = segments[0]["fields"]
    msg_type_raw = msh_fields[9] if len(msh_fields) > 9 else ""
    msg_type_parts = msg_type_raw.split(comp_sep)
    return {
        "field_separator": field_sep,
        "component_separator": comp_sep,
        "sending_application": msh_fields[3] if len(msh_fields) > 3 else "",
        "sending_facility": msh_fields[4] if len(msh_fields) > 4 else "",
        "receiving_application": msh_fields[5] if len(msh_fields) > 5 else "",
        "receiving_facility": msh_fields[6] if len(msh_fields) > 6 else "",
        "timestamp": msh_fields[7] if len(msh_fields) > 7 else "",
        "message_type": msg_type_parts[0] if msg_type_parts else "",
        "trigger_event": msg_type_parts[1] if len(msg_type_parts) > 1 else "",
        "control_id": msh_fields[10] if len(msh_fields) > 10 else "",
        "processing_id": msh_fields[11] if len(msh_fields) > 11 else "",
        "version_id": msh_fields[12] if len(msh_fields) > 12 else "",
        "segments": segments,
    }


def validate_uae_hl7v2(raw_hl7: str, exchange: str = "NABIDH") -> dict[str, Any]:
    """Validate an HL7 v2 message against NABIDH (Dubai), Malaffi (Abu Dhabi), or Riayati (Federal UAE) rules."""
    ex_key = (exchange or "NABIDH").strip().upper()
    if ex_key not in UAE_HIE_PROFILES:
        raise ValueError(f"Unsupported UAE exchange '{exchange}'. Choose NABIDH, MALAFFI, or RIAYATI.")
    profile = UAE_HIE_PROFILES[ex_key]
    parsed = parse_hl7v2_message(raw_hl7)

    errors: list[str] = []
    warnings: list[str] = []
    present_segs = [s["segment"] for s in parsed["segments"]]

    msg_family = parsed["message_type"].upper()
    if msg_family == "ADT":
        req = profile["required_segments_adt"]
    elif msg_family == "ORU":
        req = profile["required_segments_oru"]
    else:
        req = ["MSH", "PID"]

    for rseg in req:
        if rseg not in present_segs:
            errors.append(f"[{ex_key}] Missing mandatory segment '{rseg}' for {msg_family or 'clinical'} message.")

    if not parsed["control_id"]:
        errors.append(f"[{ex_key}] MSH-10 (Message Control ID) is mandatory for HIE deduplication.")
    if not parsed["sending_facility"]:
        errors.append(f"[{ex_key}] MSH-4 (Sending Facility License Code, e.g. DHA-F-XXXX / DOH-XXXX) is empty.")
    if not parsed["version_id"].startswith("2.5"):
        warnings.append(f"[{ex_key}] Recommended HL7 version is 2.5.1 (found '{parsed['version_id']}').")

    pid_seg = next((s for s in parsed["segments"] if s["segment"] == "PID"), None)
    eid_result = None
    if pid_seg:
        flds = pid_seg["fields"]
        mrn = flds[3] if len(flds) > 3 else ""
        pname = flds[5] if len(flds) > 5 else ""
        dob = flds[7] if len(flds) > 7 else ""
        sex = flds[8] if len(flds) > 8 else ""
        nat_id = flds[19] if len(flds) > 19 else ""
        if not mrn:
            errors.append(f"[{ex_key}] PID-3 (Patient Identifier List / MRN) is mandatory.")
        if not pname:
            errors.append(f"[{ex_key}] PID-5 (Patient Name) is mandatory.")
        if not dob:
            warnings.append(f"[{ex_key}] PID-7 (Date of Birth) is missing.")
        if sex not in ("M", "F", "U", "O"):
            warnings.append(f"[{ex_key}] PID-8 (Administrative Sex '{sex}') should use HL7 Table 0001 (M/F/U).")
        cand_eid = nat_id or (mrn.split("^")[0] if "784" in mrn else "")
        if cand_eid and "784" in cand_eid:
            m = re.search(r"784[\d\-]{12,15}", cand_eid)
            if m:
                eid_result = validate_emirates_id(m.group(0))
                if not eid_result["valid"]:
                    warnings.extend([f"[EmiratesID] {iss}" for iss in eid_result["issues"]])
        else:
            warnings.append(f"[{ex_key}] No 15-digit Emirates ID (784...) detected in PID-19 or PID-3; passport/visa fallback requires explicit assigning authority.")

    score = max(0, 100 - len(errors) * 20 - len(warnings) * 5)
    return {
        "exchange": ex_key,
        "authority": profile["authority"],
        "valid": len(errors) == 0,
        "compliance_score": score,
        "message_type": f"{parsed['message_type']}^{parsed['trigger_event']}".strip("^"),
        "control_id": parsed["control_id"],
        "segment_count": len(parsed["segments"]),
        "emirates_id_check": eid_result,
        "errors": errors,
        "warnings": warnings,
    }


def _hl7_ts_to_iso(ts: str) -> str:
    clean = re.sub(r"\D", "", ts or "")
    if len(clean) >= 14:
        return f"{clean[:4]}-{clean[4:6]}-{clean[6:8]}T{clean[8:10]}:{clean[10:12]}:{clean[12:14]}Z"
    if len(clean) >= 8:
        return f"{clean[:4]}-{clean[4:6]}-{clean[6:8]}"
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def convert_hl7v2_to_fhir_r4(raw_hl7: str, exchange: str = "NABIDH") -> dict[str, Any]:
    """Deterministically transform a UAE HL7 v2 ADT/ORU message into a FHIR R4 Transaction Bundle."""
    parsed = parse_hl7v2_message(raw_hl7)
    comp = parsed["component_separator"]
    ex_key = (exchange or "NABIDH").strip().upper()

    entries: list[dict[str, Any]] = []
    patient_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"uae-patient-{parsed['control_id'] or 'default'}"))

    pid = next((s for s in parsed["segments"] if s["segment"] == "PID"), None)
    if pid:
        flds = pid["fields"]
        mrn_raw = (flds[3] if len(flds) > 3 else "UNKNOWN").split(comp)[0]
        patient_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"{parsed['sending_facility']}:{mrn_raw}"))
        name_parts = (flds[5] if len(flds) > 5 else "Unknown^Patient").split(comp)
        family = name_parts[0] if name_parts else "Unknown"
        given = [p for p in name_parts[1:3] if p]
        gender_map = {"M": "male", "F": "female", "O": "other", "U": "unknown"}
        gender = gender_map.get((flds[8] if len(flds) > 8 else "U").upper(), "unknown")
        dob = _hl7_ts_to_iso(flds[7])[:10] if len(flds) > 7 and flds[7] else None
        identifiers = [
            {
                "system": f"https://hie.nbra.in/uae/{ex_key.lower()}/facility/{parsed['sending_facility'] or 'FAC'}/mrn",
                "value": mrn_raw,
            }
        ]
        nat_id = flds[19] if len(flds) > 19 else ""
        if nat_id:
            identifiers.append({"system": EMIRATES_ID_OID, "value": re.sub(r"[\s\-]", "", nat_id)})

        pat_res: dict[str, Any] = {
            "resourceType": "Patient",
            "id": patient_id,
            "meta": {"profile": [f"https://nbra.in/fhir/uae-{ex_key.lower()}/StructureDefinition/UAEPatient"]},
            "identifier": identifiers,
            "name": [{"family": family, "given": given or ["Unknown"]}],
            "gender": gender,
        }
        if dob:
            pat_res["birthDate"] = dob
        entries.append(
            {
                "fullUrl": f"urn:uuid:{patient_id}",
                "resource": pat_res,
                "request": {"method": "PUT", "url": f"Patient/{patient_id}"},
            }
        )

    pv1 = next((s for s in parsed["segments"] if s["segment"] == "PV1"), None)
    if pv1:
        flds = pv1["fields"]
        enc_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"enc:{parsed['control_id']}"))
        cls_code = (flds[2] if len(flds) > 2 else "AMB") or "AMB"
        cls_map = {"I": "IMP", "O": "AMB", "E": "EMER"}
        entries.append(
            {
                "fullUrl": f"urn:uuid:{enc_id}",
                "resource": {
                    "resourceType": "Encounter",
                    "id": enc_id,
                    "status": "in-progress",
                    "class": {
                        "system": "http://terminology.hl7.org/CodeSystem/v3-ActCode",
                        "code": cls_map.get(cls_code, cls_code),
                    },
                    "subject": {"reference": f"urn:uuid:{patient_id}"},
                },
                "request": {"method": "POST", "url": "Encounter"},
            }
        )

    for idx, obx in enumerate(s for s in parsed["segments"] if s["segment"] == "OBX"):
        flds = obx["fields"]
        obs_id = str(uuid.uuid5(uuid.NAMESPACE_OID, f"obs:{parsed['control_id']}:{idx}"))
        code_parts = (flds[3] if len(flds) > 3 else "UNK^Observation^LN").split(comp)
        val_raw = flds[5] if len(flds) > 5 else ""
        units = (flds[6] if len(flds) > 6 else "").split(comp)[0]
        obs_res: dict[str, Any] = {
            "resourceType": "Observation",
            "id": obs_id,
            "status": "final",
            "code": {
                "coding": [
                    {
                        "system": "http://loinc.org",
                        "code": code_parts[0] if code_parts else "UNK",
                        "display": code_parts[1] if len(code_parts) > 1 else "Clinical Observation",
                    }
                ]
            },
            "subject": {"reference": f"urn:uuid:{patient_id}"},
        }
        try:
            obs_res["valueQuantity"] = {"value": float(val_raw), "unit": units or "1"}
        except ValueError:
            obs_res["valueString"] = val_raw
        entries.append(
            {
                "fullUrl": f"urn:uuid:{obs_id}",
                "resource": obs_res,
                "request": {"method": "POST", "url": "Observation"},
            }
        )

    return {
        "resourceType": "Bundle",
        "id": str(uuid.uuid5(uuid.NAMESPACE_OID, f"bundle:{parsed['control_id'] or 'uae'}")),
        "meta": {"lastUpdated": _hl7_ts_to_iso(parsed["timestamp"])},
        "type": "transaction",
        "entry": entries,
    }


def audit_adhics_readiness(config: dict[str, Any]) -> dict[str, Any]:
    """Evaluate Abu Dhabi ADHICS v2 & UAE Federal Health Data Residency technical controls."""
    checks = [
        ("tls_min_1_2", bool(config.get("tls_min_1_2")), "Enforce TLS 1.2/1.3 with strong AEAD cipher suites (ADHICS TC-5.2)."),
        ("mtls_enabled", bool(config.get("mtls_enabled")), "Configure Mutual TLS (mTLS) client certificate for Malaffi/NABIDH VPN/HTTPS gateway."),
        ("uae_data_residency", bool(config.get("uae_data_residency")), "Host patient PHI strictly inside UAE borders per UAE Federal Law No. 2 of 2019."),
        ("audit_event_logging", bool(config.get("audit_event_logging")), "Retain tamper-evident FHIR AuditEvent / ATNA syslog trails for >= 5 years."),
        ("rbac_mfa_enforced", bool(config.get("rbac_mfa_enforced")), "Enforce Role-Based Access Control and MFA for all EMR/PACS clinical operators."),
        ("dicom_phi_deid_for_ai", bool(config.get("dicom_phi_deid_for_ai")), "Strip DICOM header & burned-in pixel PHI before external AI inference."),
    ]
    passed = [cid for cid, ok, _ in checks if ok]
    gaps = [{"control": cid, "remediation": rem} for cid, ok, rem in checks if not ok]
    score = round(len(passed) * 100 / len(checks))
    return {
        "standard": "UAE ADHICS v2 & Federal Law No. 2/2019",
        "score": score,
        "ready_for_onboarding": len(gaps) == 0,
        "passed_controls": passed,
        "gaps": gaps,
    }


def generate_mirth_channel_xml(
    channel_name: str = "NBrain_NABIDH_ADT_Outbound",
    exchange: str = "NABIDH",
    listen_port: int = 6661,
    endpoint_url: str = "https://staging.nabidh.gov.ae/fhir/r4/Bundle",
) -> str:
    """Generate a ready-to-import Mirth Connect / NextGen Connect 4.x MLLP-to-HTTPS channel XML."""
    cid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"nbrain.mirth.{channel_name}.{exchange}"))
    digest = hashlib.sha256(f"{channel_name}:{exchange}:{endpoint_url}".encode("utf-8")).hexdigest()[:12]
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<channel version="4.4.0">
  <id>{cid}</id>
  <nextMetaDataId>2</nextMetaDataId>
  <name>{xml_escape(channel_name)}</name>
  <description>Generated by NBrain UAE HIE Toolkit ({xml_escape(exchange)}) - SHA256:{digest} - https://nbra.in</description>
  <revision>1</revision>
  <sourceConnector version="4.4.0">
    <metaDataId>0</metaDataId>
    <name>HIS_MLLP_Listener</name>
    <transportName>TCP Listener</transportName>
    <mode>SOURCE</mode>
    <enabled>true</enabled>
    <properties class="com.mirth.connect.connectors.tcp.TcpReceiverProperties" version="4.4.0">
      <listenerConnectorProperties version="4.4.0">
        <host>127.0.0.1</host>
        <port>{int(listen_port)}</port>
      </listenerConnectorProperties>
      <transmissionModeProperties class="com.mirth.connect.model.transmission.framemode.FrameModeProperties">
        <startOfMessageBytes>0B</startOfMessageBytes>
        <endOfMessageBytes>1C0D</endOfMessageBytes>
      </transmissionModeProperties>
      <charsetEncoding>UTF-8</charsetEncoding>
      <respondOnNewConnection>0</respondOnNewConnection>
    </properties>
  </sourceConnector>
  <destinationConnectors>
    <connector version="4.4.0">
      <metaDataId>1</metaDataId>
      <name>{xml_escape(exchange)}_HTTPS_Gateway</name>
      <transportName>HTTP Sender</transportName>
      <mode>DESTINATION</mode>
      <enabled>true</enabled>
      <properties class="com.mirth.connect.connectors.http.HttpDispatcherProperties" version="4.4.0">
        <host>{xml_escape(endpoint_url)}</host>
        <method>POST</method>
        <contentType>application/fhir+json</contentType>
        <charset>UTF-8</charset>
      </properties>
    </connector>
  </destinationConnectors>
</channel>
"""
