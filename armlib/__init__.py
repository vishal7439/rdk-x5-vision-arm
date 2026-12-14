"""armlib - shared code for the RDK X5 vision arm.

Used by the Stage 1 and Stage 2 scripts and by the ROS 2 package in ros2_ws/.
Make it importable with:  source setup_env.sh   (from the repo root)
"""
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(REPO_ROOT, 'config')
EVIDENCE_DIR = os.path.join(REPO_ROOT, 'evidence')

__all__ = ['REPO_ROOT', 'CONFIG_DIR', 'EVIDENCE_DIR']
