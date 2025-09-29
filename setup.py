"""
Setup script for the Cagent library.

This script provides comprehensive packaging and distribution configuration
for the Cagent AI Agent Workflow Library.
"""

import os
import sys
from pathlib import Path
from setuptools import setup, find_packages, Command
from setuptools.command.test import test as TestCommand
import subprocess

# Read the README file
def read_readme():
    readme_path = Path(__file__).parent / "README.md"
    if readme_path.exists():
        return readme_path.read_text(encoding="utf-8")
    return "Cagent: AI Agent Workflow Library with Human-in-the-Loop Support"

# Read requirements
def read_requirements():
    requirements_path = Path(__file__).parent / "requirements.txt"
    if requirements_path.exists():
        return requirements_path.read_text().strip().split('\n')
    return []

# Read version from __init__.py
def get_version():
    init_path = Path(__file__).parent / "cagent" / "__init__.py"
    if init_path.exists():
        with open(init_path, 'r') as f:
            for line in f:
                if line.startswith('__version__'):
                    return line.split('=')[1].strip().strip('"\'')
    return "1.0.0"

# Custom commands
class LintCommand(Command):
    """Custom command to run linting"""
    description = "Run code linting with flake8 and black"
    user_options = []

    def initialize_options(self):
        pass

    def finalize_options(self):
        pass

    def run(self):
        """Run linting commands"""
        try:
            # Run black
            subprocess.check_call([sys.executable, "-m", "black", "cagent", "tests"])
            print("✅ Black formatting completed")
            
            # Run flake8
            subprocess.check_call([sys.executable, "-m", "flake8", "cagent", "tests"])
            print("✅ Flake8 linting completed")
            
        except subprocess.CalledProcessError as e:
            print(f"❌ Linting failed: {e}")
            sys.exit(1)

class TestCommand(TestCommand):
    """Custom test command with coverage"""
    description = "Run tests with coverage"
    user_options = TestCommand.user_options + [
        ('coverage', 'c', 'Run tests with coverage'),
        ('verbose', 'v', 'Verbose test output'),
    ]

    def initialize_options(self):
        TestCommand.initialize_options(self)
        self.coverage = False
        self.verbose = False

    def finalize_options(self):
        TestCommand.finalize_options(self)
        if self.coverage:
            self.test_args = ['--cov=cagent', '--cov-report=html', '--cov-report=term']
        if self.verbose:
            self.test_args.append('-v')

    def run_tests(self):
        """Run the test suite"""
        try:
            import pytest
            test_args = self.test_args or []
            exit_code = pytest.main(test_args)
            sys.exit(exit_code)
        except ImportError:
            print("pytest not installed. Install with: pip install pytest")
            sys.exit(1)

class DocsCommand(Command):
    """Custom command to build documentation"""
    description = "Build documentation with Sphinx"
    user_options = []

    def initialize_options(self):
        pass

    def finalize_options(self):
        pass

    def run(self):
        """Build documentation"""
        try:
            # Build HTML docs
            subprocess.check_call([sys.executable, "-m", "sphinx", "-b", "html", "docs", "docs/_build/html"])
            print("✅ Documentation built successfully")
            print("📖 Open docs/_build/html/index.html to view")
            
        except subprocess.CalledProcessError as e:
            print(f"❌ Documentation build failed: {e}")
            sys.exit(1)
        except ImportError:
            print("Sphinx not installed. Install with: pip install sphinx")
            sys.exit(1)

class CleanCommand(Command):
    """Custom command to clean build artifacts"""
    description = "Clean build artifacts"
    user_options = []

    def initialize_options(self):
        pass

    def finalize_options(self):
        pass

    def run(self):
        """Clean build artifacts"""
        import shutil
        
        dirs_to_clean = [
            "build",
            "dist",
            "*.egg-info",
            "docs/_build",
            ".pytest_cache",
            ".coverage",
            "htmlcov"
        ]
        
        for pattern in dirs_to_clean:
            if "*" in pattern:
                import glob
                for path in glob.glob(pattern):
                    if os.path.exists(path):
                        if os.path.isdir(path):
                            shutil.rmtree(path)
                        else:
                            os.remove(path)
                        print(f"Removed: {path}")
            else:
                if os.path.exists(pattern):
                    if os.path.isdir(pattern):
                        shutil.rmtree(pattern)
                    else:
                        os.remove(pattern)
                    print(f"Removed: {pattern}")

# Setup configuration
setup(
    name="cagent",
    version=get_version(),
    author="Cagent Team",
    author_email="team@cagent.ai",
    description="AI Agent Workflow Library with Human-in-the-Loop Support",
    long_description=read_readme(),
    long_description_content_type="text/markdown",
    url="https://github.com/cagent/cagent",
    project_urls={
        "Bug Reports": "https://github.com/cagent/cagent/issues",
        "Source": "https://github.com/cagent/cagent",
        "Documentation": "https://cagent.readthedocs.io/",
        "Changelog": "https://github.com/cagent/cagent/blob/main/CHANGELOG.md",
    },
    packages=find_packages(exclude=["tests*", "docs*", "examples*"]),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: Science/Research",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: Software Development :: Libraries :: Application Frameworks",
        "Topic :: System :: Distributed Computing",
        "Topic :: Internet :: WWW/HTTP :: HTTP Servers",
        "Topic :: Software Development :: Testing",
    ],
    python_requires=">=3.8",
    install_requires=read_requirements(),
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "pytest-asyncio>=0.21.0",
            "pytest-mock>=3.10.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.0.0",
            "pre-commit>=3.0.0",
        ],
        "docs": [
            "sphinx>=6.0.0",
            "sphinx-rtd-theme>=1.2.0",
            "sphinx-autodoc-typehints>=1.19.0",
            "myst-parser>=1.0.0",
        ],
        "web": [
            "flask>=2.3.0",
            "flask-socketio>=5.3.0",
            "gunicorn>=21.0.0",
        ],
        "monitoring": [
            "prometheus-client>=0.17.0",
            "sentry-sdk>=1.30.0",
        ],
        "database": [
            "sqlalchemy>=2.0.0",
            "alembic>=1.11.0",
            "psycopg2-binary>=2.9.0",
        ],
        "cache": [
            "redis>=4.6.0",
            "hiredis>=2.2.0",
        ],
        "all": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "pytest-asyncio>=0.21.0",
            "pytest-mock>=3.10.0",
            "black>=23.0.0",
            "flake8>=6.0.0",
            "mypy>=1.0.0",
            "pre-commit>=3.0.0",
            "sphinx>=6.0.0",
            "sphinx-rtd-theme>=1.2.0",
            "sphinx-autodoc-typehints>=1.19.0",
            "myst-parser>=1.0.0",
            "flask>=2.3.0",
            "flask-socketio>=5.3.0",
            "gunicorn>=21.0.0",
            "prometheus-client>=0.17.0",
            "sentry-sdk>=1.30.0",
            "sqlalchemy>=2.0.0",
            "alembic>=1.11.0",
            "psycopg2-binary>=2.9.0",
            "redis>=4.6.0",
            "hiredis>=2.2.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "cagent=cagent.cli.main:main",
            "cagent-web=cagent.interfaces.web_hitl:main",
        ],
    },
    include_package_data=True,
    package_data={
        "cagent": [
            "config/*.json",
            "config/*.yaml",
            "templates/*.html",
            "static/*",
        ],
    },
    data_files=[
        ("config", ["config/app_config.json", "config/hitl_config.json"]),
        ("examples", ["examples/basic_workflow.py", "examples/hitl_demo.py"]),
    ],
    zip_safe=False,
    keywords=[
        "ai", "artificial-intelligence", "agents", "workflows", "automation",
        "human-in-the-loop", "hitl", "tool-calling", "mcp", "orchestration",
        "celery", "flask", "web-interface", "cli", "python"
    ],
    cmdclass={
        "lint": LintCommand,
        "test": TestCommand,
        "docs": DocsCommand,
        "clean": CleanCommand,
    },
    options={
        "build_sphinx": {
            "source_dir": "docs",
            "build_dir": "docs/_build",
            "builder": "html",
        },
    },
    # Metadata for PyPI
    license="MIT",
    platforms=["any"],
    download_url=f"https://github.com/cagent/cagent/archive/v{get_version()}.tar.gz",
    
    # Development status
    status="beta",
    
    # Support information
    maintainer="Cagent Team",
    maintainer_email="team@cagent.ai",
    
    # Security
    requires_python=">=3.8",
    
    # Performance
    provides=["cagent"],
    obsoletes=["old-cagent"],
    
    # Dependencies
    dependency_links=[],
    
    # Test requirements
    tests_require=[
        "pytest>=7.0.0",
        "pytest-cov>=4.0.0",
        "pytest-asyncio>=0.21.0",
        "pytest-mock>=3.10.0",
    ],
    
    # Setup requirements
    setup_requires=[
        "setuptools>=65.0.0",
        "wheel>=0.38.0",
    ],
)

# Post-installation message
def post_install_message():
    """Display post-installation information"""
    print("\n" + "="*60)
    print("🎉 Cagent installed successfully!")
    print("="*60)
    print("\n📚 Quick Start:")
    print("  cagent system init          # Initialize the system")
    print("  cagent workflow create      # Create a workflow")
    print("  cagent agent run            # Run an agent")
    print("  cagent hitl web             # Start web interface")
    print("\n📖 Documentation:")
    print("  https://cagent.readthedocs.io/")
    print("\n🐛 Issues & Support:")
    print("  https://github.com/cagent/cagent/issues")
    print("\n💡 Examples:")
    print("  cagent demo                 # Run demonstrations")
    print("="*60)

if __name__ == "__main__":
    post_install_message()