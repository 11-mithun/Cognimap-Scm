.PHONY: dev test lint api web gen load train zip
PY ?= python
api:        ## backend on :8000 (run from backend/)
	cd backend && $(PY) -m uvicorn asgi:app --host 0.0.0.0 --port 8000
web:
	cd frontend && npm run dev
dev:        ## both (two terminals recommended)
	@echo "terminal 1: make api   terminal 2: make web"
gen:        ## make gen COMPANY=daimler SIZE=small
	cd backend && $(PY) -m simulator.generate --company $(or $(COMPANY),daimler) --seed 42 --size $(or $(SIZE),small) --load
train:
	cd backend && $(PY) -m ml.train --pack $(or $(COMPANY),daimler)
test:
	cd backend && $(PY) -m pytest -q
	cd frontend && npm test --silent
lint:
	cd backend && ruff check . 
	cd frontend && npm run lint
zip:
	$(PY) tools/make_zip.py --with-assets
