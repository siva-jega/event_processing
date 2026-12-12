import sys
from pathlib import Path

# Services import their modules relative to the service directory (e.g. `from config...`).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
