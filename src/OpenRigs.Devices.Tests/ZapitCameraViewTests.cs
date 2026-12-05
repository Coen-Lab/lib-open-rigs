using Bonsai;
using Bonsai.Expressions;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using System;
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reactive.Linq;
using System.Security;
using System.Threading;
using System.Xml;

namespace OpenRigs.Devices.Tests
{
    /// <summary>
    /// The Zapit camera alone (ZapitCameraView, decided 4 Dec 2026), run as a preflight has it (Pieces\ZapitCameraView.bonsai)
    /// with ScriptedZapitCamera in ZapitPylonCapture's place: frames on the recording's scale as Camera-Zapit.Data, nothing
    /// recorded, and a camera that stops said on ZapitCameraError while the workflow goes on.
    /// </summary>
    [TestClass]
    public class ZapitCameraViewTests
    {
        static readonly string Folder = Path.Combine(Path.GetDirectoryName(typeof(ZapitCameraViewTests).Assembly.Location), "Pieces");

        // rig.yml's Zapit camera entry and its zapit block.
        const string Zapit = "camera:\n  zapit:\n    discriminatorType: PylonCamera\n    serialNumber: \"1\"\n    pfsPath: Camera-Zapit.pfs\n    recordingWhiteCounts: 128\n" +
            "zapit:\n  device: Dev1\n  camera: Camera-Zapit\n  viewWhiteMargin: 2\n";

        // A free-running camera's .pfs, as ZapitFrameRate reads it: no board line names Camera-Zapit.
        const string Pfs = "ExposureAuto\tOff\r\nExposureTime\t10000.0\r\nAcquisitionFrameRateEnable\t1\r\nAcquisitionFrameRate\t20\r\n";

        [TestMethod]
        public void TheFramesAreOnTheRecordingsScaleAndNothingIsRecorded()
        {
            var run = Run(Zapit, null, kept => kept.OfType<OpenRigs.Zapit.ZapitShownFrame>().Any());
            Assert.IsNull(run.Error, run.Error?.ToString());
            var shown = run.Kept.OfType<OpenRigs.Zapit.ZapitShownFrame>().First();
            Assert.AreEqual(64, shown.Still[0, 0].Val0, "the still: 32 counts x 255 / 128, as the mp4 records it");
            Assert.AreEqual(32, shown.View[0, 0].Val0, "the view: 32 counts x 255 / (128 x rig.yml's margin 2)");
            Assert.AreEqual("1", run.Camera.Item1);
            Assert.AreEqual(Path.Combine(run.RigFolder, "Camera-Zapit.pfs"), run.Camera.Item2);
            Assert.AreEqual(128, run.Camera.Item3);
            Assert.IsFalse(run.Kept.OfType<string>().Any(), "no error said");
            Assert.AreEqual(0, run.DataEntries, "nothing written under rootPath");
            Assert.IsTrue(run.Kept.OfType<DeviceTick>().Any(t => t.Device == "Camera-Zapit"), "the preflight counts the camera's frames");
        }

        [TestMethod]
        public void ACameraThatCannotOpenIsSaidAndTheWorkflowGoesOn()
        {
            var held = OpenRigs.Zapit.ZapitCameraRefusal.Open("1", new Exception("The device is controlled by another application")).Message;
            var run = Run(Zapit, held, kept => kept.OfType<string>().Any());
            CollectionAssert.AreEqual(new[] { held }, run.Kept.ToArray());
            Assert.IsNull(run.Error, run.Error?.ToString());
        }

        [TestMethod]
        public void AMissingPfsIsSaidBeforeTheCameraIsAskedAndTheWorkflowGoesOn()
        {
            var run = Run(Zapit.Replace("Camera-Zapit.pfs", "Missing.pfs"), null, kept => kept.OfType<string>().Any());
            StringAssert.Contains((string)run.Kept.Single(), "camera.zapit.pfsPath");
            Assert.IsNull(run.Camera, "the camera was not asked to open");
            Assert.IsNull(run.Error, run.Error?.ToString());
        }

        // The camera before the NI card (rule 9): the preflight opens and counts it.
        [TestMethod]
        public void TheCameraOpensWithoutZapitDevice()
        {
            var run = Run(Zapit.Replace("  device: Dev1\n", ""), null, kept => kept.OfType<DeviceTick>().Any());
            Assert.IsNull(run.Error, run.Error?.ToString());
            Assert.AreEqual("1", run.Camera.Item1);
            Assert.IsTrue(run.Kept.OfType<OpenRigs.Zapit.ZapitShownFrame>().Any());
        }

        [TestMethod]
        public void NoZapitCameraOpensNothing()
        {
            var run = Run("", null, kept => false);
            Assert.IsNull(run.Error, run.Error?.ToString());
            Assert.IsNull(run.Camera, "the camera was not asked to open");
            Assert.AreEqual(0, run.Kept.Count);
        }

        // With no Zapit camera the view's tap ends at once; another device's ticks, starting after it, still reach DeviceTicks
        // (4 Dec 2026: the tap's end closed DeviceTicks and every device in the preflight read as silent).
        [TestMethod]
        public void NoZapitCameraLeavesDeviceTicksOpenForTheOtherDevices()
        {
            var run = Run("", null, kept => kept.OfType<DeviceTick>().Any(), workflow =>
            {
                var timer = workflow.Add(new CombinatorBuilder { Combinator = new Bonsai.Reactive.Timer { DueTime = TimeSpan.FromSeconds(0.5), Period = TimeSpan.FromSeconds(0.1) } });
                var tap = workflow.Add(new CombinatorBuilder { Combinator = new PreflightTap { Device = "BehaviorBoard-Main" } });
                workflow.AddEdge(timer, tap, new ExpressionBuilderArgument(0));
                workflow.AddEdge(tap, workflow.Add(new MulticastSubject { Name = "DeviceTicks" }), new ExpressionBuilderArgument(0));
            });
            Assert.IsNull(run.Error, run.Error?.ToString());
            Assert.IsNull(run.Camera, "the camera was not asked to open");
            Assert.IsTrue(run.Kept.OfType<DeviceTick>().Any(t => t.Device == "BehaviorBoard-Main"), "the board's ticks never reached DeviceTicks");
        }

        // zapit.camera with no camera: zapit: entry is said and the workflow goes on.
        [TestMethod]
        public void AMissingEntryIsSaidAndTheWorkflowGoesOn()
        {
            var run = Run(Zapit.Substring(Zapit.IndexOf("zapit:\n  device", StringComparison.Ordinal)), null, kept => kept.OfType<string>().Any());
            StringAssert.Contains(run.Kept.OfType<string>().First(), "rig.yml has no camera named 'zapit', which this workflow records as Camera-Zapit");
            Assert.IsNull(run.Camera, "the camera was not asked to open");
            Assert.IsNull(run.Error, run.Error?.ToString());
        }

        // A camera entry of the other kind is said (M3) and the workflow goes on.
        [TestMethod]
        public void ASpinnakerEntryIsSaidAndTheWorkflowGoesOn()
        {
            var run = Run(Zapit.Replace("discriminatorType: PylonCamera", "discriminatorType: SpinnakerCamera").Replace("    pfsPath: Camera-Zapit.pfs\n    recordingWhiteCounts: 128\n", "    exposureUs: 10000\n"),
                null, kept => kept.OfType<string>().Any());
            StringAssert.Contains(run.Kept.OfType<string>().First(), "camera: zapit: is a SpinnakerCamera");
            Assert.IsNull(run.Camera, "the camera was not asked to open");
            Assert.IsNull(run.Error, run.Error?.ToString());
        }

        // Nothing records: the include's Optogenetics, which ZapitCamera's recording waits for, is false.
        [TestMethod]
        public void OptogeneticsIsFalse()
        {
            var view = ZapitLiveViewTests.Included(Load(Path.GetTempPath()).Workflow, "OpenRigs.Opto.ZapitBonsai:ZapitCameraView.bonsai").Workflow;
            var flag = view.Single(n => ExpressionBuilder.Unwrap(n.Value) is Bonsai.Reactive.AsyncSubject s && s.Name == "Optogenetics");
            var source = view.Single(n => n.Successors.Any(s => s.Target.Successors.Any(t => t.Target == flag)));
            Assert.IsFalse(((BooleanProperty)((CombinatorBuilder)ExpressionBuilder.Unwrap(source.Value)).Combinator).Value);
        }

        // StreamDevices after the include streams the camera's View, as it does a task's Camera-Zapit.Data (built, not run).
        [TestMethod]
        public void TheLiveViewStreamsTheView()
        {
            var builder = Prepared(Zapit, null, out var root);
            try
            {
                builder.Workflow.Add(new OpenRigs.LiveView.StreamDevices { Name = "LiveView" });
                builder.Workflow.Build();
                var liveView = builder.Workflow.Select(n => ExpressionBuilder.Unwrap(n.Value)).OfType<OpenRigs.LiveView.StreamDevices>().Single();
                var streams = liveView.Workflow.Select(n => ExpressionBuilder.Unwrap(n.Value)).OfType<GroupWorkflowBuilder>().Single()
                    .Workflow.Select(n => ExpressionBuilder.Unwrap(n.Value)).OfType<GroupWorkflowBuilder>().Single(g => g.Name == "Camera-Zapit.video");
                Assert.AreEqual("View", streams.Workflow.Select(n => ExpressionBuilder.Unwrap(n.Value)).OfType<MemberSelectorBuilder>().Select(m => m.Selector).First());
            }
            finally
            {
                try { Directory.Delete(root, true); } catch (IOException) { }
            }
        }

        sealed class Result
        {
            public Exception Error;
            public ConcurrentQueue<object> Kept;
            public Tuple<string, string, double> Camera;
            public string RigFolder;
            public int DataEntries;
        }

        static WorkflowBuilder Load(string root)
        {
            var xml = File.ReadAllText(Path.Combine(Folder, "ZapitCameraView.bonsai")).Replace("CONFIG_ROOT", SecurityElement.Escape(root));
            using (var reader = XmlReader.Create(new StringReader(xml))) return (WorkflowBuilder)WorkflowBuilder.Serializer.Deserialize(reader);
        }

        // The piece under a new root holding <machine>\rig.yml with this zapit block and the .pfs, the camera ScriptedZapitCamera.
        static WorkflowBuilder Prepared(string zapit, string cameraError, out string root)
        {
            root = Path.Combine(Path.GetTempPath(), "ZapitCameraViewTests", Guid.NewGuid().ToString("N"));
            var rigFolder = Path.Combine(root, Environment.MachineName);
            Directory.CreateDirectory(rigFolder);
            Directory.CreateDirectory(Path.Combine(root, "data"));
            File.WriteAllText(Path.Combine(rigFolder, "rig.yml"), "rootPath: " + Path.Combine(root, "data") + "\nrigId: D1\nbehaviorBoard:\n  main:\n    portName: COM97\n" + zapit);
            File.WriteAllText(Path.Combine(rigFolder, "Camera-Zapit.pfs"), Pfs);
            var builder = Load(root);
            var view = ZapitLiveViewTests.Included(builder.Workflow, "OpenRigs.Opto.ZapitBonsai:ZapitCameraView.bonsai").Workflow;
            var camera = ZapitLiveViewTests.Included(view, "OpenRigs.Opto.ZapitBonsai:ZapitCamera.bonsai").Workflow;
            ZapitLiveViewTests.Nested(camera).Select(n => n.Value).OfType<CombinatorBuilder>()
                .Single(c => c.Combinator.GetType().FullName == "OpenRigs.Zapit.ZapitPylonCapture").Combinator = new ScriptedZapitCamera { Error = cameraError };
            return builder;
        }

        // Runs the piece, with extend's nodes added, on a rig.yml with this zapit block until done holds of what was kept (5 s at most), then 0.5 s more,
        // so an error after it is seen; the camera fails with cameraError, or sends a 2 x 2 Mono12 frame of 32 counts every 50 ms.
        static Result Run(string zapit, string cameraError, Func<ConcurrentQueue<object>, bool> done, Action<ExpressionBuilderGraph> extend = null)
        {
            var builder = Prepared(zapit, cameraError, out var root);
            extend?.Invoke(builder.Workflow);
            var data = Path.Combine(root, "data");
            var result = new Result { Kept = KeptValues.Kept = new ConcurrentQueue<object>(), RigFolder = Path.Combine(root, Environment.MachineName) };
            ScriptedZapitCamera.Asked = null;
            var subscription = builder.Workflow.BuildObservable().Subscribe(_ => { }, e => result.Error = e);
            try
            {
                for (var waited = Stopwatch.StartNew(); waited.Elapsed < TimeSpan.FromSeconds(5) && result.Error == null && !done(result.Kept); Thread.Sleep(50)) { }
                Thread.Sleep(500);
                result.Camera = ScriptedZapitCamera.Asked;
                result.DataEntries = Directory.GetFileSystemEntries(data).Length;
                return result;
            }
            finally
            {
                subscription.Dispose();
                try { Directory.Delete(root, true); } catch (IOException) { }
            }
        }
    }

    /// <summary>
    /// ZapitPylonCapture's place in ZapitCamera, opening no camera: once its second input (serial, resolved .pfs, recording
    /// white) comes, it fails with Error, or sends a 2 x 2 Mono12 frame of 32 counts every 50 ms, made by the camera's own per-frame code
    /// (ZapitFrameDepth.Frame).
    /// </summary>
    public class ScriptedZapitCamera : Source<OpenRigs.Zapit.ZapitFrame>
    {
        /// <summary>The camera's second input, when it came; null before.</summary>
        public static Tuple<string, string, double> Asked;

        /// <summary>The message the camera fails with; null to send its frame.</summary>
        public string Error { get; set; }

        /// <summary>The frame, or the failure, once the camera's settings have come.</summary>
        /// <param name="settings">Camera-Zapit.Settings.</param>
        /// <param name="camera">rig.yml's camera: zapit: serialNumber, resolved pfsPath and recordingWhiteCounts.</param>
        /// <returns>The camera's frames.</returns>
        public IObservable<OpenRigs.Zapit.ZapitFrame> Generate(IObservable<OpenRigs.Zapit.ZapitCameraSettings> settings, IObservable<Tuple<string, string, double>> camera)
        {
            return camera.Take(1).SelectMany(values =>
            {
                Asked = values;
                if (Error != null) return Observable.Throw<OpenRigs.Zapit.ZapitFrame>(new InvalidOperationException(Error));
                var image = new OpenCV.Net.IplImage(new OpenCV.Net.Size(2, 2), OpenCV.Net.IplDepth.U16, 1);
                image.Set(OpenCV.Net.Scalar.All(32));
                var frame = OpenRigs.Zapit.ZapitFrameDepth.Frame(image, false, new OpenRigs.Zapit.ZapitCropState(), new OpenRigs.Zapit.ZapitCropState(), values.Item3, 1, 0);
                return Observable.Interval(TimeSpan.FromMilliseconds(50)).Select(_ => frame);
            });
        }

        /// <summary>No frames: the camera takes its settings as its second input.</summary>
        /// <returns>A sequence that never produces a frame.</returns>
        public override IObservable<OpenRigs.Zapit.ZapitFrame> Generate()
        {
            return Observable.Never<OpenRigs.Zapit.ZapitFrame>();
        }
    }

    /// <summary>Keeps every value that reaches it, in order, for the test to read.</summary>
    [Combinator]
    [WorkflowElementCategory(ElementCategory.Sink)]
    public class KeptValues
    {
        /// <summary>Every value kept since the test set it.</summary>
        public static ConcurrentQueue<object> Kept = new ConcurrentQueue<object>();

        /// <summary>Each value, kept.</summary>
        /// <param name="source">The values.</param>
        /// <returns>The values, unchanged.</returns>
        public IObservable<TSource> Process<TSource>(IObservable<TSource> source)
        {
            return source.Do(value => Kept.Enqueue(value));
        }
    }
}
