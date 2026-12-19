---
pretty_name: EU Tenders with questions for agentic checklist filling
license: mit
language:
- en
task_categories:
- question-answering
configs:
- config_name: default
  data_files:
  - split: train
    path: eu-tenders-with-questions-for-agentic-checklist-filling.json
---

# eu-tenders-with-questions-for-agentic-checklist-filling

## Dataset Description

This dataset contains questions and answers for evaluating Retrieval-Augmented Generation (RAG) systems in the context of generative agentic checklist-filling. The dataset is designed to benchmark various RAG architectures (Hybrid RAG, Graph RAG, Multi-Hop/Agentic RAG) on document analysis tasks.

### Dataset Summary

- **Total Questions**: 97
- **Document Families**: 7
- **Languages**: EN
- **Domain**: Procurement documents (EU tenders, contracts, specifications)

### Question Types

This dataset includes 5 types of questions with varying difficulty:

- **Single-document lookup**: 23 questions
- **Single-document reasoning**: 20 questions
- **Cross-document factual**: 20 questions
- **Implicit multi-hop**: 18 questions
- **Unanswerable**: 16 questions


### Difficulty Distribution

- **Easy**: 23 questions
- **Medium**: 40 questions
- **Hard**: 34 questions


## Dataset Structure

### Data Instances

Each instance contains:

```json
{
  "id": "unique-question-id",
  "family": "document-family-name",
  "question": "The question text",
  "answer": "Ground truth answer",
  "question_type": "Question type name",
  "type_number": 1-5,
  "hop_count": 1-4,
  "difficulty": "easy|medium|hard",
  "relevant_chunks": ["chunk_id_1", "chunk_id_2"],
  "source_documents": ["doc1.pdf", "doc2.pdf"],
  "documents_in_family": ["doc1.pdf", "doc2.pdf", "doc3.pdf"],
  "reasoning_note": "Explanation of reasoning required"
}
```

### Data Fields

- **id**: Unique identifier for the question
- **family**: Document family/tender this question belongs to
- **question**: The question text
- **answer**: Ground truth answer
- **question_type**: Type of question (Single-document lookup, Single-document reasoning, Cross-document factual, Implicit multi-hop, Unanswerable)
- **type_number**: Numeric type (1-5)
- **hop_count**: Number of reasoning hops required (0-4)
- **difficulty**: Difficulty level (easy, medium, hard)
- **relevant_chunks**: List of document chunk IDs containing relevant information
- **source_documents**: List of PDF documents needed to answer
- **documents_in_family**: All documents in this family
- **reasoning_note**: Explanation of the reasoning required

### PDF Documents

All source PDF documents are included in the `data/` folder, organized by family:

```
data/
├── BSGEE_2023_016_School_Trips/
│   └── [PDF files]
├── BSGEE_2024-012_Nursery_And_School_Supplies/
│   └── [PDF files]
├── BSGEE_2025-002_School_Information_Systems/
│   └── [PDF files]
├── EC-COMM_VIE_2026_RP_0005/
│   └── [PDF files]
├── EC-MOVE_2026_OP_0001_Road_Safety/
│   └── [PDF files]
├── EMSA_2026_CPN_0010_Equipment_Assistance_Service/
│   └── [PDF files]
├── ENISA_2026_OP_0007_EU_Cybersecurity/
│   └── [PDF files]

```

## Dataset Creation

### Curation Rationale

This dataset was created to benchmark RAG systems for autonomous document analysis and checklist-filling tasks, which are increasingly important in enterprise environments for compliance verification and document processing.

### Source Data

#### Data Collection

The source documents are real procurement documents (tenders, contracts, technical specifications) from various European institutions and organizations.

#### Data Annotation

Questions were generated using a chunk-based LLM approach:
1. Documents were chunked into ~512 token segments
2. Each chunk was analyzed to identify potential questions
3. Questions were synthesized and validated across 5 difficulty types
4. Ground truth answers were extracted and verified

### Personal and Sensitive Information

The dataset contains publicly available procurement documents. No personal or sensitive information is included.

## Usage

### Loading the Dataset

```python
from datasets import load_dataset

# Load the dataset
dataset = load_dataset("tmskss/eu-tenders-with-questions-for-agentic-checklist-filling")

# Access questions
for item in dataset['train']:
    print(item['question'])
    print(item['answer'])
```

### Accessing PDF Documents

PDF files are included in the dataset and can be accessed programmatically:

```python
from datasets import load_dataset
from pathlib import Path

dataset = load_dataset("tmskss/eu-tenders-with-questions-for-agentic-checklist-filling")

# Get the dataset cache directory
cache_dir = dataset.cache_files[0]['filename'].parent

# Access PDFs
pdf_dir = cache_dir / 'data'
family_dir = pdf_dir / 'FAMILY_NAME'

# List PDFs
for pdf in family_dir.glob('*.pdf'):
    print(pdf)
```

## Citation

If you use this dataset in your research, please cite:

```bibtex
@misc{eu_tenders_with_questions_for_agentic_checklist_filling,
  title={eu-tenders-with-questions-for-agentic-checklist-filling: A Benchmark for RAG-based Checklist Systems},
  author={Tamás Kiss},
  year={2026},
  publisher={HuggingFace},
  howpublished={\url{https://huggingface.co/datasets/tmskss/eu-tenders-with-questions-for-agentic-checklist-filling}}
}
```

---

**Note**: This dataset was generated as part of a Master's thesis on benchmarking Information Retrieval and RAG techniques for agentic checklist-filling systems.