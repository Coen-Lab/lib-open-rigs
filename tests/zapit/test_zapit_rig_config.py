import copy
import re
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from open_rigs.components.video import SERIAL_IS_A_NUMBER
from open_rigs.components.zapit import M1, M2, M3, M4, M5, M6, M7, Zapit
from open_rigs.rigs.lab_rig import LabRig
from open_rigs.zapit.rig_config import ZapitConfigError, ZapitRig, read_rig_zapit

BLOCK = {"device": "Dev1", "galvoXChannel": "ao0", "galvoYChannel": "ao1", "laserChannel": "ao2", "ledChannel": "ao3",
         "photodiodeChannel": "ai0", "triggerChannel": "PFI0", "sampleRate": 100000,
         "laserMinMaxMw": [0.0, 75.0], "laserMinMaxControlVolts": [0.0, 5.0], "ceilingMw": 20.0,
         "micronsPerPixel": 11.7, "voltsPerPixel": 0.0015,
         "invertXScanner": True,
         "camera": "Camera-Zapit"}
CAMERA = {"discriminatorType": "PylonCamera", "serialNumber": "40123456", "pfsPath": "calibration/Zapit-Experiment.pfs"}
DOC = {"camera": {"zapit": CAMERA}, "zapit": BLOCK}
B2_BOTH = yaml.safe_load((Path(__file__).parents[2] / "fixtures" / "rig-yml" / "B2-both.yml").read_text(encoding="utf-8"))
SPINNAKER = {"discriminatorType": "SpinnakerCamera", "serialNumber": "1"}


def rig(block=None, **camera):
    """DOC with the zapit block's keys changed (None deletes one) and camera entries changed (None deletes one)."""
    doc = copy.deepcopy(DOC)
    for key, value in (block or {}).items():
        doc["zapit"].pop(key, None) if value is None else doc["zapit"].__setitem__(key, value)
    for key, value in camera.items():
        doc["camera"].pop(key, None) if value is None else doc["camera"].__setitem__(key, value)
    return doc


def edit(doc, path, value):
    """`doc` with the value at a dotted path set, or deleted for None (a whole block too)."""
    *parents, last = path.split(".")
    node = doc
    for key in parents:
        node = node[key]
    node.pop(last, None) if value is None else node.__setitem__(last, value)
    return doc


# The rules (plan section 2), each a change to B2-both and the message both validators give, None for valid.
RULES = [
    ("valid", [], None),
    ("1 no camera entry", [("camera.zapit", None)], M1),
    ("2 another name", [("zapit.camera", "Camera-Face")], M2.format("Camera-Face")),
    ("3 entry not a PylonCamera", [("camera.zapit", {**SPINNAKER, "exposureUs": 1})], M3.format("SpinnakerCamera")),
    ("3 only the entry's word", [("camera.zapit.discriminatorType", "SpinnakerCamera")], M3.format("SpinnakerCamera")),
    ("4 a second PylonCamera", [("camera.side", dict(B2_BOTH["camera"]["zapit"]))], M4.format("side")),
    ("4 entry with no zapit block", [("zapit", None)], M4.format("zapit")),
    ("4 entry with no zapit.camera", [("zapit", {})], M4.format("zapit")),
    ("4 only the entry's word", [("camera.face.discriminatorType", "PylonCamera")], M4.format("face")),
    ("5 the old mapping", [("zapit.camera", {"serialNumber": "1"})], M5),
    ("6 device without camera", [("zapit.camera", None)], M6),
    ("7 no kind", [("camera.face.discriminatorType", None)], M7.format("face")),
    ("9 camera before the NI card", [("zapit", {"camera": "Camera-Zapit"})], None),
]


@pytest.mark.parametrize("changes, message", [r[1:] for r in RULES], ids=[r[0] for r in RULES])
def test_both_validators_keep_the_rules_with_one_message(changes, message):
    doc = copy.deepcopy(B2_BOTH)
    for path, value in changes:
        edit(doc, path, value)
    if message is None:
        LabRig.model_validate(doc)
        ZapitRig.from_rig(doc)
        return
    with pytest.raises(ValidationError, match=re.escape(message)):
        LabRig.model_validate(doc)
    with pytest.raises(ZapitConfigError, match=re.escape(message)):
        ZapitRig.from_rig(doc)


@pytest.mark.parametrize("entry, key", [("zapit", "exposureUs"), ("zapit", "pixelFormat"), ("face", "pfsPath"),
                                        ("face", "recordingWhiteCounts")])
def test_a_key_of_the_other_kind_is_unknown(entry, key):
    doc = copy.deepcopy(B2_BOTH)
    doc["camera"][entry][key] = "Mono8" if key == "pixelFormat" else 1
    with pytest.raises(ValidationError, match=rf"camera\.{entry}\.{key}, which no lab workflow uses"):
        LabRig.model_validate(doc)
    if entry == "zapit":
        with pytest.raises(ZapitConfigError, match=f"keys a PylonCamera does not take: {key}"):
            ZapitRig.from_rig(doc)


def test_the_zapit_camera_is_on_one_trigger_line_or_none():
    # Rule 8: a SpinnakerCamera on exactly one DO0 or DO1 CameraTrigger line, a PylonCamera on one or none.
    doc = copy.deepcopy(B2_BOTH)
    wiring = doc["behaviorBoard"]["main"]["wiring"]
    LabRig.model_validate(doc)
    wiring["DO0"]["targets"].append("Camera-Zapit")
    LabRig.model_validate(doc)
    wiring["DO1"] = {"device": "CameraTrigger", "targets": ["Camera-Zapit"]}
    with pytest.raises(ValidationError, match="camera zapit is on 2 CameraTrigger lines, and the Zapit camera is on one or none"):
        LabRig.model_validate(doc)
    doc = copy.deepcopy(B2_BOTH)
    doc["behaviorBoard"]["main"]["wiring"]["DO0"]["targets"].remove("Camera-Face")
    with pytest.raises(ValidationError, match="camera face is on 0 CameraTrigger lines, and a camera needs exactly one"):
        LabRig.model_validate(doc)


def test_the_camera_before_the_ni_card_has_no_daq():
    r = ZapitRig.from_rig(rig({k: None for k in BLOCK if k != "camera"}))
    assert r is not None and not r.has_daq and r.device is None and r.camera is not None
    with pytest.raises(ZapitConfigError, match="no NI device"):
        r.laser()


def test_a_full_block_reads():
    r = ZapitRig.from_rig(DOC)
    assert r is not None and r.has_daq
    assert r.device == "Dev1" and r.ceiling_mw == 20.0 and r.invert_x_scanner and not r.invert_y_scanner
    assert r.laser().max_mw == 75.0
    assert r.camera is not None
    assert (r.camera.serial_number, r.camera.pfs_path, r.camera.recording_white_counts) == (
        "40123456", "calibration/Zapit-Experiment.pfs", 4095.0)
    assert (r.calibration_pfs_path, r.view_white_margin) == ("calibration/Zapit-Calibration.pfs", 1.0)


@pytest.mark.parametrize("key", [k for k in BLOCK if k not in ("invertXScanner", "camera")])
def test_a_missing_daq_field_is_refused_by_name(key):
    with pytest.raises(ZapitConfigError, match=key):
        ZapitRig.from_rig(rig({key: None}))


@pytest.mark.parametrize("change", [{"ceilingMw": -1}, {"ceilingMw": True}, {"sampleRate": "fast"}, {"laserMinMaxMw": [5, 1]},
                                    {"safetyGate": {"layer": "software"}}, {"extra": 1},
                                    {"invertXScanner": "yes"}, {"earlyStopLeadSeconds": 0.1}, {"triggerFilterSeconds": 1e-4},
                                    {"invertXscanner": True}, {"device": ""}, {"experimentPfsPath": "x.pfs"},
                                    {"viewWhitePercentile": 97.3}, {"viewWhiteMargin": 0}, {"viewWhiteMargin": 101},
                                    {"calibrationPfsPath": "C:/x.pfs"}])
def test_bad_values_are_refused(change):
    with pytest.raises(ZapitConfigError):
        ZapitRig.from_rig(rig(change))


@pytest.mark.parametrize("entry", [{**CAMERA, "serialNumber": ""}, {**CAMERA, "serialNumber": "  "}, {k: v for k, v in CAMERA.items() if k != "pfsPath"},
                                   {k: v for k, v in CAMERA.items() if k != "serialNumber"},
                                   {**CAMERA, "pfsPath": "C:/calibration/x.pfs"}, {**CAMERA, "recordingWhiteCounts": 0},
                                   {**CAMERA, "recordingWhiteCounts": 70000}])
def test_a_bad_camera_entry_is_refused_by_both_validators(entry):
    doc = copy.deepcopy(B2_BOTH)
    doc["camera"]["zapit"] = entry
    with pytest.raises(ZapitConfigError, match=r"camera\.zapit\."):
        ZapitRig.from_rig(doc)
    with pytest.raises(ValidationError):
        LabRig.model_validate(doc)


def test_a_serial_number_written_as_a_number_is_told_to_be_quoted():
    doc = copy.deepcopy(B2_BOTH)
    doc["camera"]["zapit"]["serialNumber"] = 24876055
    message = SERIAL_IS_A_NUMBER.format(24876055)
    with pytest.raises(ValidationError, match=re.escape(message)):
        LabRig.model_validate(doc)
    with pytest.raises(ZapitConfigError, match=re.escape("camera.zapit." + message)):
        ZapitRig.from_rig(doc)


def test_the_zapit_keys_and_the_camera_white_read():
    r = ZapitRig.from_rig(rig({"calibrationPfsPath": "c.pfs", "viewWhiteMargin": 1.25},
                              zapit={**CAMERA, "recordingWhiteCounts": 128}))
    assert r is not None and r.camera is not None
    assert (r.calibration_pfs_path, r.view_white_margin, r.camera.recording_white_counts) == ("c.pfs", 1.25, 128.0)


def test_the_laser_enable_channel_is_an_optional_do_line():
    plain = ZapitRig.from_rig(DOC)
    assert plain is not None and plain.laser_enable_channel is None
    given = ZapitRig.from_rig(rig({"laserEnableChannel": " port0/line0 "}))
    assert given is not None and given.laser_enable_channel == "port0/line0"
    for bad in ("Dev1/port0/line0", "ao4", "", 0):
        with pytest.raises(ZapitConfigError, match="laserEnableChannel"):
            ZapitRig.from_rig(rig({"laserEnableChannel": bad}))


def test_a_zero_ceiling_means_laser_disabled_and_reads():
    r = ZapitRig.from_rig(rig({"ceilingMw": 0}))
    assert r is not None and r.ceiling_mw == 0.0


def test_read_from_a_rig_yml(tmp_path):
    p = tmp_path / "rig.yml"
    p.write_text(yaml.safe_dump({"rootPath": "C:/data", **DOC}))
    r = read_rig_zapit(p)
    assert r is not None and r.microns_per_pixel == 11.7
    p.write_text(yaml.safe_dump({"rootPath": "C:/data"}))
    assert read_rig_zapit(p, require=False) is None
    with pytest.raises(ZapitConfigError, match="no zapit block"):
        read_rig_zapit(p)


def test_blanking_times_are_read():
    r = ZapitRig.from_rig(rig({"blankingTimesMs": [0.4, -0.1, 0.2]}))
    assert r is not None and r.blanking_times_ms == (0.4, -0.1, 0.2)
    d = ZapitRig.from_rig(DOC)
    assert d is not None and d.blanking_times_ms == (0.3, -0.12, 0.25)


@pytest.mark.parametrize("change", [{"blankingTimesMs": [0.3, 0.1]}, {"blankingTimesMs": "x"},
                                    {"blankingTimesMs": [0, 0, 0]}, {"hostname": "x"}, {"host": "localhost"}, {"port": 1488},
                                    {"hardwareTriggered": True}])
def test_bad_new_keys_are_refused(change):
    with pytest.raises(ZapitConfigError):
        ZapitRig.from_rig(rig(change))


def test_the_old_max_trial_seconds_is_an_unknown_key():
    # A trial's length is the task's (its Arm's duration, ZapitBank.LongestTrialSeconds at most), never rig.yml's.
    with pytest.raises(ZapitConfigError, match="unknown keys: maxTrialSeconds"):
        ZapitRig.from_rig(rig({"maxTrialSeconds": 3.0}))


@pytest.mark.parametrize("key", ["ceilingMw", "sampleRate", "voltsPerPixel"])
@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_a_number_that_is_not_finite_is_refused_by_both_validators(key, value):
    with pytest.raises(ZapitConfigError, match=key):
        ZapitRig.from_rig(rig({key: value}))
    with pytest.raises(ValidationError):
        Zapit.model_validate({**BLOCK, key: value})


def test_a_laser_pair_that_is_not_finite_is_refused():
    with pytest.raises(ZapitConfigError, match="laserMinMaxMw"):
        ZapitRig.from_rig(rig({"laserMinMaxMw": [0.0, float("inf")]}))


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_blanking_times_must_be_finite_and_named(value):
    with pytest.raises(ZapitConfigError, match="blankingTimesMs"):
        ZapitRig.from_rig(rig({"blankingTimesMs": [0.3, value, 0.0]}))


def test_a_key_yaml_does_not_read_as_text_or_a_root_that_is_no_mapping_is_refused_by_name():
    with pytest.raises(ZapitConfigError, match="unknown keys: 1, None"):
        ZapitRig.from_rig(rig({1: "x", None: "y"}))
    for text in (["a", "b"], 5):
        with pytest.raises(ZapitConfigError, match="must be a mapping"):
            read_rig_zapit(text)
