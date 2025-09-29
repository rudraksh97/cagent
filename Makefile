# Makefile for Cagent library

.PHONY: help install install-dev test lint format docs clean build publish

help: ## Show this help message
	@echo "Cagent Library Makefile"
	@echo "======================"
	@echo ""
	@echo "Available commands:"
	@awk 'BEGIN {FS = ":.*?## "} /^[a-zA-Z_-]+:.*?## / {printf "  %-15s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Install the package
	pip install -e .

install-dev: ## Install development dependencies
	pip install -e ".[dev,all]"
	pre-commit install

test: ## Run tests
	pytest

test-cov: ## Run tests with coverage
	pytest --cov=cagent --cov-report=html --cov-report=term

test-fast: ## Run fast tests only
	pytest -m "not slow"

lint: ## Run linting
	flake8 cagent tests
	mypy cagent

format: ## Format code
	black cagent tests
	isort cagent tests

format-check: ## Check code formatting
	black --check cagent tests
	isort --check-only cagent tests

docs: ## Build documentation
	cd docs && make html

docs-serve: ## Serve documentation locally
	cd docs/_build/html && python -m http.server 8000

clean: ## Clean build artifacts
	rm -rf build/
	rm -rf dist/
	rm -rf *.egg-info/
	rm -rf .pytest_cache/
	rm -rf .coverage
	rm -rf htmlcov/
	rm -rf docs/_build/
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete

build: ## Build package
	python -m build

build-check: ## Check package build
	twine check dist/*

publish-test: ## Publish to TestPyPI
	twine upload --repository testpypi dist/*

publish: ## Publish to PyPI
	twine upload dist/*

security: ## Run security checks
	bandit -r cagent
	safety check

pre-commit: ## Run pre-commit hooks
	pre-commit run --all-files

init: ## Initialize the system
	cagent system init

demo: ## Run demos
	cagent demo

web: ## Start web interface
	cagent hitl web

status: ## Show system status
	cagent system status

# Development shortcuts
dev-setup: install-dev ## Complete development setup
	@echo "Development setup complete!"
	@echo "Run 'make test' to verify installation"

ci: lint test security ## Run CI pipeline locally
	@echo "CI pipeline completed successfully!"

release: clean build test publish ## Create and publish a release
	@echo "Release completed successfully!"

# Docker commands (if needed)
docker-build: ## Build Docker image
	docker build -t cagent .

docker-run: ## Run Docker container
	docker run -p 5000:5000 cagent

# Database commands (if needed)
db-migrate: ## Run database migrations
	alembic upgrade head

db-revision: ## Create new database revision
	alembic revision --autogenerate -m "$(message)"

# Monitoring commands
logs: ## Show application logs
	tail -f logs/cagent.log

monitor: ## Start monitoring dashboard
	# Add monitoring command here

# Backup and restore
backup: ## Backup configuration and data
	tar -czf backup-$(shell date +%Y%m%d-%H%M%S).tar.gz config/ data/ logs/

restore: ## Restore from backup
	@echo "Usage: make restore BACKUP_FILE=backup-YYYYMMDD-HHMMSS.tar.gz"
	@if [ -z "$(BACKUP_FILE)" ]; then echo "Please specify BACKUP_FILE"; exit 1; fi
	tar -xzf $(BACKUP_FILE)

# Version management
version: ## Show current version
	@python -c "import cagent; print(cagent.__version__)"

version-bump: ## Bump version (usage: make version-bump TYPE=patch|minor|major)
	@if [ -z "$(TYPE)" ]; then echo "Please specify TYPE=patch|minor|major"; exit 1; fi
	bump2version $(TYPE)

# Documentation
docs-api: ## Generate API documentation
	sphinx-apidoc -o docs/source/api cagent

docs-clean: ## Clean documentation
	rm -rf docs/_build/

# Testing utilities
test-unit: ## Run unit tests only
	pytest tests/unit/

test-integration: ## Run integration tests only
	pytest tests/integration/

test-hitl: ## Run HITL tests only
	pytest -m hitl

test-web: ## Run web interface tests only
	pytest -m web

# Performance testing
benchmark: ## Run performance benchmarks
	pytest tests/benchmarks/ --benchmark-only

profile: ## Run profiling
	python -m cProfile -o profile.stats examples/basic_workflow.py
	python -c "import pstats; pstats.Stats('profile.stats').sort_stats('cumulative').print_stats(20)"

# Code quality
complexity: ## Check code complexity
	radon cc cagent -a

maintainability: ## Check code maintainability
	radon mi cagent

# Dependencies
deps-update: ## Update dependencies
	pip-compile requirements.in
	pip-compile requirements-dev.in

deps-sync: ## Sync dependencies
	pip-sync requirements.txt requirements-dev.txt

# Environment management
env-create: ## Create virtual environment
	python -m venv venv
	@echo "Virtual environment created. Activate with: source venv/bin/activate"

env-activate: ## Show activation command
	@echo "To activate virtual environment:"
	@echo "  source venv/bin/activate"
	@echo "  # or on Windows:"
	@echo "  venv\\Scripts\\activate"

# Git hooks
git-hooks: ## Install git hooks
	pre-commit install
	pre-commit install --hook-type commit-msg

# Package management
package-info: ## Show package information
	@echo "Package: cagent"
	@echo "Version: $(shell python -c "import cagent; print(cagent.__version__)")"
	@echo "Author: $(shell python -c "import cagent; print(cagent.__author__)")"
	@echo "License: $(shell python -c "import cagent; print(cagent.__license__)")"

# System information
sys-info: ## Show system information
	@echo "Python version: $(shell python --version)"
	@echo "Pip version: $(shell pip --version)"
	@echo "Platform: $(shell uname -a)"
	@echo "Working directory: $(shell pwd)"

# Help for specific categories
help-dev: ## Show development commands
	@echo "Development Commands:"
	@echo "  make install-dev    - Install development dependencies"
	@echo "  make test          - Run tests"
	@echo "  make lint          - Run linting"
	@echo "  make format        - Format code"
	@echo "  make docs          - Build documentation"
	@echo "  make clean         - Clean build artifacts"

help-deploy: ## Show deployment commands
	@echo "Deployment Commands:"
	@echo "  make build         - Build package"
	@echo "  make publish       - Publish to PyPI"
	@echo "  make docker-build  - Build Docker image"
	@echo "  make release       - Create and publish release"

help-test: ## Show testing commands
	@echo "Testing Commands:"
	@echo "  make test          - Run all tests"
	@echo "  make test-cov      - Run tests with coverage"
	@echo "  make test-fast     - Run fast tests only"
	@echo "  make test-unit     - Run unit tests only"
	@echo "  make test-integration - Run integration tests only"
