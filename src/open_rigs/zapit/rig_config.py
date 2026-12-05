"""A rig.yml's Zapit: its ``zapit`` block and the camera entry the block names, in one dataclass.

Hand-written per rig; wiring and limits only (calibrations, the sample and the bank live elsewhere). A missing
required field, an unknown key or a bad value is refused with the field named: a rig never runs on a guess. The rules
are the lab rig model's (open_rigs.rigs.lab_rig), with its messages.

The NI device's fields (``device`` and the lines, laser limits and scales) are given together or not at all: a block
with only ``camera`` is a rig whose Zapit camera is in before its NI card (``has_daq`` False).
``blankingTimesMs`` (blanking time, onset shift, offset shift) falls back to 0.3, -0.12, 0.25 (MATLAB Zapit's) only when
the key is absent; a present value is used as given. ``laserEnableChannel`` (a DO line on the device, e.g.
``port0/line0``) is the laser's digital enable, which ZapitDaq holds high exactly while the laser is above its off level;
absent, no such line is driven.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from pathlib import Path, PureWindowsPath

import yaml

from open_rigs.components.video import PYLON_CAMERA, SERIAL_IS_A_NUMBER, ZAPIT_CAMERA, ZAPIT_CAMERA_INSTANCE
from open_rigs.components.zapit import M1, M2, M3, M4, M5, M6, M7
from open_rigs.zapit.laser import LaserCalibration

_DAQ = ("device", "galvoXChannel", "galvoYChannel", "laserChannel", "ledChannel", "photodiodeChannel",
        "triggerChannel", "sampleRate", "laserMinMaxMw", "laserMinMaxControlVolts", "ceilingMw",
        "micronsPerPixel", "voltsPerPixel")
_OPTIONAL = ("invertXScanner", "invertYScanner", "blankingTimesMs", "laserEnableChannel", "camera", "calibrationPfsPath",
             "viewWhiteMargin")
_PYLON = ("discriminatorType", "serialNumber", "pfsPath", "recordingWhiteCounts")
MATLAB_BLANKING_MS = (0.3, -0.12, 0.25)


class ZapitConfigError(ValueError):
    pass


@dataclass(frozen=True)
class CameraEntry:
    """The PylonCamera entry zapit.camera names (camera: zapit:)."""
    serial_number: str
    pfs_path: str                            # relative to rig.yml's folder
    recording_white_counts: float = 4095.0   # the Mono12 count the mp4 shows as 255, every frame


@dataclass(frozen=True)
class ZapitRig:
    camera: CameraEntry | None
    device: str | None = None                # NI device, e.g. "Dev1"; None before the NI card is in
    galvo_x_channel: str | None = None       # AO lines, e.g. "ao0"
    galvo_y_channel: str | None = None
    laser_channel: str | None = None
    led_channel: str | None = None
    photodiode_channel: str | None = None    # AI line, e.g. "ai0"
    trigger_channel: str | None = None       # PFI line the Harp trigger arrives on, e.g. "PFI0"
    sample_rate: float | None = None         # Hz
    laser_min_max_mw: tuple[float, float] | None = None
    laser_min_max_control_volts: tuple[float, float] | None = None
    ceiling_mw: float | None = None          # caps every volts value handed out (not the laser-curve staircase); 0 = laser disabled
    microns_per_pixel: float | None = None
    volts_per_pixel: float | None = None
    invert_x_scanner: bool = False
    invert_y_scanner: bool = False
    blanking_times_ms: tuple[float, float, float] = MATLAB_BLANKING_MS   # blanking time, onset shift, offset shift
    laser_enable_channel: str | None = None   # DO line, e.g. "port0/line0": the laser's digital enable; None for none
    calibration_pfs_path: str = "calibration/Zapit-Calibration.pfs"      # relative to rig.yml's folder
    view_white_margin: float = 1.0           # the live view's and stills' white is the recording's times this

    @property
    def has_daq(self) -> bool:
        """Whether the block gives ZapitDaq's fields (zapit.device)."""
        return self.device is not None

    @classmethod
    def from_rig(cls, doc: object) -> ZapitRig | None:
        """The Zapit of a whole rig.yml (the loaded mapping); None when it has no zapit block."""
        if not isinstance(doc, dict):
            raise ZapitConfigError("rig.yml must be a mapping")
        cameras = doc.get("camera") or {}
        if not isinstance(cameras, dict):
            raise ZapitConfigError("rig.yml's camera must be a mapping of named entries")
        for name, entry in cameras.items():
            if isinstance(entry, dict) and "discriminatorType" not in entry:
                raise ZapitConfigError(M7.format(name))
        block = doc.get("zapit")
        if block is not None and not isinstance(block, dict):
            raise ZapitConfigError("The rig.yml zapit block must be a mapping")
        b = block or {}
        if isinstance(b.get("camera"), dict):
            raise ZapitConfigError(M5)
        if b.get("camera") is not None and b["camera"] != ZAPIT_CAMERA:
            raise ZapitConfigError(M2.format(b["camera"]))
        if b.get("device") is not None and b.get("camera") is None:
            raise ZapitConfigError(M6)
        named = b.get("camera") is not None
        entry = cameras.get(ZAPIT_CAMERA_INSTANCE)
        if named and entry is None:
            raise ZapitConfigError(M1)
        kind = lambda e: e.get("discriminatorType") if isinstance(e, dict) else None  # noqa: E731
        if entry is not None and kind(entry) != PYLON_CAMERA:
            raise ZapitConfigError(M3.format(kind(entry)))
        for name, other in cameras.items():
            if kind(other) == PYLON_CAMERA and (name != ZAPIT_CAMERA_INSTANCE or not named):
                raise ZapitConfigError(M4.format(name))
        if block is None:
            return None

        given = [k for k in _DAQ if b.get(k) is not None]
        missing = [k for k in _DAQ if b.get(k) is None]
        if given and missing:
            raise ZapitConfigError(f"rig.yml zapit block is missing: {', '.join(missing)}")
        unknown = sorted(str(k) for k in set(b) - set(_DAQ) - set(_OPTIONAL))
        if unknown:
            raise ZapitConfigError(f"rig.yml zapit block has unknown keys: {', '.join(unknown)}")

        def text(k):
            if not isinstance(b[k], str) or not b[k].strip():
                raise ZapitConfigError(f"zapit.{k} must be a non-empty string")
            return b[k].strip()

        def num(k, positive=True, top=math.inf, where="zapit", source=b):
            v = source[k]
            if (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0
                    or (positive and v == 0) or v > top):
                raise ZapitConfigError(f"{where}.{k} must be {'a positive' if positive else 'a non-negative'} number"
                                       f"{'' if top == math.inf else f' at most {top:g}'}, not {v!r}")
            return float(v)

        def pair(k):
            v = b[k]
            if (not isinstance(v, (list, tuple)) or len(v) != 2 or any(isinstance(x, bool) or not isinstance(
                    x, (int, float)) or not math.isfinite(x) for x in v) or not v[1] > v[0]):
                raise ZapitConfigError(f"zapit.{k} must be two numbers rising from the first to the second")
            return float(v[0]), float(v[1])

        def flag(k):
            v = b.get(k, False)
            if not isinstance(v, bool):
                raise ZapitConfigError(f"zapit.{k} must be true or false")
            return v

        def path(k, source, where):
            v = source[k]
            if not isinstance(v, str) or not v.strip():
                raise ZapitConfigError(f"{where}.{k} must be a non-empty path")
            if PureWindowsPath(v).drive or PureWindowsPath(v).root:
                raise ZapitConfigError(f"{where}.{k} is a full path: give it relative to rig.yml's folder")
            return v.strip()

        blanking = MATLAB_BLANKING_MS
        if "blankingTimesMs" in b:
            v = b["blankingTimesMs"]
            if (not isinstance(v, (list, tuple)) or len(v) != 3 or any(
                    isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in v) or v[0] <= 0):
                raise ZapitConfigError("zapit.blankingTimesMs must be three finite numbers, the first positive")
            blanking = (float(v[0]), float(v[1]), float(v[2]))
        enable = None
        if "laserEnableChannel" in b:
            enable = b["laserEnableChannel"]
            if not isinstance(enable, str) or not re.fullmatch(r"port\d+/line\d+", enable.strip()):
                raise ZapitConfigError(f"zapit.laserEnableChannel must be a DO line such as port0/line0, not {enable!r}")
            enable = enable.strip()

        camera = None
        if entry is not None:
            where = f"camera.{ZAPIT_CAMERA_INSTANCE}"
            extra = sorted(str(k) for k in set(entry) - set(_PYLON))
            if extra:
                raise ZapitConfigError(f"{where} has keys a PylonCamera does not take: {', '.join(extra)}")
            for k in ("serialNumber", "pfsPath"):
                if k not in entry:
                    raise ZapitConfigError(f"{where}.{k} is missing")
            serial = entry["serialNumber"]
            if isinstance(serial, (int, float)) and not isinstance(serial, bool):
                raise ZapitConfigError(f"{where}." + SERIAL_IS_A_NUMBER.format(serial))
            if not isinstance(serial, str) or not serial.strip():
                raise ZapitConfigError(f"{where}.serialNumber must be non-empty text")
            white = num("recordingWhiteCounts", top=65535, where=where, source=entry) if "recordingWhiteCounts" in entry else 4095.0
            camera = CameraEntry(serial.strip(), path("pfsPath", entry, where), white)

        rig = cls(camera, invert_x_scanner=flag("invertXScanner"), invert_y_scanner=flag("invertYScanner"),
                  blanking_times_ms=blanking, laser_enable_channel=enable,
                  calibration_pfs_path=path("calibrationPfsPath", b, "zapit") if "calibrationPfsPath" in b else cls.calibration_pfs_path,
                  view_white_margin=num("viewWhiteMargin", top=100) if "viewWhiteMargin" in b else cls.view_white_margin)
        if not given:
            return rig
        return replace(rig, device=text("device"), galvo_x_channel=text("galvoXChannel"), galvo_y_channel=text("galvoYChannel"),
                       laser_channel=text("laserChannel"), led_channel=text("ledChannel"),
                       photodiode_channel=text("photodiodeChannel"), trigger_channel=text("triggerChannel"),
                       sample_rate=num("sampleRate"), laser_min_max_mw=pair("laserMinMaxMw"),
                       laser_min_max_control_volts=pair("laserMinMaxControlVolts"), ceiling_mw=num("ceilingMw", positive=False),
                       microns_per_pixel=num("micronsPerPixel"), volts_per_pixel=num("voltsPerPixel"))

    def laser(self, fit=None) -> LaserCalibration:
        if self.laser_min_max_control_volts is None or self.laser_min_max_mw is None:
            raise ZapitConfigError("rig.yml's zapit block names no NI device (zapit.device), so it has no laser")
        return LaserCalibration(self.laser_min_max_control_volts, self.laser_min_max_mw, fit)


def read_rig_zapit(rig_yml, require: bool = True) -> ZapitRig | None:
    """The Zapit of a rig.yml (path, or the loaded mapping). No zapit block: None when ``require`` is False
    (a desk or a rig without Zapit), otherwise refused."""
    if isinstance(rig_yml, (str, Path)):
        rig_yml = yaml.safe_load(Path(rig_yml).read_text(encoding="utf-8")) or {}
    rig = ZapitRig.from_rig(rig_yml)
    if rig is None and require:
        raise ZapitConfigError("rig.yml has no zapit block")
    return rig
