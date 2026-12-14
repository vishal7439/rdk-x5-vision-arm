"""Shared helpers for the rdk_arm nodes.

The nodes reuse the repo's armlib (same code as the Stage 1-2 scripts).
`source setup_env.sh` sets RDK_ARM_ROOT and PYTHONPATH so it can be imported.
"""
import math
import os
import sys

JOINTS = ('m1', 'm2', 'm3', 'm4', 'm5')


def use_armlib():
    root = os.environ.get('RDK_ARM_ROOT')
    if not root or not os.path.isdir(os.path.join(root, 'armlib')):
        raise RuntimeError('armlib not found. In this terminal run:  source <repo>/setup_env.sh')
    if root not in sys.path:
        sys.path.insert(0, root)
    return root


def js_to_deg(msg):
    """sensor_msgs/JointState (radians) -> {'m1': deg, ...} for the joints it names."""
    return {n: math.degrees(p) for n, p in zip(msg.name, msg.position) if n in JOINTS}


def deg_to_js(msg_type, deg, stamp):
    m = msg_type()
    m.header.stamp = stamp
    m.name = list(JOINTS)
    m.position = [math.radians(deg[n]) for n in JOINTS]
    return m
