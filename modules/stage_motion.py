"""
The face motion for Lumi's web Stage (Phase 3): the same motion engine that drives
VTube Studio, but with Live2D parameter names and no VTS connection.

VtubeStudio.compute_frame is the one place that decides what the face does (sway,
gaze, blinks, breath, emotion, lip-sync, yawns). StageMotion borrows those methods
and their state, so the Stage moves exactly like the VTS avatar does, while
VtubeStudio's constructor (which opens a connection and marks VTS as skipped) never
runs.

    StageMotion(signals).frame()           {Live2D param id: value}, for this instant
    StageMotion(signals).touch(zone, action) -> avatar_touch.Reaction | None
        the reaction's emotion is applied to the motion engine right away. Same policy as the
        VTS face (VtubeStudio.touch): one gate per avatar, nothing while a reply plays.

Costs nothing while nothing is subscribed: socketIO only asks for frames while a
Stage is open.
"""

from __future__ import annotations

import time
from typing import Dict, Optional

from modules import avatar_touch
from modules.vtubeStudio import VtubeStudio, avatar_of_speaker

# Live2D (Cubism) parameter ids for the slots compute_frame fills. The Ariu model uses these.
CUBISM_HEAD = {"x": "ParamAngleX", "y": "ParamAngleY", "z": "ParamAngleZ",
               "el": "ParamEyeLOpen", "er": "ParamEyeROpen"}
CUBISM_EXTRA = {"bx": "ParamBodyAngleX", "by": "ParamBodyAngleY", "bz": "ParamBodyAngleZ",
                "ex": "ParamEyeBallX", "ey": "ParamEyeBallY",
                "bly": "ParamBrowLY", "bry": "ParamBrowRY", "blf": "ParamBrowLForm", "brf": "ParamBrowRForm"}
CUBISM_MOUTH = "ParamMouthOpenY"
CUBISM_SMILE = "ParamMouthForm"
CUBISM_BREATH = "ParamBreath"
CUBISM_EARS = {"ear_l": "ParamEarL", "ear_r": "ParamEarR", "wing": "ParamWing"}   # only on models that have them


class StageMotion:
    # Borrowed from VtubeStudio: the frame is computed by the same code the VTS avatar uses.
    _init_motion = VtubeStudio._init_motion
    compute_frame = VtubeStudio.compute_frame
    _compute_brows = VtubeStudio._compute_brows
    _compute_arms = VtubeStudio._compute_arms
    _gaze_mode = VtubeStudio._gaze_mode
    touch = VtubeStudio.touch                     # one touch policy for both faces (avatar_touch.gate_for)
    apply_touch = VtubeStudio.apply_touch
    _reply_playing = VtubeStudio._reply_playing

    def __init__(self, signals, persona: str = "lumi"):
        self.signals = signals
        self.persona = persona          # whose face this is: "lumi", or "lux" for her own web slot
        self.alone = lambda: True       # Lumi's face also talks for Lux while Lux has no face shown
        self._agent_snapshot: Dict = {}
        self._init_motion()
        self._head_names = dict(CUBISM_HEAD)
        self._extra_names = dict(CUBISM_EXTRA)
        self._mouth_name = CUBISM_MOUTH
        self._smile_name = CUBISM_SMILE
        self._breath_name = CUBISM_BREATH
        self._ear_names = dict(CUBISM_EARS)

    def frame(self, now: Optional[float] = None) -> Dict[str, float]:
        now = time.time() if now is None else now
        return self.compute_frame(now, self.my_line_playing())

    def my_line_playing(self) -> bool:
        """Mouth moves only on this sister's own lines (signals.speaking_as, set by tts.py);
        Lumi's also on Lux's while Lux's own face isn't on screen."""
        if not getattr(self.signals, "AI_speaking", False):
            return False
        whose = avatar_of_speaker(getattr(self.signals, "speaking_as", "") or "lumi")
        if whose == self.persona:
            return True
        return self.persona == "lumi" and self.alone()

    @property
    def _gate(self):
        """Her avatar's one touch gate, shared with her VTube Studio face."""
        return avatar_touch.gate_for(self.persona)
