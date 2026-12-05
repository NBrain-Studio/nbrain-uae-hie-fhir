import json
import unittest
from nbrain_uae_hie import (
    audit_adhics_readiness,
    convert_hl7v2_to_fhir_r4,
    generate_mirth_channel_xml,
    validate_emirates_id,
    validate_uae_hl7v2,
)
from nbrain_uae_hie.engine import luhn_emirates_id_check
from nbrain_uae_hie.mcp_server import handle_rpc

SAMPLE_NABIDH_ORU = (
    "MSH|^~\\&|NBrainEMR|DHA-F-9981|NABIDH|DHA|20261206013000||ORU^R01|MSG-UAE-001|P|2.5.1\r"
    "PID|1||MRN88412^^^DHA-F-9981^MR||AlMaktoum^Rashid^Saeed||19880514|M|||||||||||784-1988-1234567-{cd}\r"
    "PV1|1|O|RAD^101^1\r"
    "OBR|1|ORD100|FIL100|71045^Chest X-Ray Single View^CPT\r"
    "OBX|1|NM|8867-4^Heart rate^LN||74|/min|60-100|N|||F"
)


class TestUaeHieToolkit(unittest.TestCase):
    def test_emirates_id_luhn_and_validation(self):
        base14 = "78419881234567"
        cd = luhn_emirates_id_check(base14)
        valid_id = f"784-1988-1234567-{cd}"
        res = validate_emirates_id(valid_id)
        self.assertTrue(res["valid"])
        self.assertEqual(res["birth_year"], 1988)

        bad_res = validate_emirates_id(f"784-1988-1234567-{(cd + 1) % 10}")
        self.assertFalse(bad_res["valid"])

    def test_nabidh_and_malaffi_validation_and_fhir_conversion(self):
        cd = luhn_emirates_id_check("78419881234567")
        msg = SAMPLE_NABIDH_ORU.format(cd=cd)
        v = validate_uae_hl7v2(msg, "NABIDH")
        self.assertTrue(v["valid"])
        self.assertEqual(v["compliance_score"], 100)

        bundle = convert_hl7v2_to_fhir_r4(msg, "NABIDH")
        self.assertEqual(bundle["resourceType"], "Bundle")
        rtypes = [e["resource"]["resourceType"] for e in bundle["entry"]]
        self.assertEqual(rtypes, ["Patient", "Encounter", "Observation"])

    def test_adhics_and_mirth_and_mcp(self):
        adhics = audit_adhics_readiness(
            {
                "tls_min_1_2": True,
                "mtls_enabled": True,
                "uae_data_residency": True,
                "audit_event_logging": True,
                "rbac_mfa_enforced": True,
                "dicom_phi_deid_for_ai": True,
            }
        )
        self.assertTrue(adhics["ready_for_onboarding"])
        self.assertEqual(adhics["score"], 100)

        xml_str = generate_mirth_channel_xml("NABIDH_Prod", "NABIDH", 6661)
        self.assertIn('<channel version="4.4.0">', xml_str)

        rpc = handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        self.assertEqual(len(rpc["result"]["tools"]), 5)


if __name__ == "__main__":
    unittest.main()
