import copy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from open_rigs.rigs.lab_rig import LabRig

HARP = {"portName": "COM1", "usbSerial": "X"}
STAGE = {"baseTransverse": 0, "radialLeft": 0, "radialRight": 0, "elevationLeft": 0, "elevationRight": 0}
SPINNAKER = {"discriminatorType": "SpinnakerCamera"}
CAMERA_LINE = {"DO0": {"device": "CameraTrigger", "targets": ["Camera-Face", "Camera-Pupil", "Camera-Body"]}}

RIG = {
    "rootPath": "C:\\Data",
    "behaviorBoard": {"main": {
        **HARP,
        "pulseController": {"outputPulseEnable": "DO1, DO2, DO3", "outputs": {
            "DO1": {"discriminatorType": "CalibratedPulse", "artefact": "calibration/RewardValve-Left.json"},
            "DO2": {"discriminatorType": "CalibratedPulse", "artefact": "calibration/RewardValve-Right.json"},
            "DO3": {"discriminatorType": "TaskPulse"},
        }},
        "wiring": {
            **CAMERA_LINE,
            "DO1": {"device": "RewardValve", "name": "left"},
            "DO2": {"device": "RewardValve", "name": "right"},
            "DO3": {"device": "ZapitTrigger"},
        },
    }},
    "timestampGeneratorGen3": {"main": HARP},
    "stepperDriver": {"a": HARP, "b": HARP},
    "licketySplit": {"left": HARP, "right": HARP},
    "camera": {"face": {**SPINNAKER, "serialNumber": "1"}, "pupil": {**SPINNAKER, "serialNumber": "2"}, "body": {**SPINNAKER, "serialNumber": "3"}},
    "projector": {"meshPath": "calibration/Projector-Mesh.csv", "gammaPath": "calibration/Projector-Gamma.bmp"},
    "speakerArray": {
        "device": {"deviceName": "Speakers"},
        "speakers": {"centre": {"position": {"azimuth": 0, "elevation": 15}, "channel": 2, "filter": "calibration/Speaker-Centre.json"}},
        "penaltySoundChannel": 2,
    },
    "lickSpoutDefaultPosition": STAGE,
    "zapit": {},
}


def rig_with(**wiring):
    rig = copy.deepcopy(RIG)
    rig["behaviorBoard"]["main"]["wiring"] = {**CAMERA_LINE, **wiring}
    return rig


def test_template_validates():
    rig = LabRig.model_validate(RIG)
    assert rig.speaker_array.penalty_sound_channel == 2


def test_a_value_left_as_change_me_is_refused_by_its_key():
    # A rig.yml copied from the template with CHANGE-ME left in passed the model.
    rig = copy.deepcopy(RIG)
    rig["rootPath"] = "CHANGE-ME"
    rig["licketySplit"]["left"] = {**HARP, "usbSerial": "CHANGE-ME"}
    with pytest.raises(ValidationError, match=r"still has CHANGE-ME at licketySplit\.left\.usbSerial, rootPath "):
        LabRig.model_validate(rig)


def test_lick_thresholds_left_out_keep_the_boards_own():
    rig = LabRig.model_validate(RIG)
    assert rig.lickety_split["left"].channel0_trigger_threshold is None
    assert rig.lickety_split["left"].channel0_untrigger_threshold is None
    both = copy.deepcopy(RIG)
    both["licketySplit"]["left"] = {**HARP, "channel0TriggerThreshold": 90, "channel0UntriggerThreshold": 98}
    assert LabRig.model_validate(both).lickety_split["left"].channel0_trigger_threshold == 90


@pytest.mark.parametrize("thresholds, message", [
    # 0/0, every rig's copy of the template from 15 Nov 2026, hung the board about 1 s after start.
    ({"channel0TriggerThreshold": 0, "channel0UntriggerThreshold": 0}, "channel0TriggerThreshold is 0, and it must be above 0"),
    ({"channel0TriggerThreshold": 50, "channel0UntriggerThreshold": 50}, "channel0TriggerThreshold 50 must be below channel0UntriggerThreshold 50"),
    ({"channel0TriggerThreshold": 98, "channel0UntriggerThreshold": 90}, "channel0TriggerThreshold 98 must be below channel0UntriggerThreshold 90"),
    ({"channel0UntriggerThreshold": 10}, "channel0UntriggerThreshold is 10 with no channel0TriggerThreshold"),
])
def test_lick_thresholds_the_board_cannot_take_are_refused(thresholds, message):
    rig = copy.deepcopy(RIG)
    rig["licketySplit"]["right"] = {**HARP, **thresholds}
    with pytest.raises(ValidationError, match=f"licketySplit right: {message}.* Leave both out to keep the board's own thresholds"):
        LabRig.model_validate(rig)


def test_the_background_noise_is_a_rig_file_the_speaker_array_names():
    # The lab's one noise: RigConfigs\shared beside the rig's folder, listed with the rig's other files.
    from open_rigs.core.artefacts import rig_artefacts

    rig = copy.deepcopy(RIG)
    rig["speakerArray"]["backgroundNoise"] = "../shared/sounds/background_noise.wav"
    found = rig_artefacts(LabRig.model_validate(rig))
    assert found["speakerArray.backgroundNoise"] == "../shared/sounds/background_noise.wav"
    assert LabRig.model_validate(RIG).speaker_array.background_noise is None


@pytest.mark.parametrize("key, path", [("meshPath", "C:\\RigConfigs\\RIG\\calibration\\Projector-Mesh.csv"),
                                       ("gammaPath", "/calibration/Projector-Gamma.bmp")])
def test_projector_files_are_relative_to_rig_yml(key, path):
    # ProjectorDisplay resolves them against rig.yml's folder and refuses a full path at Start.
    from open_rigs.core.artefacts import rig_artefacts

    found = rig_artefacts(LabRig.model_validate(RIG))
    assert found["projector.meshPath"] == "calibration/Projector-Mesh.csv"
    assert found["projector.gammaPath"] == "calibration/Projector-Gamma.bmp"
    rig = copy.deepcopy(RIG)
    rig["projector"][key] = path
    name = path.replace("\\", "/").rsplit("/", 1)[1]
    with pytest.raises(ValidationError, match=f"projector.{key}\n.* is a full path") as refused:
        LabRig.model_validate(rig)
    assert f"`calibration/{name}`" in str(refused.value)


def test_the_projector_s_live_view_copy_is_on_at_10_a_second_and_480_wide_unless_set():
    # ProjectorDisplay's copy of the display for a controller's window (OpenRigs.Vision CopyDisplay), decided 4 Dec 2026.
    view = LabRig.model_validate(RIG).projector.live_view
    assert (view.enabled, view.rate, view.width) == (True, 10, 480)
    rig = copy.deepcopy(RIG)
    rig["projector"]["liveView"] = {"rate": 1, "enabled": False}
    view = LabRig.model_validate(rig).projector.live_view
    assert (view.enabled, view.rate, view.width) == (False, 1, 480)


@pytest.mark.parametrize("live_view, refused", [({"rate": 0}, "rate"), ({"rate": 61}, "rate"), ({"width": 0}, "width")])
def test_a_projector_live_view_rate_or_width_out_of_range_is_refused(live_view, refused):
    rig = copy.deepcopy(RIG)
    rig["projector"]["liveView"] = live_view
    with pytest.raises(ValidationError, match=f"projector.liveView.{refused}"):
        LabRig.model_validate(rig)


def test_a_projector_live_view_height_is_refused():
    # The copy's height keeps the display's shape: rig.yml gives only its width.
    rig = copy.deepcopy(RIG)
    rig["projector"]["liveView"] = {"height": 270}
    with pytest.raises(ValidationError, match="rig.yml has projector.liveView.height, which no lab workflow uses"):
        LabRig.model_validate(rig)


@pytest.mark.parametrize("edit", [
    lambda rig: rig["behaviorBoard"]["main"]["pulseController"]["outputs"]["DO1"].update(artefact="C:\\RigConfigs\\RIG\\calibration\\RewardValve-Left.json"),
    lambda rig: rig["speakerArray"]["speakers"]["centre"].update(filter="/calibration/Speaker-Centre.json"),
    lambda rig: rig["speakerArray"].update(backgroundNoise="D:/shared/sounds/background_noise.wav"),
])
def test_every_rig_file_is_relative_to_rig_yml(edit):
    # Only the projector's files refused a full path; the valves', the speakers' and the noise's passed.
    rig = copy.deepcopy(RIG)
    edit(rig)
    with pytest.raises(ValidationError, match="is a full path: give it relative to rig.yml's folder"):
        LabRig.model_validate(rig)


def test_old_keys_gone():
    # The generated C# refuses a key its classes lack, so a rig.yml still holding these stops at Start.
    keys = set(LabRig.model_json_schema(by_alias=True)["properties"])
    assert not keys & {"rewardValves", "interPulseInterval", "version"}


@pytest.mark.parametrize(
    "edit, keys",
    [
        (lambda rig: rig.update(rewardValves={"left": 1}, interPulseInterval=0.1), "interPulseInterval, rewardValves"),
        (lambda rig: rig["zapit"].update(triggerLine="DO3"), "zapit.triggerLine"),
        (lambda rig: rig["behaviorBoard"]["main"]["wiring"]["DO1"].update(valve="left"),
         "behaviorBoard.main.wiring.DO1.valve"),
        (lambda rig: rig["camera"]["face"].update(exposure=1), "camera.face.exposure"),
        (lambda rig: rig["camera"]["face"].update(exposureTime=1, gain=0), "camera.face.exposureTime, camera.face.gain"),
    ],
)
def test_unknown_keys_refused(edit, keys):
    # The generated C# refuses a key its classes lack, so a rig.yml still holding one stops at Start.
    rig = copy.deepcopy(RIG)
    edit(rig)
    with pytest.raises(ValidationError, match=f"rig.yml has {keys}, which no lab workflow uses") as refused:
        LabRig.model_validate(rig)
    assert "(lab rig model, open_rigs.rigs.lab_rig)" in str(refused.value)


def test_people_only_wiring_keys_kept():
    rig = copy.deepcopy(RIG)
    rig["behaviorBoard"]["main"]["wiring"]["DO3"] = {"device": "ZapitTrigger", "note": "also the masking light", "part": "BNC"}
    LabRig.model_validate(rig)


def test_every_part_optional():
    # Each workflow takes the parts it drives: a rig.yml with none of them, or a box's two, is a rig.
    rig = LabRig.model_validate({"rootPath": "C:/Data"})
    assert (rig.behavior_board, rig.camera, rig.speaker_array, rig.zapit, rig.projector) == ({}, {}, None, None, None)
    trigger = {"wiring": {"DO0": {"device": "CameraTrigger", "targets": ["Camera-Overhead"]}}}
    box = LabRig.model_validate({"rootPath": "C:/Data", "behaviorBoard": {"main": {**HARP, **trigger}}, "camera": {"overhead": {**SPINNAKER, "serialNumber": "1"}}})
    assert list(box.camera) == ["overhead"] and list(box.behavior_board) == ["main"]



def test_a_rig_built_by_field_name():
    # A workflow's rig template is built in Python, its parts named by field.
    from open_rigs.components.harp_boards import BehaviorBoard
    from open_rigs.components.video import VideoEncoder

    rig = LabRig(root_path="C:/Data", rig_id="S1", behavior_board={"main": BehaviorBoard(port_name="COM3", usb_serial="X")},
                 video_encoder=VideoEncoder(codec="h264_qsv"))
    assert rig.video_encoder is not None and rig.video_encoder.codec == "h264_qsv" and rig.rig_id == "S1"


def test_one_valve_is_enough():
    rig = copy.deepcopy(RIG)
    del rig["zapit"]
    rig["behaviorBoard"]["main"]["wiring"] = {**CAMERA_LINE, "DO1": {"device": "RewardValve", "name": "left"}}
    LabRig.model_validate(rig)


def test_three_valves_on_any_pulsed_line():
    # The arena: each valve is its own piece, by its name, on any line the board can pulse (DO0 to DO3, DOPort0 to 2).
    rig = copy.deepcopy(RIG)
    main = rig["behaviorBoard"]["main"]
    main["wiring"]["DOPort0"] = {"device": "RewardValve", "name": "centre"}
    main["pulseController"]["outputs"]["DOPort0"] = {"discriminatorType": "CalibratedPulse", "artefact": "calibration/RewardValve-Centre.json"}
    main["pulseController"]["outputPulseEnable"] = "DO1, DO2, DO3, DOPort0"
    valves = LabRig.model_validate(rig).reward_valves()
    assert valves == {"RewardValve-Left": ("BehaviorBoard-Main", "DO1"), "RewardValve-Right": ("BehaviorBoard-Main", "DO2"),
                      "RewardValve-Centre": ("BehaviorBoard-Main", "DOPort0")}


def test_reward_valves_on_two_boards():
    # Each valve fires through its own board's TriggerCalibratedPulse.
    rig = copy.deepcopy(RIG)
    main = rig["behaviorBoard"]["main"]
    second = copy.deepcopy(main)
    del main["wiring"]["DO2"]
    second.update(portName="COM9", wiring={"DO2": {"device": "RewardValve", "name": "right"}})
    rig["behaviorBoard"]["second"] = second
    model = LabRig.model_validate(rig)
    assert model.reward_valves() == {"RewardValve-Left": ("BehaviorBoard-Main", "DO1"), "RewardValve-Right": ("BehaviorBoard-Second", "DO2")}
    second["wiring"]["DO2"]["name"] = "left"
    with pytest.raises(ValidationError, match="rig.yml's wiring has more than one RewardValve named left, and each valve's name is its own"):
        LabRig.model_validate(rig)


def test_camera_exposure_and_gain_carry_their_units():
    rig = copy.deepcopy(RIG)
    rig["camera"]["face"].update(exposureUs=19000, gainDb=0)
    face = LabRig.model_validate(rig).camera["face"].root
    assert (face.exposure_us, face.gain_db) == (19000, 0)


def test_the_photodiode_is_a_board_s_digital_input():
    rig = rig_with(DIPort0={"device": "Photodiode"}, DO1={"device": "RewardValve", "name": "left"},
                   DO2={"device": "RewardValve", "name": "right"}, DO3={"device": "ZapitTrigger"})
    assert LabRig.model_validate(rig).photodiode_lines() == {"BehaviorBoard-Main": "DIPort0"}
    assert LabRig.model_validate(RIG).photodiode_lines() == {}
    for line in ("DO2", "DIPort1"):
        wrong = copy.deepcopy(rig)
        wrong["behaviorBoard"]["main"]["wiring"][line] = {"device": "Photodiode"}
        with pytest.raises(ValidationError, match="wiring has a Photodiode on") as refused:
            LabRig.model_validate(wrong)
        assert "`DIPort0: { device: Photodiode }`" in str(refused.value)


def test_zapit_with_its_ni_device_needs_its_trigger_line():
    rig = copy.deepcopy(RIG)
    b2 = yaml.safe_load((Path(__file__).parents[2] / "fixtures" / "rig-yml" / "B2-both.yml").read_text(encoding="utf-8"))
    rig["zapit"], rig["camera"]["zapit"] = b2["zapit"], b2["camera"]["zapit"]
    LabRig.model_validate(rig)
    rig["behaviorBoard"]["main"]["wiring"] = {**CAMERA_LINE, "DO1": {"device": "RewardValve", "name": "left"}}
    with pytest.raises(ValidationError, match="rig.yml has zapit, so a board's wiring needs its ZapitTrigger line") as refused:
        LabRig.model_validate(rig)
    assert "`DO3: { device: ZapitTrigger }`" in str(refused.value)
    # Rule 9: the camera before the NI card needs no ZapitTrigger line.
    rig["zapit"] = {"camera": "Camera-Zapit"}
    zapit = LabRig.model_validate(rig).zapit
    assert zapit is not None and not zapit.has_daq


def test_one_zapit_trigger_per_rig():
    rig = copy.deepcopy(RIG)
    rig["behaviorBoard"]["second"] = copy.deepcopy(rig["behaviorBoard"]["main"])
    with pytest.raises(ValidationError, match="behaviorBoard main and second each wire a ZapitTrigger"):
        LabRig.model_validate(rig)


@pytest.mark.parametrize(
    "wiring, message, example",
    [
        ({"DO1": {"device": "RewardValve", "name": "left"}, "DO2": {"device": "RewardValve", "name": "left"},
          "DO3": {"device": "ZapitTrigger"}}, "more than one RewardValve named left", "`name: left` and `name: right`"),
        ({"DO1": {"device": "RewardValve", "side": "left"}, "DO2": {"device": "RewardValve", "name": "right"},
          "DO3": {"device": "ZapitTrigger"}}, "DO1 has no name", "`DO1: { device: RewardValve, name: left }` (RewardValve-Left); a valve's side is not its name"),
        ({"DI3": {"device": "RewardValve", "name": "left"}, "DO2": {"device": "RewardValve", "name": "right"},
          "DO3": {"device": "ZapitTrigger"}}, "RewardValve on DI3, a line the board cannot pulse", "DO0, DO1, DO2, DO3, DOPort0, DOPort1, DOPort2"),
        ({"DO1": {"device": "RewardValve", "name": "left"}, "DO2": {"device": "RewardValve", "name": "right"},
          "DO3": {"device": "ZapitTrigger"}, "DO0": {"device": "ZapitTrigger"}}, "has 2 ZapitTriggers",
         "`DO3: { device: ZapitTrigger }`"),
        ({"DO1": {"device": "RewardValve", "name": "left"}, "DO3": {"device": "RewardValve", "name": "right"},
          "DO2": {"device": "ZapitTrigger"}}, "RewardValve DO3 needs a CalibratedPulse",
         "`DO3: { discriminatorType: CalibratedPulse, artefact: calibration/RewardValve-Right.json }`"),
    ],
)
def test_wiring_refused(wiring, message, example):
    with pytest.raises(ValidationError, match=message) as refused:
        LabRig.model_validate(rig_with(**wiring))
    assert "(lab rig model, open_rigs.rigs.lab_rig)" in str(refused.value)
    assert example in str(refused.value)


@pytest.mark.parametrize("pulsed, added", [("DO1, DO2", "DO1, DO2, DO3"), ("None", "DO3")])
def test_zapit_line_pulsed(pulsed, added):
    # The board ends a pulse-enabled line after its PulseDOx width, so a workflow that dies leaves the Zapit line on no longer.
    rig = copy.deepcopy(RIG)
    rig["behaviorBoard"]["main"]["pulseController"]["outputPulseEnable"] = pulsed
    with pytest.raises(ValidationError, match="ZapitTrigger DO3 is not in pulseController.outputPulseEnable") as refused:
        LabRig.model_validate(rig)
    assert "(lab rig model, open_rigs.rigs.lab_rig)" in str(refused.value)
    assert f'`outputPulseEnable: "{added}"`' in str(refused.value)


@pytest.mark.parametrize("output", [{"discriminatorType": "FixedPulse", "pulseWidthMs": 10000},
                                    {"discriminatorType": "CalibratedPulse", "artefact": "calibration/Zapit.json"}])
def test_zapit_line_is_a_task_pulse(output):
    # Its width is the task's, written at Go (open_rigs.rigs.opto trigger_pulse_width_ms), never rig.yml's.
    rig = copy.deepcopy(RIG)
    rig["behaviorBoard"]["main"]["pulseController"]["outputs"]["DO3"] = output
    with pytest.raises(ValidationError, match="ZapitTrigger DO3 needs a TaskPulse") as refused:
        LabRig.model_validate(rig)
    assert "`DO3: { discriminatorType: TaskPulse }`" in str(refused.value)


def test_a_rig_without_zapit_needs_no_zapit_line():
    # A rig with no Zapit drops the zapit block and the line; the DO3 entry stays, unpulsed.
    rig = copy.deepcopy(RIG)
    del rig["zapit"]
    main = rig["behaviorBoard"]["main"]
    del main["wiring"]["DO3"]
    main["pulseController"]["outputPulseEnable"] = "DO1, DO2"
    main["pulseController"]["outputs"]["DO3"] = {"discriminatorType": "FixedPulse", "pulseWidthMs": 0}
    LabRig.model_validate(rig)


def test_penalty_sound_channel_required():
    rig = copy.deepcopy(RIG)
    del rig["speakerArray"]["penaltySoundChannel"]
    with pytest.raises(ValidationError, match="penaltySoundChannel"):
        LabRig.model_validate(rig)


def test_every_speaker_needs_a_filter():
    rig = copy.deepcopy(RIG)
    rig["speakerArray"]["speakers"]["left"] = {"position": {"azimuth": -90, "elevation": 15}, "channel": 0}
    with pytest.raises(ValidationError, match=r"speaker left has no filter.*calibration/Speaker-Left.json"):
        LabRig.model_validate(rig)


def test_speaker_channels_are_refused_as_the_workflow_refuses_them_at_start():
    # OpenRigs.Audio SpeakerSet.Load stopped the workflow at Start; the model said nothing.
    rig = copy.deepcopy(RIG)
    array = rig["speakerArray"]
    array["device"]["channelCount"] = 4
    array["speakers"]["left"] = {"position": {"azimuth": -90, "elevation": 15}, "channel": 2, "filter": "calibration/Speaker-Left.json"}
    array["speakers"]["right"] = {"position": {"azimuth": 90, "elevation": 15}, "channel": 4, "filter": "calibration/Speaker-Right.json"}
    array["syncChannel"] = 4
    array["penaltySoundChannel"] = 3
    with pytest.raises(ValidationError) as refused:
        LabRig.model_validate(rig)
    assert ("speaker 'right' channel 4 is not one of the audio device's 4 channels (0 to 3); speakers centre, left share channel 2: "
            "each speaker needs its own; syncChannel 4 is not one of the audio device's 4 channels (0 to 3); syncChannel 4 has speaker "
            "right on it: the sync copy needs a channel of its own; penaltySoundChannel 3 has no speaker on it") in str(refused.value)


def test_the_sync_channel_has_no_speaker_on_it():
    # OpenRigs.Audio SpeakerSet.AddSyncCopy stopped the workflow at the first stimulus.
    rig = copy.deepcopy(RIG)
    rig["speakerArray"]["syncChannel"] = rig["speakerArray"]["speakers"]["centre"]["channel"]
    with pytest.raises(ValidationError, match="has speaker centre on it: the sync copy needs a channel of its own"):
        LabRig.model_validate(rig)


def test_video_encoder_optional():
    assert LabRig.model_validate(RIG).video_encoder is None
    assert LabRig.model_validate({**RIG, "videoEncoder": {"codec": "h264_nvenc"}}).video_encoder.codec == "h264_nvenc"
    with pytest.raises(ValidationError, match="ffmpeg"):
        LabRig.model_validate({**RIG, "videoEncoder": {"codec": "h264_nvenc", "ffmpeg": "x"}})


def test_the_microphones_are_optional_named_and_their_names_full_or_cut():
    assert LabRig.model_validate(RIG).microphone == {}

    def mic(**settings):
        return LabRig.model_validate({**RIG, "microphone": {"ultraMic": {"deviceName": "Mic", **settings}}}).microphone["ultraMic"]

    microphone = mic(deviceName="Microphone (UltraMic 192K 16 bi")
    assert (microphone.sample_rate, microphone.buffer_length_ms) == (192000, 100)
    # Windows' full name, as MicrophoneCapture finds it too.
    assert mic(deviceName="Microphone (UltraMic 192K 16 bit r4)").device_name == "Microphone (UltraMic 192K 16 bit r4)"
    with pytest.raises(ValidationError, match="sampleRate"):
        mic(sampleRate=0)
    # Above 192 kHz a 3 h WAV (LogAudio's ChunkSize) would pass the 4 GB a WAV can hold.
    with pytest.raises(ValidationError, match="sampleRate"):
        mic(sampleRate=250000)
    with pytest.raises(ValidationError, match="deviceName"):
        LabRig.model_validate({**RIG, "microphone": {"ultraMic": {"sampleRate": 192000}}})
    with pytest.raises(ValidationError, match="microphone.ultraMic.channels"):
        mic(channels=2)


def test_the_microphone_piece_opens_each_buffer_at_rig_yml_s_length():
    # MicrophoneCapture's own BufferLength is only its default: the piece maps rig.yml's settings onto it, so a buffer, and
    # a row of the CSV, is bufferLengthMs (100 ms, 19200 samples at 192 kHz), not the node's default.
    text = (Path(__file__).parents[2] / "src/OpenRigs.Devices/Microphone.bonsai").read_text(encoding="utf-8-sig")
    capture = text[text.index("<Name>Capture</Name>"):]
    capture = capture[:capture.index("</Workflow>")]
    for mapping in ('Name="DeviceName" Selector="Settings.DeviceName"', 'Name="SampleRate" Selector="Settings.SampleRate"',
                    'Name="BufferLength" Selector="Settings.BufferLengthMs"'):
        assert mapping in capture
    assert 'xsi:type="dev:MicrophoneCapture"' in capture


def test_a_microphone_given_directly_is_refused_naming_the_named_form():
    # The flat form, one unnamed microphone, as rig.yml had it before Microphone-UltraMic.
    with pytest.raises(ValidationError, match=r"each microphone is now named, as a camera is .* `microphone: \{ ultraMic: \{ deviceName:"):
        LabRig.model_validate({**RIG, "microphone": {"deviceName": "Microphone (UltraMic 192K 16 bi", "sampleRate": 192000}})


def test_the_lab_rig_template_validates_and_fits_the_committed_schema():
    # Every lab workflow's rig.yml starts from this file and is read by OpenRigs.Devices.Rigs, generated
    # from schemas/lab_rig.json: regenerate both with `uv run regenerate-lab-rig`.
    import json
    from importlib import resources


    from open_rigs._generators.lab_rig import build_schema

    package = resources.files("open_rigs")
    text = (package / "rigs" / "rig-template.yml").read_text(encoding="utf-8")
    rig = LabRig.model_validate(yaml.safe_load(text.replace("CHANGE-ME", "FILLED")))
    assert rig.behavior_board["main"].wiring.do3.device == "ZapitTrigger"
    # projector.liveView stays commented out until every workflow's OpenRigs.Devices knows it; uncommented, it validates.
    assert "\n  # liveView: { rate: 10, width: 480 }\n" in text.replace("\r\n", "\n")
    uncommented = yaml.safe_load(text.replace("CHANGE-ME", "FILLED").replace("  # liveView:", "  liveView:"))
    assert LabRig.model_validate(uncommented).projector.live_view.width == 480
    committed = json.loads((package / "schemas" / "lab_rig.json").read_text(encoding="utf-8"))
    assert committed == json.loads(json.dumps(build_schema()))


def test_the_committed_schema_refuses_a_camera_entry_that_does_not_state_its_kind():
    # An editor or a jsonschema reader holds rig.yml to schemas/lab_rig.json: a camera entry with no discriminatorType
    # is refused there too, as every workflow refuses it at Start (M7).
    import json
    from importlib import resources

    import jsonschema

    schema = json.loads((resources.files("open_rigs") / "schemas" / "lab_rig.json").read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(schema)
    b2 = yaml.safe_load((Path(__file__).parents[2] / "fixtures" / "rig-yml" / "B2-both.yml").read_text(encoding="utf-8"))
    assert not list(validator.iter_errors(b2))
    for name in ("face", "zapit"):
        kindless = copy.deepcopy(b2)
        del kindless["camera"][name]["discriminatorType"]
        assert list(validator.iter_errors(kindless)), name


def test_the_template_s_zapit_camera_lines_parse_uncommented():
    # A Zapit rig uncomments the camera: zapit: entry and the zapit lines; the camera before the NI card is a valid rig.
    from importlib import resources

    from open_rigs.components.video import PylonCamera

    text = (resources.files("open_rigs") / "rigs" / "rig-template.yml").read_text(encoding="utf-8")
    lines = text.splitlines()
    start = lines.index("  # zapit:")
    for i in range(start, start + 5):
        lines[i] = "  " + lines[i][4:]
    start = lines.index("zapit:") + 1
    for i in range(start, start + 3):
        lines[i] = "  " + lines[i][4:]
    rig = LabRig.model_validate(yaml.safe_load("\n".join(lines).replace("CHANGE-ME", "FILLED")))
    camera = rig.camera["zapit"].root
    assert isinstance(camera, PylonCamera) and camera.pfs_path == "calibration/Zapit-Experiment.pfs"
    assert rig.zapit is not None and rig.zapit.camera == "Camera-Zapit" and not rig.zapit.has_daq


def test_settings_rig_keeps_the_flir_entries_and_gives_the_zapit_camera_no_flir_fields():
    # check-workflow writes Settings_Rig as the parsed model with its defaults: a FLIR entry as before this change.
    b2 = yaml.safe_load((Path(__file__).parents[2] / "fixtures" / "rig-yml" / "B2-both.yml").read_text(encoding="utf-8"))
    cameras = LabRig.model_validate(b2).model_dump(by_alias=True, mode="json")["camera"]
    assert cameras["face"] == {"exposureUs": 19000.0, "serialNumber": "25366326", "gainDb": 0.0, "binning": 1,
                               "discriminatorType": "SpinnakerCamera", "liveView": None, "pixelFormat": "Mono8"}
    assert cameras["zapit"] == {"serialNumber": "24876055", "pfsPath": "calibration/Zapit-Experiment.pfs",
                                "recordingWhiteCounts": 128.0, "discriminatorType": "PylonCamera"}


def test_the_mixer_boot_delay_is_in_seconds():
    defs = LabRig.model_json_schema(by_alias=True)["$defs"]
    assert "bootDelaySeconds" in defs["AudioDevice"]["properties"]


def test_the_reward_valve_lines_are_wiring_s():
    assert LabRig.model_validate(RIG).reward_valve_lines() == {"DO1", "DO2"}
    assert LabRig.model_validate(rig_with(DO2={"device": "RewardValve", "name": "right"}, DO3={"device": "ZapitTrigger"})).reward_valve_lines() == {"DO2"}


def test_the_preflight_kinds_are_one_list_the_c_sharp_holds_too():
    # The preflight's kinds are listed once, here, and the C# holds the same; each is a rig.yml key.
    import re

    from open_rigs.rigs.lab_rig import PREFLIGHT_DEVICE_KINDS, PREFLIGHT_SINGLE_SECTIONS

    source = (Path(__file__).parents[2] / "src" / "OpenRigs.Devices" / "Preflight" / "PreflightChecks.cs").read_text(encoding="utf-8")
    found = re.search(r"string\[\] AllKinds = \{([^}]*)\}", source)
    assert found and tuple(re.findall(r'"(\w+)"', found.group(1))) == PREFLIGHT_DEVICE_KINDS + PREFLIGHT_SINGLE_SECTIONS
    keys = {info.alias for info in LabRig.model_fields.values()}
    assert set(PREFLIGHT_DEVICE_KINDS + PREFLIGHT_SINGLE_SECTIONS) <= keys
