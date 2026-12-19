# NEXUS Week 1

## Start offline

Read the four fictional files under pilot/inputs. Give only those to the agent. Ask it to check each requirement, cite the rule and the offer section, identify missing terms, calculate totals and shortlist eligible bids for human review. Compare with pilot/reference/answer_key.json. Keep that file outside retrieval. This case is for development and must stay out of the 40 final tests.

## Download and reproduce the retrieval experiment

Extract the ZIP to a short local Windows path and open PowerShell in the folder containing download.py. Use Python 3.11 or 3.12.

    py -3.11 -m venv .venv
    .\.venv\Scripts\python.exe download.py
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe retrieval.py

The downloader uses the Python standard library. It gets the upstream data card, question file and 62 PDFs from Hugging Face into eu/ and checks their SHA-256 digests against snapshot.json. Rerun it if interrupted. Retrieval runs locally without API keys or GPU. If you have Python 3.12, replace -3.11 with -3.12.

## Data and evaluation boundaries

Tamás Kiss (2026), EU Tenders with questions for agentic checklist filling.
https://huggingface.co/datasets/tmskss/eu-tenders-with-questions-for-agentic-checklist-filling

The collection has real tenders and LLM-assisted questions. Inspect reference answers before interpreting later answer quality. Treat the only split as external evaluation data even though its upstream name is train. Never use its answers, reasoning notes or relevant document lists as model inputs. Do not index any files except the PDFs. Supply a question and the associated tender collection to the retriever. The document collection is known in this test.

The baseline extracts native text using PyMuPDF, fits an English TF-IDF vocabulary within each family and ranks complete documents by cosine similarity. Ties use filename order. Source names come from the reference key only when scoring. No OCR or generated answers were used.

The 81 answerable questions have at least one source. The other 16 are excluded by question type and should be used later to score abstention. One unanswerable item lists a source. See results/retrieval.csv for ranks, results/summary.json for averages. Rerunning retrieval.py saves fresh copies under runs without changing the reference results. Save subsequent configurations separately.

- Hit@1 is the fraction of queries whose first result is a relevant document.
- Recall@3 is the fraction of gold documents retrieved in the top three for each query, averaged across queries.
- All sources@3 counts queries for which the full gold set is in the top three. Inspect source counts greater than three before interpreting misses.

Keep the same 81 questions and family pools for dense and hybrid retrieval. If you index passages, aggregate to distinct PDF names before scoring. Record these as your own results. Compare vendor decisions on a separate test with verified bid and requirement labels. Keep variations of the same procurement together when splitting by tender family.

The partial corpus_manifest.csv inventories all PDFs plus the fictional pilot. Verify individual dates, permission and any personal information before using external documents in the application. Confirm the 30% requirement from actual publication or update dates. The repository label alone does not establish individual publication dates. Do not redistribute third-party documents without appropriate rights.

## Optional general benchmark

https://huggingface.co/datasets/microsoft/XL-DocBench
The official quickstart passed on the release containing 1,345 questions. The included results/xl_smoke.txt summarizes the validation only. The official test uses supplied fixture answers. It did not test a NEXUS model. Source PDFs, benchmark files and evaluator code for XL-DocBench are separate from this starter.

## Next experiment

Look at the cases where all_at_3 is 0 and compare file ranks with a second retrieval method. Use the independent laptop examples to tune parameters, then freeze them before evaluating the public questions. For procurement, check compliance macro F1, exact shortlist accuracy and false approvals. A correct request for clarification on missing mandatory evidence must be distinguished from an explicit failure.
