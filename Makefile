# 互动百科 (baike) Makefile

ENV_FILE ?= .env.prod.local

.PHONY: test smoke docker-build docker-save docker-run help

help:
	@echo "Available targets:"
	@echo "  make test         - Run full test suite (pytest tests/)"
	@echo "  make smoke        - Run end-to-end smoke test only"
	@echo "  make docker-build - Build the linux/amd64 baike:latest image"
	@echo "  make docker-save  - Save baike:latest as baike-secure.tar"
	@echo "  make docker-run   - Run baike:latest using $(ENV_FILE)"

test:
	pytest -v tests/

smoke:
	pytest -v tests/test_smoke.py

docker-build:
	docker build --platform linux/amd64 -t baike:latest .

docker-save:
	docker image save -o baike-secure.tar baike:latest

docker-run:
	docker run -d --name baike --platform linux/amd64 -p 127.0.0.1:8000:8000 \
		--env-file "$(ENV_FILE)" --restart unless-stopped \
		baike:latest
