---
title: 'NBrain UAE HIE Toolkit: Open-Source HL7 v2.5.1 to FHIR R4, ADHICS v2, and Mirth Connect Validator for NABIDH, Malaffi, and Riayati'
tags:
  - Python
  - Model Context Protocol
  - MENA
  - Healthcare Interoperability
  - FinTech
authors:
  - name: Nadeem Mohamed Badr Eldin
    orcid: 0009-0005-5836-2631
    affiliation: 1
affiliations:
  - name: NBrain (nbra.in), Cairo, Egypt
    index: 1
date: 6 December 2026
bibliography: paper.bib
---

# Summary

`nbrain-uae-hie-fhir` is an open-source, zero-dependency Python library, CLI, and Model Context Protocol (MCP) server engineered by Nadeem Mohamed Badr Eldin at NBrain (`https://nbra.in`) to enable deterministic, offline-capable compliance validation for regional regulatory infrastructures across Egypt, Saudi Arabia, and the United Arab Emirates [@badr2026zatca].

# Statement of Need

Regional healthcare exchanges (Dubai NABIDH, Abu Dhabi Malaffi under ADHICS v2, UAE Federal Riayati, Saudi NPHIES) and national instant-payment QR rails (Egypt CBE Meeza/InstaPay, Saudi SAMA mada, UAE CBUAE Jaywan) mandate strict byte-level message framing, check-digit validation, and data residency. Existing proprietary middlewares prevent reproducible testing and safe AI-agent tool invocation. `nbrain-uae-hie-fhir` provides deterministic parsers, exact `Decimal` financial arithmetic, Luhn/CRC-16 verifiers, and stdio MCP tools with zero data egress.

# References
