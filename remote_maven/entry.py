"""Entry point usable with isolated Python and root-owned installed sources."""
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from remote_maven.client import main

raise SystemExit(main())
