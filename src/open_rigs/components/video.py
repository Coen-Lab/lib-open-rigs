"""The lab's cameras and the machine's video encoder."""
from typing import Annotated, Any, Literal, Optional, Union

from pydantic import Field, RootModel, field_validator
from swc.aeon.schema import BaseSchema

from open_rigs.components.live_view import LiveView
from open_rigs.core.artefacts import ArtefactPath
from open_rigs.core.base import DiscriminatorTypeMixin
from open_rigs.video import SpinnakerCamera as _SpinnakerCamera

# A camera entry's kinds (its discriminatorType), and the Zapit camera's entry and device name.
SPINNAKER_CAMERA = "SpinnakerCamera"
PYLON_CAMERA = "PylonCamera"
ZAPIT_CAMERA_INSTANCE = "zapit"
ZAPIT_CAMERA = "Camera-Zapit"
# An unquoted serial is a YAML number, which the C# reader takes as text and this model and ZapitRig refuse.
SERIAL_IS_A_NUMBER = 'serialNumber {0} is a number: quote it, as serialNumber: "{0}"'


class SpinnakerCamera(_SpinnakerCamera):
    __doc__ = _SpinnakerCamera.__doc__
    live_view: Optional[LiveView] = Field(default=None, description="Live view settings for this camera (OpenRigs.LiveView).")
    # Only formats the cameras' logger writes: LogVideoFfmpeg's FfmpegVideoWriter takes 8-bit frames alone.
    pixel_format: Optional[Literal["Mono8"]] = Field(
        default=None,
        description="The pixel format the camera sends, a Spinnaker PixelFormat name the video logger can write: Mono8. Set each time the camera opens; left out, the camera keeps the format stored on it, as upstream's operator does. The lab's rig.yml files state it.",
    )


class PylonCamera(DiscriminatorTypeMixin, BaseSchema):
    """The Zapit camera, a Basler opened with Bonsai.Pylon PylonCapture from its camera settings (.pfs) file: camera: zapit:,
    Camera-Zapit, which zapit.camera names. The .pfs says how it runs: with a TriggerMode On, at the board trigger whose
    wiring line names Camera-Zapit in targets; with every TriggerMode Off, at the .pfs's AcquisitionFrameRate, and no trigger
    line names it. Its video is recorded at that rate."""

    serial_number: str = Field(min_length=1, description="The Basler camera's serial number.")
    pfs_path: ArtefactPath = Field(
        examples=["calibration/Zapit-Experiment.pfs"],
        description="The camera settings the camera opens with (trigger mode, AcquisitionFrameRate, ROI, ExposureAuto), relative to rig.yml's folder, from the camera set-up calibration.",
    )
    recording_white_counts: float = Field(
        default=4095, allow_inf_nan=False, gt=0, le=65535,
        description="The Mono12 count the recorded video shows as 255, the same for every frame: 4095, the default, is the camera's whole range (counts x 255 / 4095).",
    )

    @field_validator("serial_number", mode="before")
    @classmethod
    def _serial_number_is_text(cls, value: Any) -> Any:
        # As ZapitRig and the C# PylonCameraEntry: a blank serial is refused, and a number is told to be quoted.
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            raise ValueError(SERIAL_IS_A_NUMBER.format(value))
        if isinstance(value, str) and not value.strip():
            raise ValueError("serialNumber is blank: write the Basler camera's serial number")
        return value


class RigCamera(
    RootModel[Annotated[Union[SpinnakerCamera, PylonCamera], Field(discriminator="discriminator_type")]]
):
    """A rig.yml camera entry, by its discriminatorType: a FLIR camera opened through Spinnaker, or the Zapit camera."""

    pass


class VideoEncoder(BaseSchema):
    """How this machine encodes its cameras' video: OpenRigs.Video's FfmpegVideoWriter (OpenRigs.Logging's LogVideoFfmpeg)
    reads it at Start. The encoder is the machine's, so it is one setting for every camera."""

    # A string with a pattern, not a Literal: a Literal becomes a C# enum, and the workflow's YAML
    # reader takes only the enum's C# names (H264Nvenc), never h264_nvenc. FfmpegVideoWriter checks it.
    codec: str = Field(
        default="libx264",
        pattern=r"^(libx264|h264_nvenc|h264_qsv)$",
        description="The FFmpeg H.264 encoder: h264_nvenc on an NVIDIA GPU, h264_qsv on Intel Quick Sync, libx264 (software, the default) on any machine with the cores for it.",
    )
    ffmpeg_path: Optional[str] = Field(
        default=None,
        description="The full path of ffmpeg.exe. Left out: the first ffmpeg.exe on PATH. The workflow stops at Start when neither is there.",
    )

    @field_validator("codec", mode="before")
    @classmethod
    def _null_codec_is_libx264(cls, value: object) -> object:
        # rig.yml's codec: null is libx264, as OpenRigs.Video's VideoEncoder.Read takes it.
        return "libx264" if value is None else value
