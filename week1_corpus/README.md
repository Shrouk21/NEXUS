# NEXUS | Week 1 corpus and evidence

## Run in the NEXUS root

    python -m zipfile -e NEXUS_Week1_Corpus.zip .
    python week1_corpus/verify.py --install --demo

Extract once into a new week1_corpus folder. The second command is safe to repeat. It checks the local files and evidence index, tests retrieval using the existing TF-IDF code, backs up the starter register in runs/backups and installs the combined register. A modified root register is preserved. If you changed it, compare the candidate CSV in this folder before merging manually. The standalone check uses only Python 3.11+ and needs no credentials.

    python week1_corpus/verify.py

The demo uses direct keyword queries as a smoke test. It measures neither held-out accuracy nor bid quality. The L01 rule engine still applies to the fictional pilot only. The older python week1.py --audit counts the external EU PDFs alone. Its 0/62 for fresh dates is expected. Use this folder's verifier for the new corpus.

## What enters retrieval

| Files | Role | Verified in 2026 |
| --- | --- | ---: |
| 32 UK IT procurement notice extracts | Application retrieval corpus | 32 |
| 62 EU PDF entries | External benchmark inventory, excluded from the application | 0 credited |
| 4 fictional L01 files | Development pilot, excluded from freshness credit | 0 credited |

Index only files in application_manifest.csv, filtered by family for a tender-specific request. Each extract is one distinct procurement with a unique OCID. An updated notice replaces its earlier version. Preserve the source URL, section and lot ID in citations. Reuse the extracts for requirement extraction and missing-evidence tests. Some notices refer to unavailable specifications. Request clarification where the source is insufficient. Never treat an estimated value as a mandatory ceiling without evidence. No real bids, ground-truth labels or third-party attachments are included.

The 32 extracts are from 2026. Even counting every row in the combined register gives 32 / 98 = 32.65%. Count documents once. Never count chunks, duplicate export formats, licence records or audit files as more documents. Recalculate after any additions. If all 98 entries count and no newer documents are added, a further nine older documents would bring the share below 30%. The instructor's final denominator depends on the actual corpus used.

## Evidence and attribution

Contains public sector information licensed under the Open Government Licence v3.0.
https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/

UK Cabinet Office, Find a Tender Service, 2026. Compiled 19 December 2026. The selected fields are reformatted for extraction. The excerpts omit contact fields, bidding attachments, bidder identities and awards. A contact email in free text was removed. Retain attribution and the licence link in the application and exports. Do not assume the notice licence covers attachments, personal data or third-party work.

Sources and verification procedure

1. The Open Contracting Partnership Data Registry lists the publisher, API and licence at https://data.open-contracting.org/en/publication/41 . Candidate records came from its UK 2026 OCDS dataset. Selection was purposive, focused on computing devices and related IT contracts.
2. Each row of notice_evidence.csv records the notice ID, tender URL, procurement ID, release timestamp and the publication timestamp from the matching tender notice in tender.documents. The selected date is datePublished. The timestamp and source were checked for all 32 records. For 24, the Cabinet Office API additionally confirmed the release and licence directly. For 8, the direct API was rate-limited. The source for these is the OCP compiled release, with datePublished matching its date and the publisher's licence documented at the registry. To inspect a record, match ocid and notice_id, not the date of a later award.
3. The application manifest records the SHA-256 of each normalized text extract. The script validates saved evidence locally. It does not re-fetch sources. The combined CSV in this directory is the installation snapshot. Use the root register for later edits.
4. Tender notices can be superseded or closed. Use this as a dated research corpus. This is not a set of open purchasing opportunities.

## Separate EU evidence review

External benchmark credit goes to Tamás Kiss, EU Tenders with questions for agentic checklist filling, 2026.
https://huggingface.co/datasets/tmskss/eu-tenders-with-questions-for-agentic-checklist-filling

All 62 PDFs in the pinned snapshot had distinct verified SHA-256 digests. The audit uses text and metadata, not a full legal review. The MIT label on the dataset card does not establish a reuse licence for every embedded PDF. The application excludes these documents. No EU PDFs are distributed here. Keep the existing EU results as a separate experiment and review applicable permissions before further use.

The external audit records a TED publication date for EU010 and four older printed version dates. PDF timestamps, registration numbers, signatures, dispatch dates and tender-family labels are recorded as hints only. For example EU030 shows 23 March 2017 on page 1 despite a 2026 file modification. EU046 contains ISCO and BIMCO copyright restrictions. EU042 includes Council of Europe material. Do not copy those forms into the application. An empty policy field indicates that no applicable file-specific basis was established.

Policy context, with document-level exceptions retained in external_audit.csv

- European Schools https://www.eursc.eu/en/legal-notice
- TED notices https://ted.europa.eu/en/legal-notice
- European Commission https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32011D0833
- EMSA https://www.emsa.europa.eu/disclaimer.html
- EMSA call published on 4 March 2026 https://emsa.europa.eu/procurement/calls/item/5643-emsa-2026-cpn-0010.html . This date applies to the call. It does not date each attachment.
