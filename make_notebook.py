"""Build an offline Kaggle notebook from the canonical rule module."""
from pathlib import Path
import json

root=Path(__file__).resolve().parent
cells=[]
def add(kind, s):
    c={"cell_type":kind,"source":s.splitlines(keepends=True),"metadata":{},"id":f"nexus-{len(cells)}"}
    if kind=="code":
        c.update(outputs=[],execution_count=None)
    cells.append(c)
add("markdown", """# NEXUS | Laptop bid pilot
Use a CPU with internet disabled. This notebook is self-contained. It checks deterministic rules on manually entered facts. It does not measure model accuracy. Update pilot_rules.py and regenerate the notebook to share changes.""")
for file in sorted((root/'pilot/inputs').glob('*.txt')):
    add("markdown", '### '+file.stem.replace('_',' ').title()+'\\n\\n'+file.read_text().replace('\\n','  \\n'))
add("code",(root/'pilot_rules.py').read_text().split('if __name__')[0])
add("code",'''result = evaluate(PILOT)
for vendor, row in result["bids"].items():
    print(vendor, row["status"], row["labels"], "Order total in USD", row["values"][3])
print("Shortlist for review", result["shortlist"])
assert result["shortlist"] == ["A"]
assert result["bids"]["C"]["status"] == "review"''')
add("markdown","### Change one fact\nVendor C now provides the required warranty. Predict how the shortlist should change before running the next cell.")
add("code",'''clarified = [*PILOT[:2], replace(PILOT[2], warranty_months=36)]
updated = evaluate(clarified)
print("Revised shortlist", updated["shortlist"])
assert updated["shortlist"] == ["C"]''')
nb={"cells":cells,"nbformat":4,"nbformat_minor":5,"metadata":{"kernelspec":{"name":"python3","display_name":"Python 3","language":"python"}}}
(root/'notebooks/01_kaggle_pilot.ipynb').write_text(json.dumps(nb,indent=1),encoding="utf-8")
