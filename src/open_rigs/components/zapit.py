"""Zapit, a rig's optostimulation: ZapitDaq (OpenRigs.Zapit), the workflow's own NI DAQ driving two galvos, the laser and
the masking LED, with its Basler camera (the Zapit-Bonsai fields, open_rigs.zapit's key names)."""
import json
import math
import re
from pathlib import Path
from typing import Annotated, Any, List, Optional

import yaml
from pydantic import Field, field_validator, model_validator
from swc.aeon.schema import BaseSchema

from open_rigs.components.video import ZAPIT_CAMERA, ZAPIT_CAMERA_INSTANCE
from open_rigs.core.artefacts import ArtefactPath

# The most ZapitDaq's Arm may take, in seconds: building the trial's buffer, writing it and starting the task (its Armed
# event's ArmSeconds; OpenRigs.Opto.ZapitBonsai ZapitDaqTrial.ArmSeconds). Every task on ZapitDaq arms at least this long before its
# trigger. To be measured on a rig (a 2.8 s trial at 100 kS/s).
ZAPIT_ARM_SECONDS = 0.2
# How long after a timed ZapitDaq trial's last sample is due the next is armed, in seconds (OpenRigs.Opto.ZapitBonsai
# ZapitDaqTrial.FreeMarginSeconds): the trigger line's edge comes after the loop's trigger tick. The loop frees ZapitDaq at
# the trigger plus the trial's whole length (whole scan cycles and the ramp) plus this, so a laserDurationSeconds limit
# subtracts this, the ramp and one scan cycle.
ZAPIT_FREE_MARGIN_SECONDS = 0.05
# The longest Zapit ramp-down a task may ask for, in seconds.
ZAPIT_MAX_RAMP_DOWN_SECONDS = 0.5
# The validation context key a task model reads its conditions file's largest ramp-down from (open_rigs.rigs.check_task
# puts it there on the rig, where the file is); without it the workflow checks the file at Go.
RAMP_DOWN_CONTEXT = "zapit_ramp_down_seconds"


def ramp_down_from(context) -> float:
    """The conditions file's largest ramp-down from a validation's context (a pydantic ValidationInfo, a context dict or
    None), in seconds; 0 without it, the workflow then checking the file at Go."""
    return float((getattr(context, "context", context) or {}).get(RAMP_DOWN_CONTEXT, 0.0))


def max_ramp_down_seconds(path: str | Path) -> float:
    """A Zapit conditions file's highest offRampDownDuration_ms over its stimLocationsNN conditions, in seconds
    (the file's other checks are the workflow's, at Go). ValueError for a condition with none. A condition gives it in its
    Attributes, as Zapit writes it (stim_config), or at its top level."""
    doc = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    conditions = {k: v for k, v in doc.items() if re.fullmatch(r"stimLocations\d+", str(k))}

    def ramp(v):
        if not isinstance(v, dict):
            return None
        attributes = v.get("Attributes")
        if not isinstance(attributes, dict):
            attributes = {}
        return v.get("offRampDownDuration_ms", attributes.get("offRampDownDuration_ms"))

    ramp_ms = {k: ramp(v) for k, v in conditions.items()}
    missing = [k for k, v in ramp_ms.items() if v is None]
    if not conditions or missing:
        raise ValueError(f"the Zapit conditions file {path} has {'no conditions' if not conditions else ', '.join(missing) + ' with no offRampDownDuration_ms'}")
    ramps = [float(v) for v in ramp_ms.values() if v is not None]
    bad = [k for k, x in zip(conditions, ramps) if not math.isfinite(x) or x < 0]
    if bad:
        raise ValueError(f"the Zapit conditions file {path} has {', '.join(bad)} with an offRampDownDuration_ms that is not a finite number of 0 or more")
    return max(ramps) / 1000


def bank_ramp_down_seconds(bank: str | Path) -> float:
    """A ZapitDaq bank's longest laser ramp-down, in seconds, from its index (open_rigs.zapit's version 2): each laser-on variant's
    tail_cycles scan cycles at the bank's sample rate (OpenRigs.Zapit ZapitBank.LongestRampSeconds, the same rule).
    ValueError for a bank of another version or with no laser-on variant."""
    index = json.loads(Path(bank).read_text(encoding="utf-8"))
    if index.get("version") != 2:
        raise ValueError(f"{bank} is a version {index.get('version')} Zapit bank; version 2 is read")
    rate = float(index["sample_rate"])
    ramps = [v["tail_cycles"] * c["scan_cycle"]["length"] / rate
             for c in index["conditions"] for v in c["variants"] if v["laser_on"]]
    if not ramps:
        raise ValueError(f"{bank} has no laser-on variant")
    return max(ramps)


# The Zapit-Bonsai fields a block naming its NI device (zapit.device) must all give.
ZAPIT_DAQ_REQUIRED = ("device", "galvo_x_channel", "galvo_y_channel", "laser_channel", "led_channel", "photodiode_channel",
                      "trigger_channel", "sample_rate", "laser_min_max_mw", "laser_min_max_control_volts", "ceiling_mw",
                      "microns_per_pixel", "volts_per_pixel")

# The rule messages zapit's camera keys are refused with, the same in open_rigs.zapit.rig_config.
M1 = (f"zapit.camera names {ZAPIT_CAMERA}, but rig.yml has no camera: {ZAPIT_CAMERA_INSTANCE}: entry: add camera: "
      f"{ZAPIT_CAMERA_INSTANCE}: {{ discriminatorType: PylonCamera, serialNumber, pfsPath }}, or take zapit.camera out")
M2 = "zapit.camera is {}: the Zapit camera is camera: zapit:, so zapit.camera is Camera-Zapit"
M3 = "camera: zapit: is a {}: the Zapit camera is a Basler opened through Pylon (discriminatorType: PylonCamera)"
M4 = ("camera: {}: is a PylonCamera that zapit.camera does not name: only the Zapit camera, camera: zapit: named by "
      "zapit.camera: Camera-Zapit, is a PylonCamera")
M5 = ("zapit.camera is a mapping, the shape before 4 Dec 2026: the Zapit camera is now camera: zapit: (discriminatorType: "
      "PylonCamera, serialNumber, pfsPath, recordingWhiteCounts) and zapit.camera: Camera-Zapit; calibrationPfsPath and "
      "viewWhiteMargin are zapit's own keys")
M6 = "zapit names its NI device (zapit.device) but no camera: add zapit.camera: Camera-Zapit"
M7 = ("camera: {}: has no discriminatorType: write discriminatorType: SpinnakerCamera for a FLIR camera, PylonCamera for "
      "the Zapit camera")


class Zapit(BaseSchema):
    """Zapit on this rig: ZapitDaq's NI DAQ wiring and laser limits (the Zapit-Bonsai fields, all given once device is; the
    trigger line is the board's ZapitTrigger in wiring), and the camera entry it uses. A channel is named on its own (ao0,
    PFI0) beside the device; OpenRigs.Devices Rigs.Zapit gives the full paths ZapitDaq takes (Dev1/ao0, /Dev1/PFI0). The
    camera may be given before the device: the camera is then listed and judged, and no task opens it."""

    device: Optional[str] = Field(default=None, pattern=r"^\S+$", examples=["Dev1"], description="ZapitDaq's NI device, as NI MAX names it; with it, every Zapit-Bonsai field below is given.")
    galvo_x_channel: Optional[str] = Field(default=None, pattern=r"^ao\d+$", examples=["ao0"], description="The AO line driving the X galvo.")
    galvo_y_channel: Optional[str] = Field(default=None, pattern=r"^ao\d+$", examples=["ao1"], description="The AO line driving the Y galvo.")
    laser_channel: Optional[str] = Field(default=None, pattern=r"^ao\d+$", examples=["ao2"], description="The AO line setting the laser's power (its control volts).")
    led_channel: Optional[str] = Field(default=None, pattern=r"^ao\d+$", examples=["ao3"], description="The AO line driving the masking LED.")
    photodiode_channel: Optional[str] = Field(default=None, pattern=r"^ai\d+$", examples=["ai0"], description="The AI line reading the photodiode, for the laser curve.")
    laser_enable_channel: Optional[str] = Field(default=None, pattern=r"^port\d+/line\d+$", examples=["port0/line0"], description="The DO line driving the laser's digital enable (a 5 V TTL input, such as an Obis in mixed digital and analog modulation), on a port the card clocks: ZapitDaq holds it high exactly while the laser is above its off level, on the AO sample clock, and low otherwise. Absent, the default, no line is driven. Optional, and not part of the Zapit-Bonsai fields a block gives together.")
    blanking_times_ms: Optional[List[Annotated[float, Field(allow_inf_nan=False)]]] = Field(default=None, min_length=3, max_length=3, description="The laser blanking time, onset shift and offset shift, in ms, as open_rigs.zapit reads them. Absent, open_rigs.zapit uses 0.3, -0.12, 0.25. Optional, and not part of the Zapit-Bonsai fields a block gives together.")
    trigger_channel: Optional[str] = Field(default=None, pattern=r"^PFI\d+$", examples=["PFI0"], description="The PFI line the Behavior board's ZapitTrigger line is cabled to; each trial starts on it.")
    sample_rate: Optional[float] = Field(default=None, allow_inf_nan=False, gt=0, examples=[100000], description="AO samples a second, per channel; every bank is built at it.")
    laser_min_max_mw: Optional[List[Annotated[float, Field(allow_inf_nan=False)]]] = Field(default=None, min_length=2, max_length=2, description="The laser's lowest and highest power, in mW, at laserMinMaxControlVolts.")
    laser_min_max_control_volts: Optional[List[Annotated[float, Field(allow_inf_nan=False)]]] = Field(default=None, min_length=2, max_length=2, description="The laser's control volts at its lowest and highest power.")
    ceiling_mw: Optional[float] = Field(default=None, allow_inf_nan=False, ge=0, description="This rig's laser ceiling, a peak power in mW (a task's laserPowerMw is time-averaged per point, below its peak): open_rigs.zapit caps every volts value it hands out (bank, aiming, scanner calibration) at it. 0 means the laser is disabled: every laser volts value is 0 V.")
    microns_per_pixel: Optional[float] = Field(default=None, allow_inf_nan=False, gt=0, description="The Zapit camera's scale at the sample, in microns a pixel.")
    volts_per_pixel: Optional[float] = Field(default=None, allow_inf_nan=False, gt=0, description="The galvos' volts a camera pixel, the scanner calibration's starting guess.")
    invert_x_scanner: bool = Field(default=False, description="Whether the X galvo moves against the camera's X.")
    invert_y_scanner: bool = Field(default=False, description="Whether the Y galvo moves against the camera's Y.")
    camera: Optional[str] = Field(default=None, examples=[ZAPIT_CAMERA], description="The camera entry Zapit uses, by its device name: Camera-Zapit, the PylonCamera at camera: zapit:.")
    calibration_pfs_path: ArtefactPath = Field(
        default="calibration/Zapit-Calibration.pfs",
        description="The Zapit calibration workflow's camera settings (fixed exposure, free running), relative to rig.yml's folder.",
    )
    view_white_margin: float = Field(
        default=1.0, allow_inf_nan=False, gt=0, le=100,
        description="Zapit's live view and setup stills show the camera's recordingWhiteCounts times this as white: 1, the default, shows exactly the recording; above 1 dims the picture (1.25: 80 % as bright).",
    )

    @property
    def has_daq(self) -> bool:
        """Whether the block gives ZapitDaq's fields (zapit.device)."""
        return self.device is not None

    @field_validator("camera", mode="before")
    @classmethod
    def _camera_is_named(cls, value: Any) -> Any:
        if isinstance(value, dict):
            raise ValueError(M5)
        if isinstance(value, str) and value != ZAPIT_CAMERA:
            raise ValueError(M2.format(value))
        return value

    @model_validator(mode="after")
    def _zapit_bonsai_fields_together(self) -> "Zapit":
        if self.has_daq and self.camera is None:
            raise ValueError(M6)
        given = [name for name in ZAPIT_DAQ_REQUIRED if getattr(self, name) is not None]
        if given and len(given) < len(ZAPIT_DAQ_REQUIRED):
            fields = type(self).model_fields
            missing = [fields[name].alias or name for name in ZAPIT_DAQ_REQUIRED if getattr(self, name) is None]
            raise ValueError(f"zapit gives some of ZapitDaq's fields ({', '.join(fields[n].alias or n for n in given)}) but not {', '.join(missing)}: "
                             "a block with ZapitDaq's gives them all")
        for name, pair in (("laserMinMaxMw", self.laser_min_max_mw), ("laserMinMaxControlVolts", self.laser_min_max_control_volts)):
            if pair is not None and not pair[1] > pair[0]:
                raise ValueError(f"zapit.{name} must rise from the first value to the second, not {pair}")
        return self
