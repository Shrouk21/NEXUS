"""NEXUS reference run. The answer key is never indexed."""
from pathlib import Path
import csv, json, sys, statistics
import pymupdf
from sklearn.feature_extraction.text import TfidfVectorizer

base = Path(__file__).resolve().parent
folder = Path(sys.argv[1]) if len(sys.argv)>1 else base/'eu'
qs = json.loads((folder/'eu-tenders-with-questions-for-agentic-checklist-filling.json').read_text(encoding='utf-8'))
assert len(qs)==len({q['id'] for q in qs})==97
paths = sorted((folder/'data').glob('*/*.pdf'))
assert len(paths)==62, 'Download the complete collection before scoring.'
catalog={}
for p in paths:
    with pymupdf.open(p) as pdf:
        pages=[page.get_text() for page in pdf]
    catalog.setdefault(p.parent.name,{})[p.name]='\n'.join(pages)
if len(catalog)!=7: raise ValueError('Unexpected family count')
out=[]
for family,docs in catalog.items():
    names=sorted(docs)
    vectorizer=TfidfVectorizer(stop_words='english',sublinear_tf=True)
    X=vectorizer.fit_transform([docs[name] for name in names])
    for q in qs:
        if q['family']!=family: continue
        if q['type_number']==5: continue
        gold=set(q['source_documents'])
        assert gold and gold.issubset(docs)
        query=vectorizer.transform([q['question']])
        scores=(X@query.T).toarray().ravel()
        top=sorted(names,key=lambda name:(-scores[names.index(name)],name))[:3]
        out.append([q['id'],family,q['question_type'],len(docs),len(gold),int(top[0] in gold),len(set(top)&gold)/len(gold),int(gold.issubset(top)),*top])
assert len(out)==81
dest=base/'runs'
dest.mkdir(exist_ok=True)
with (dest/'retrieval.csv').open('w',encoding='utf-8-sig',newline='') as fp:
    writer=csv.writer(fp)
    writer.writerow(['id','family','type','candidate_docs','expected_docs','hit_at_1','recall_at_3','all_at_3','rank1','rank2','rank3'])
    writer.writerows(out)
summary={'files':len(paths),'families':len(catalog),'answerable':len(out),'unanswerable_excluded':len(qs)-len(out),'top1_hits':sum(row[5] for row in out),'mean_doc_recall_at_3':statistics.mean(row[6] for row in out),'all_sources_at_3':sum(row[7] for row in out),'by_family':{f:len(docs) for f,docs in catalog.items()}}
print(json.dumps(summary,indent=2))
(dest/'summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
