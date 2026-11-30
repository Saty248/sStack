#!/usr/bin/python3 -I
"""Entry point installed alongside the root-owned scheduler package."""
import sys
sys.path.insert(0, '/opt/maven-scheduler')
from maven_scheduler.daemon import main
sys.exit(main())
