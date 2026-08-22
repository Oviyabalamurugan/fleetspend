# Makefile skeleton for common tasks
.PHONY: data extract evaluate api app test

data:
	python -m data.generate_invoices
	python -m data.generate_registry

extract:
	python -c "from extraction.rag_pipeline import RAGPipeline; print('RAG pipeline ready')"

evaluate:
	pytest -q

api:
	python -m api.main

app:
	streamlit run app/dashboard.py

test:
	pytest -q
