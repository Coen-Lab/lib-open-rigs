# Backlog

Changes considered and not made, with the reason, so they are not proposed again without a new one.

## Audit 2026-12-04 (/audit-rigs, full)

Changed (tests, `src\open_rigs` and docs only; no package source, so no package is changed since built):
- L1-M1: `AnnouncedStages_AllReachTheWatchdog` asserts that READY came after one of A, B or C and that nothing was named missing, not that C came last: headless Bonsai subscribes the three Timers' branches one at a time, so the order is not the workflow's to promise.
- L1-M2: Trials' piece tests that assert what arrives (`RunEffects`, `RunZapitDaq` with a `count`) wait for that many outputs up to 10 s, so a slow runner waits and a fast one returns at once; the two that assert something never comes (`ZapitDaqTrialsBackstopAfterStoppingSendsOnlyAHarmlessEarlyStop`, `ZapitDaqTrialsWithoutALaserSendsNoCommand`) keep the fixed 1.6 s.
- L2-M1: `AnEncoderFfmpegLacks_TheErrorQuotesFfmpeg` gives ffmpeg the product's deadline, `FfmpegVideoWriter.DefaultStopTimeout` (20 s), not 5 s, which ran out on a loaded runner before ffmpeg had started.
- L3-L1: `regenerate-lab-rig` marks `discriminatorType` required on both camera kinds in `schemas\lab_rig.json`, so an editor or a jsonschema reader refuses a kindless camera entry as every workflow does at Start (M7); the generated C# is unchanged (regenerated and compared). The schema is not in any .nupkg. `test_the_committed_schema_refuses_a_camera_entry_that_does_not_state_its_kind` holds it.
- L4-L1: the Python LabRig says M3 for a `camera: zapit:` entry of another kind and M4 for a PylonCamera under another name before pydantic picks a kind, so changing only the entry's word no longer gives "delete pfsPath"; two RULES rows hold it.
- L4-L3: a blank `serialNumber` on the Zapit camera is refused by LabRig as by ZapitRig and the C#, and an unquoted one is told to be quoted (`SERIAL_IS_A_NUMBER`) by both Python validators.
- L4-L2 (M1 only): M1 ends with its step, "add camera: zapit: { discriminatorType: PylonCamera, serialNumber, pfsPath }, or take zapit.camera out".
- L4-L4: building-blocks' Operators table has a row for `SpinnakerCameraEntry`, `PylonCameraEntry` and `CheckZapitCamera`.
- S5-L9: patches README's Devices row names `SpinnakerCameraEntry`, `PylonCameraEntry` and `PreflightTap`, the Zapit row `ZapitViewWhite`, `ZapitShownFrame`, `ZapitCameraErrors` and `ZapitFrameDepth`.
- S5-L5: the PackVideoMessage decline gives its true reason: the Zapit camera is Mono12, and ZapitViewWhite sends the live view 8-bit frames (checked in `ZapitViewWhite.cs`).

Open, each with its package's next build (a package source edit makes its .nupkg changed since built, which blocks the next release until it is rebuilt):
- L2-L2 (Vision): CopyDisplay's Description (`CopyDisplay.cs:21`) and Stop comment (`:198`) say a bad Rate or Width stops the workflow "at start"; since 527472a it is at the window's first frame. Fix: "Stops the workflow at the window's first frame on a Rate ..." in both. No data change.
- T2 (Opto.ZapitBonsai, Opto): `ConnectForTaskZapitDaq.bonsai:265` and `ConnectOptoForTask.bonsai:20` name the retired `lib_zapit` in LaserCeilingVolts' description. Fix: `open_rigs.zapit`; the workflow repos take it at their next repin. Docs only.
- T3 (Opto.ZapitBonsai): `ConnectForTaskZapitDaq.bonsai:23`, `:170` default `OptogeneticsSwitch` to the retired `TaskParameters.Optogenetics.Enabled`, and the descriptions at `:11` and `:301` say so. Fix: default `TaskParameters.Optogenetics.ZapitBonsai`, the two descriptions to match, held by the Opto include test. No data change.
- L4-L2's M8 (Devices): `SpinnakerCameraEntry.cs:31-32` names the fault but not the fix. Fix: add ": write discriminatorType: SpinnakerCamera for a FLIR camera; only camera: zapit: is a PylonCamera".
- L2-L1 (Devices tests, with the next Devices build): the HarpClockOff Events row's wiring in `HarpClockAgrees.bonsai` is never run by a test. Fix: an `InProcessWorkflow` piece test that includes it with a stand-in device, drifts after Go, and asserts one `HarpClockOff,BehaviorBoard-Main,<s>` row in Events and no `BehaviorBoard-Main` in ReadyStages after it.
- S5-I2 (Streaming): `src\OpenRigs.Streaming\README.md` repeats nine sentences of `docs\bonsai-operators\OpenRigs.Streaming\streaming.md`, but it is packed into the Streaming .nupkg. Fix: cut it to a pointer to streaming.md plus anything only it says.
- L2-M2's harness (tests): the projector window tests crash the test host at exit about one run in four (0xC000041D, after every assert passed). Fix: run the window tests in a child process, as `BonsaiWorkflowRunner` does for headless runs, and report its exit code in the assert. Whether Bonsai on a projector rig ever exits with that code needs a rig (deferred).

Decided:
- Q10 (S5-M6, with claude-tools): decided 5 Dec 2026, "lib-open-rigs' BACKLOG": this BACKLOG takes the lines of claude-tools' `lib-open-rigs-backlog.md` that are still true (the last three sections, one block, "Audit rounds 1 to 3" to "Deferred leads"), and the open item that sat in the rig app's BACKLOG (removing `ApplyBalancePort` and `BalancePort`); claude-tools deletes that file and reverses the retired row.

## Audit 2026-12-03 (/audit-rigs, full)

Changed:
- L2-M1: the live view tests' `AssertSeen` matches a message's header `stream` field, not its text, so the `liveview` report (which names every stream in `Streamed`) is no longer taken for the spectrum; `TheLiveviewReportIsNotTakenForAStreamItNames` holds it.
- L2-M2: `ZapitDaqTests.Harness.ErrorMessage` waits up to 5 s for the refusal, which the monitor thread may deliver, and `Error` is volatile.
- L1-M1: the two `LoggedRows` tests that count rows from the process's subject are `[DoNotParallelize]`.
- L2-L1: ZapitDaq's `Deliver` comment and the outbox line above say a command's events usually come inside its call, as the monitor may deliver them itself.
- L4-L1: MicrophoneCapture's summary says the device's channel count is reported on stderr, not checked (only the rate stops the workflow).
- T3: a reason comment on each of ZapitDaq's seven empty catches at exit.
- L3-L2: patches README's Core row names Core's balance operators (`ApplyBalancePort`, `ManualWeighingEvent`) for `ManualBalance`, which is the Devices include.
- S5-L8: patches README has rows for the Opto and Zapit packages.
- Repeats: the "Lab workflows differ" note is whole in Project Structure only, the five tutorials point to it; LogEvents' docs point to LogTrials' for the flush and publish paragraph.
- L4-H1 (decided 3 Dec 2026): after Go, a Harp device that falls off the rig's clock also writes a `HarpClockOff` row into the experiment's Events (`Detail` the device, `Value` its clock minus the rig's in seconds), once each time it falls out, as its stderr warning; no row for its return. Changes what a rig records; reaches rigs with the next Devices release.

Open:
- L4-L2 (changes data): MicrophoneCapture drops the last part-buffer and any queued blocks at Stop, in no record. Fix: on Dispose stop the stream (`StopStream`, not Abort), drain `blocks` and send the part-buffer as a shorter last buffer; a test of a `MicrophoneBuffers` flush. The WAV gains its tail.
- L4-L3: the trial loop's Stopping, and ZapitDaqTrials' zero at it, come only when a running piece declares a stop delay (`ControlServer` sends Stopping only for `StopDelaySeconds > 0`; only LickSpoutStage declares one). Fix: ZapitDaqTrials declares its own `StopDelaySeconds` (0.5 s), the Trials docs say Stopping needs one, and workflow_lint checks that a workflow using the stopping overload has a piece with a stop delay.
- L1-I2: `ControlState.FinishedAt` (`ControlServer.cs`) is read by `ControlExperiment` across threads with no lock or volatile. Fix: a `Locked` read, or a volatile backing flag, as `StopReason` has.
- S2-H1: an answered Stop after a workflow error was recorded `stopped`. Fixed in the rig's control agent alone: an answered stop wins only with the stopped mark in stderr or no error line. A `taken` field in OpenRigs.Control's stop reply is not needed for it; left as an option.
- L4-H1 (return row): no Events row is written when a Harp device comes back onto the rig's clock, so a second `HarpClockOff` row is the only sign it came back and fell out again. A return row needs a name of its own beside `HarpClockOff` (`HarpClockAgrees.cs`); like that row it changes what a rig records and reaches rigs with the next Devices release (decided 4 Dec 2026, backlogged).

Not changed, do not raise again without new information:
- L4-L4: `open_rigs.zapit` reading rig.yml with a plain `safe_load`: the launch check reads the whole rig.yml through `rig_yaml.load` first, which refuses a duplicate key and a leading zero.

## Audit 24 Nov 2026 (not recommended)

- The agent's Zapit backstop skips while another Bonsai runs: not changed, as a running Bonsai may own the NI lines and zeroing them under it would fight it.
- No backstop for a Zapit-Bonsai workflow that dies before Ready (the agent marks it Zapit-Bonsai only at Ready): not changed, as before Ready no command has driven the lines, and ZapitDaq zeroes them when it opens.

## Audit 28 Nov 2026, Zapit-Bonsai and live view (not recommended)

- Tightening Go's laser limit to the laser rounded up to whole cycles (a task's TrialDraw adds a whole scan cycle through ZapitDaqTrial.FreeAfterLaserSeconds, up to one cycle more than a trial plays): not done, as the limit errs safe and C# is the one rule; the rig app's Python matches it, held by the shared Data\zapit-laser-limit-vectors.json (ZapitLaserLimitVectorTests), so a change here changes that file in both repos.

- Catching device errors in IgnoreCompletion (or swallowing them): not done, as a failed camera or board must stop the experiment with its message, and in Bonsai the device's own branch errors first anyway.
- Replacing IgnoreCompletion with stock operators, or moving it into LiveViewPlan generation or the sink side: not done, as Bonsai.Reactive has no Never source and one node per template at the source is the minimum.
- Gating IgnoreCompletion to Camera-Zapit only, or wrapping Report, LoggedRows and StreamController: not done, as wrapping every device is the general rule and those sources never complete.
- Reporting ended devices in `liveview`: not done, as a frozen tile is enough for a rare case and a report adds surface.
- Changing PackVideoMessage for Mono16 frames: not done, as the Zapit camera's Mono12 frames reach the live view as 8 bit (ZapitViewWhite scales them to the recording's fixed white); revisit if a camera piece streams Mono12 itself.
- Changing the live view's resize from Area to Linear: not done, as it saves 1.4 ms at 5 frames/s and loses the anti-aliasing.
- Stretching the Zapit frame again in the rig app: not done, as the rig app's video code documents the flicker that caused.
- Gen2 garbage collection every two frames from the per-frame 8-bit and crop images: left, as it is the normal Bonsai pattern and memory stays bounded.
- A smoothed top for the percentile stretch, and a fixed floor for dark frames: left, as real skull scenes show no flicker (0.2% swing on the rig) and MinTop keeps a dim skull visible. The percentile stretch was replaced by a fixed scale on 1 Dec 2026 (recordingWhiteCounts times viewWhiteMargin), OpenRigs.Zapit's ZapitViewWhite, which ConnectForTaskZapitDaq and ZapitCameraView run since 4 Dec 2026: no task keeps a copy.

## The Zapit camera alone, 4 Dec 2026 (open)

- ZapitCameraView catches the camera's error twice by design: on ZapitCamera's own branch (ZapitCameraErrors, the message) and on Camera-Zapit.Frames' readers (OnErrorResumeNext), as Bonsai 2.9's PublishSubject passes its source's error to them. A second reader of Camera-Zapit.Frames in a workflow with ZapitCameraView must catch it too.
- Matching Mono8 truncation in the /16 grid scale: not done, as the offset is under half a count.
- Queuing crop requests so superseded ones are answered: not done, as the protocol has the agent send one at a time and resend on a timeout.
- Cropping with the camera's hardware ROI, or supporting packed Mono12p: not done, as ROI changes the stills' pixel frame (the pfs load breaks) and Mono12p is refused with a PixelFormat message.
- Rewording the crop and play grammar (`Ended 3 Ended`, the twice-echoed number in a malformed crop) or renaming the `Full Frame` stage: not done, as the agent parses it and two docs and the tests pin it.
- Dropping the Thread.Sleep(500) before the negative assert in ZapitSetupTests: left, as it can only false-pass.
- Another mW clamp, or a C# `CappedPowerMw` check, in ZapitPlay: not done, as ZapitDaq's per-sample volts check, LoadBank and Arm already bound the laser.
- Per-channel galvo or LED limits beyond NI's range: not done, as nothing needs them.
- Making ZapitPlay refusals errors: not done, as steps keep the setup experiment alive, which is right.
- Zeroing from inside ConditionPlay on a killed workflow: not done, as the app's backstop already zeroes the lines.
- A TakeUntil on LaserOff's Zero: not done, as it must stay open after Go.
- Refusing Trigger on in the workflow unless a play is armed, or having Go clear the line with nothing armed: not done, as the agent gates it and sends LaserOff before Go, and a high line with the AO at 0 V drives nothing.
- Making the Aim metric drop "Aiming" when a play's Arm zeroes the beam: not done, as the error is in the safe direction and Go zeroes anyway.
- Wrapping ZapitPylonCapture's observer (and ZapitSetupCapture's input OnError handlers) in Observer.Synchronize: not done, as the lock would create a new deadlock with the setup gate and the race is harmless today.
- An observer that throws from OnCompleted or OnError on the monitor thread, and a swallowed OnNext exception: not guarded, as that breaks the Rx contract and AutoDetach zeroes the lines.
- Removing the monitor's Deliver: not done, as its events would wait for the next command.
- Replacing ZapitDaq's outbox with ObserveOn(EventLoopScheduler), or waiting for events under ZapitDaq's gate again: not done, as a command's events usually come inside its call (the monitor, polling every 1 ms, may deliver them itself, so a caller waits for them) and the gate wait reopens the LaserOff-during-a-grid deadlock.
- An unbounded ZapitDaq Dispose join: not done, as it risks the deadlock at stop it was meant to cure, and the lines are zeroed before the join.
- Removing Python `plan_play`'s ceiling and cycles checks because C# repeats them: not done, as the app needs the shortened plan before it sends anything and C# stays the authority.
- Removing the second validator (pydantic schema plus `rig_config`): not done, as this repo already validates twice, once for the editor schema and once at runtime.
- Hardening Python for inputs YAML and the library never produce (integers over 308 digits, non-dict combinations, `.inf`, a corrupted sample file or bank index, a null request, unchecked channel strings): not done, as the schema or C# already refuses them.
- Culture-neutral C# refusal messages: not done, as the lab culture is en-GB.
- Splitting `ZapitCameraSettings` into a separate crop type: not done, as it needs a second subject and more wiring.
- A per-kind map for ZapitDaq refusal text (`cannot LoadBank while Play Condition is armed`): not done, as the generic text over `command.Kind` is enough.
- Renaming the Play metric's `Ended <n> Ended`, or the `Zapit-Main.*` commands: not done, as they are agent-only and renaming churns the protocol and tests.
- Retitling task.py's ` in the Task's Own Parameters` and ` in Stage <label>` to lower case: not done, as the rig app's regex matches that exact text.
- Renaming "in Stage Stage Two" and replacing "trial 0" in Descriptions: not done, as they match `zapit_open_ended_laser` and `SetupTrial = 0`.
- Removing the unreachable `Trial 1 cannot arm while trial 0 still plays.`: left, as it is a harmless guard and Go zeroes an armed play first.
- Showing crop refusals to the operator, or putting operator steps in these docs: not done, as the grammar is agent-only and the app owns the steps (they go stale against the UI).
- Changing sample.py's "second point": not done, as the library cannot know the UI's name and the meaning is clear.
- Making LiveView keep aspect for every camera tile: not done, as it changes every tile and the rig app's crop-aspect logic.
- Gating StreamDevices' Camera-Zapit plan on the task file: not done, as it cannot be known at build time and IgnoreCompletion covers it.
- Line-length tidy of the new files (task.py, play.py): not done, as E501 is not enabled and the hunks follow their files.
- Re-using package versions .10, .6, .24 or `-Force` on the packaging scripts, or packing past build-package: not done, as a reused version leaves stale NuGet caches with old contents.
- A Devices release for a description-only schema edit: kept, as the generated code must match the schema, so every rig takes the new Devices.
- Moving app main's lib pin on its own: not done, as `sample_from_clicks` needs `second_ap_mm`, so the pin moves only with the rig app's Zapit branch merge.
- Checking `local_packages` against the csproj versions in this repo's Python tests: not done, as the lab's release scripts check it on every shipping path.

## Audit 28 Nov 2026 evening, ending headless Bonsai (not recommended)

- Raising the teardown watchdog's 10 s or 60 s: not done, as the rig's stop to exit measured at most 4.7 s on a rig's runs (20 to 28 Nov) and 60 s is over twice ffmpeg's 26 s and the manifest's 25 s closes; only its message now says "slow or held up".
- Exiting with the intended code (TerminateProcess) when the watchdog's 3 s kill fires: not done, as Process.Kill's -1 only says the end was cut short, and the reason is already on stderr.
- Moving ZapitDaq's `Live.Remove` after Dispose's zeroing: not done, as a Dispose held on the experiment's gate is held by a command in an NI call, which the exit's zeroing could not get past either.
- Looser runner match for the watchdog (any `WorkflowRunner`): not done, as a false begin ends a healthy experiment and a missed one only delays the end.

## Re-audit 28 Nov 2026 night, ending headless Bonsai (not recommended)

- Sending a subscriber's exception to the workflow after Rx's `SafeObserver` has detached it: not done, as the detached observer forwards nothing; `ControlServer` now says so and its watchdog ends headless Bonsai after 10 s.
- Watching every live `ControlServer` in a process rather than the latest (two at once, on different ports): not done, as the latest one's watch, or its 60 s after a teardown done, already ends a process whose earlier server is held up, and one watch per live server would change which watch ends Bonsai, risking a healthy run ended.
- Bounding ZapitDaq's NI calls at exit with threads of their own: not done, as an NI call that never returns cannot be zeroed past, and the 3 s kill must stay; a device call that returns after the exit's 1 s gate wait now zeroes the lines again itself, and the exit waits 0.7 s more for the gate, once per exit (not again at the process's exit after the watchdog's BeforeExit), and zeroes them again under it (independent audit of #17, 29 Nov 2026).
- The 60 s message's wording ("held up by a thread that never ended", also printed for a slow close): not changed in this pass.

## Independent audit 29 Nov 2026, #17 (known limit)

- After Bonsai dies mid-trial the Zapit trigger line (DO3, with the masking light) stays high up to its rig.yml FixedPulse width (10 s in one rig's rig.yml, 29 Nov 2026); the laser and galvo lines are zeroed within a second by the agent. Dropping it sooner needs the agent to clear DO3 over the Behavior board's port once Bonsai has exited (in the rig app), or a per-trial pulse width written before each trigger in place of the fixed width.
- `ZapitDaq.Open()`'s guard (a Point past Handle's check writes nothing after the exit's zeros) is held by `APointPastHandlesCheckWritesNothingAfterTheExitsZeros`; the older test of that name is now `APointInFlightPastTheExitsWaitLeavesTheLinesAtZero`, which holds the end state after `ZeroIfExiting`.
- The shared laser-limit vectors grew from 205 to 261 (sample rates other than 100 kHz, per-condition laserToStimulus and response windows, a lead of 0 or below, a weight-0 laser over its own limit, every tail 0 at 50 kHz): Python and C# agreed on every one.

## Projector display in the live view, 4 Dec 2026 (open)

`ProjectorDisplay` publishes a small copy of what the projector shows on `Projector-Display.Data` (OpenRigs.Vision `CopyDisplay`, `rig.yml`'s `projector.liveView`), streamed as `Projector-Display.video`. Its OpenGL steps are tested in a hidden window on a known picture; nothing has run on a projector. A failure while copying is written once on stderr and ends the copies for the run, never the display; a `width` wider than the window is shrunk to it. `rig-template.yml` carries `liveView` commented out, as an older OpenRigs.Devices stops at Start on the key; the defaults apply without it.
- Run `ProjectorDisplayTests` and `CopyDisplayTests` on a desk with a display before the release.
- Uncomment `liveView` in `rig-template.yml` once every workflow runs an OpenRigs.Devices that knows it.
- Measure frame timing on one projector rig with the copy on and off before it goes to all rigs: the photodiode on the sync square, or the render loop's frame intervals, over a few minutes of a task each way, looking for frames dropped or late when a copy is taken, at 10 a second.
- Not measured either: whether the read into the pixel buffer returns at once on the projector rigs' NVIDIA drivers (some drivers wait on a read into a buffer object), and how long the halving blits take on the GPU at 1920 x 1080.
- `CopyDisplayTests.ProjectorDisplayPublishesACopy_OfRigYmlsWidth_NoWiderThanTheWindow` (the whole display on a 64 px window: a 32 px copy arriving for `width: 32`, a 64 px one for the 480 left out) and `ProjectorDisplayTests.ProjectorDisplayRendersFrames_WithMeshAndGamma` open a window, so they have not been run here.
- The copy is taken after BonVision's `Gamma` shader's queued draws (`CopyDisplay.ShaderName`), which relies on Bonsai.Shaders 2.9 dispatching each shader's queue in order once the frame's chain has run; a Bonsai.Shaders or BonVision upgrade must rerun the test above.

## Spouts out at the stop, 30 Nov 2026 (open)

`LickSpoutStage` declares a 2 s stop delay (`StopDelaySeconds`), five times the computed retract (1500 steps at 280 us on separate motors in parallel, about 0.4 s plus the firmware's ramp), and the workflow ends when it has passed. Follow-up: end the delay early on arrival, once each moving motor's `MotorStopped` has come for the retract, so a stop takes only as long as the spouts do. Needs a way for a piece to release the delay (Control) and the drivers' `MotorStopped` joined in the piece; measure the retract on a rig first.

## Sample registration margin, 26 Nov 2026 (open)

The real pair (`tests/zapit/data`, the two skull stills) registers on 33 to 36 ORB inliers on Windows and 32 on Linux CI, against `MIN_INLIERS` 30; its round trip is 19 um on Windows and 56 um on Linux (limit 25), with the same opencv lock. So a small change in the matched set moves the rigid fit by a few pixels, and `test_the_real_pair_registers_both_ways_and_the_round_trip_lands_within_25_um` is Windows-only until this is fixed. Candidates: more ORB features, or a subpixel refinement (ECC on the contrast-equalised stills) after the rigid refit. Either changes rig behaviour, so test it on a Zapit rig before merging, then drop the skip.

## Opto port, 26 Nov 2026 (open)

OpenRigs.Trials now names no opto system: `TrialLoop` runs any `IOptoSystem`, and each system is an adapter package (`OpenRigs.Opto.ZapitBonsai`) that depends on Trials and its own driver. Left for later, each with its reason:
- **Neutral `opto*` trial columns** (`optoSystem`, `optoCondition`, ..., `optoDetail`, a fixed block): deferred. The `laser*` columns, `TrialTimes.Laser*`, `LaserTiming` and the event names `Arm`, `Trigger`, `LaserCap`, `LaserOff`, `TriggerOff` keep their names until then, so no task's row, schema or workflow changed with the port.
- **Per-adapter test projects**: the Zapit adapter's tests (`TrialLoopZapitDaqTests`, `ZapitDaqTrialTests`, the Zapit pieces) still run in `OpenRigs.Trials.Tests`, which references the adapter (test only); `OpenRigs.Zapit` keeps `InternalsVisibleTo OpenRigs.Trials.Tests` for them.
- **Logging still forks by system** (`TaskLogs` vs the adapter's `TaskLogsZapitDaq`): a per-system log include passed to `TaskLogs` would end the fork.
- **Hidden dependencies older than the check** (`tests/test_package_dependencies.py` `KNOWN_HIDDEN`): Devices -> Audio, Vision, Control, Video; Logging -> Devices, Control, HarpDevices, Manifest, Video. Devices -> Vision and Logging -> Devices would be cycles if declared, so they need the include moved, not a reference. `PlayPenaltyFlash` (Vision) now declares Trials and Audio rather than taking plain values, which would change its include's inputs.
- **The lab task kit** (spouts, penalties, sounds, `ConditionedTrial`, `TrialOutcome`) is still in Trials, so Trials still depends on Devices and Audio; split it out when a second task family adopts the loop.

## Audit rounds 1 to 3, 16 Nov 2026 (not recommended)

- A held lick holding the trial start: not changed, decided 16 Nov 2026.
- Deleting the upstream includes and types no lab workflow uses (LogVideo, LogRawVideo, ScreenConfiguration, FrameFlip, Hobgoblin, WriteCalibrationArtefact, RandomInterval, SyncQuad, CreateRepository, CreateSoftwareEvent, ConvertByteArrayToString, CreateStepperMessage): not done, as they are kept for upstream merges; the lint refuses LogVideo and LogRawVideo in lab workflows instead (`RETIRED_LOGS`).
- Stopping the camera triggers (sending `StopCameras`): not done, as it needs firmware evidence first; no piece sends it.
- Renaming the PulseController and CameraTriggerController subjects: not done, as they are upstream files, unpatched.
- A runtime Kind check in RigDevice: not done, as the lint covers it.
- PulseCommands refusals on stderr: not changed, as they are adequate as they are.
- A build-time RigClock: not done, as it would blind the lint and the checks.
- Copier `template\`: kept, as it is upstream's and the tutorials depend on it.
- A share layout for `../shared/sounds`: not done, as nothing resolves rig-relative paths from the share's machines folder.

## Audit round 5, 17 Nov 2026 (not recommended)

- Wiring `side:` vs `name:`, the word Radial, SpoutsDefault and lickSpoutDefaultPosition, ul vs µl: settled or declined twice.
- LickStateLeft: not renamed, as tasks read the spout and it is the most-used subject.
- Upstream and SDK names (TriggeredSpinnaker ExposureTime and Gain, VideoDataFrame exposureTime, LicketySplit channel0, DIPort0 beside DI3, BehaviorBoard, hostnames): not changed, as they are not lab names.
- The hourly file suffix outside WorkflowData: not changed, as it is upstream's.

## Deferred leads, 16 Nov 2026 (open)

- A shared `SpeakerSet.AtLevel`: not urgent; when an arena needs it.
- The speaker check and test pattern moved into lib includes: arena work, and it needs hardware tests.
- Preflight taps generated from rig.yml (a `TapDevices` builder) instead of a hand list per rig kind (`DomeHardwareTaps`, `BBoxHardwareTaps`).
- Lint rules: the run-trials shape; every property a rig list externalises is carried on its target node (the Binning trap).
- A review of `harp_delays_off_the_clock` (`workflow_lint`); ClockFromBoard's SVG is stale (`docs\export-images.ps1` may launch Bonsai).
- Removing `ApplyBalancePort` and `BalancePort` (OpenRigs.Core `Calibration\ManualBalance.cs`, their tests, and the mentions in `ManualBalance.bonsai`, `docs\articles\calibration.md` and `patches\README.md`), unused since the lab's valve calibration went manual-only (decided 6 Nov 2026).
