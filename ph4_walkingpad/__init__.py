"""KingSmith WalkingPad controller — BLE control for KingSmith treadmills.

Supports both legacy WiLink protocol (A1, R1 Pro) and FTMS protocol
(MC11, X21, and newer models).
"""

from ph4_walkingpad.ftms import (
    FtmsController,
    FtmsScanner,
    SupplementProtocol,
    TreadmillStatus,
    WilinkProtocol,
)
