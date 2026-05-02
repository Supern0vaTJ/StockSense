#!/usr/bin/env python
import subprocess
import sys

packages = ['ultralytics', 'pillow', 'requests']

for package in packages:
    print(f"Installing {package}...")
    subprocess.check_call([sys.executable, '-m', 'pip', 'install', package, '--quiet'])
    print(f"✓ {package} installed")

print("\nAll dependencies installed successfully!")
