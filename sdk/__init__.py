"""
Lumi External SDK.

External apps connect to Lumi over websocket, register actions, push
context, and receive invocations. Protocol is modeled after Vedal's
Neuro SDK for familiarity.

    from sdk import LumiClient, action, ActionSpec        # inside Lumi's repo
    from lumi_sdk import LumiClient, action, ActionSpec   # pip install lumi-sdk (sdk/pyproject.toml)

The imports are relative, so the same files are both. See `sdk/README.md` for the wire protocol.
"""

__version__ = "1.0.1"

from .protocol import (
    SDK_PROTOCOL_VERSION,
    ClientCommand,
    ServerCommand,
    Priority,
    ActionSpec,
    Session,
)
from .actions import (
    action,
    param,
    merge_schemas,
    ActionBuilder,
)
from .client import LumiClient
from .errors import (
    SDKError,
    AuthError,
    ProtocolError,
    ActionError,
    ClientDisconnected,
)

__all__ = [
    "SDK_PROTOCOL_VERSION",
    "ClientCommand",
    "ServerCommand",
    "Priority",
    "ActionSpec",
    "Session",
    "action",
    "param",
    "merge_schemas",
    "ActionBuilder",
    "LumiClient",
    "SDKError",
    "AuthError",
    "ProtocolError",
    "ActionError",
    "ClientDisconnected",
]