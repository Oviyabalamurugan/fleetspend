from api import main as api_main
import glob, json

files = sorted(glob.glob('data/synthetic/invoices_*.json'))
print('Found invoice files:', files[:3])
if not files:
    raise SystemExit('No invoice files')
path = files[0]
print('Processing with method=rag')
res_rag = api_main.process_invoice_file(path, method='rag', internal_audit=True)
print('\nResult summary (RAG):')
print('Monthly savings estimate:', res_rag.get('monthly_savings_estimate'))
print('Extraction cost USD:', res_rag.get('extraction_cost_estimate_usd'))
print('Extraction cost AUD:', res_rag.get('extraction_cost_estimate_aud'))
print('Row extraction sample (first 5):')
for r in res_rag.get('row_extractions',[])[:5]:
    print(r)

print('\nProcessing with method=prompt')
res_prompt = api_main.process_invoice_file(path, method='prompt', internal_audit=True)
print('\nResult summary (PROMPT):')
print('Monthly savings estimate:', res_prompt.get('monthly_savings_estimate'))
print('Extraction cost USD:', res_prompt.get('extraction_cost_estimate_usd'))
print('Extraction cost AUD:', res_prompt.get('extraction_cost_estimate_aud'))
print('Row extraction sample (first 5):')
for r in res_prompt.get('row_extractions',[])[:5]:
    print(r)

# Also print a short audit log tail
from api.main import AUDIT
print('\nAudit log tail (last 6 entries):')
for e in AUDIT.to_list()[-6:]:
    print(e)
