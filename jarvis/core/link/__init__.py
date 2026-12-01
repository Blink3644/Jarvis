"""Jarvis Link: two Jarvis copies on one home network (design: docs/jarvis-link-design.md).

v1 = presence ("is the laptop on?") and intercom (speak one short line on another paired PC).
Off by default. Core infrastructure only: it never imports pc/ or minecraft/; modules plug in with
link.on(message_type, permission, handler).
"""
from .transport import DEFAULT_PORT, Link, LinkError, Offline

link = Link()

__all__ = ["link", "Link", "LinkError", "Offline", "DEFAULT_PORT"]
