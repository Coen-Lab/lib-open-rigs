using Bonsai;
using Bonsai.Expressions;
using Microsoft.VisualStudio.TestTools.UnitTesting;
using OpenCV.Net;
using OpenRigs.Vision;
using OpenTK;
using OpenTK.Graphics.OpenGL4;
using System;
using System.IO;
using System.Linq;
using System.Reactive.Linq;
using System.Threading;
using System.Xml;
using System.Xml.Linq;

namespace OpenRigs.Devices.Tests
{
    /// <summary>
    /// CopyDisplay: ProjectorDisplay's small copy of what the projector shows, for the live view (decided 4 Dec 2026: after
    /// the corrections, 10 a second at 480 pixels wide by default, view only). Its OpenGL steps run here in a hidden window
    /// on a framebuffer of a known picture, the window's own framebuffer standing in for the projector's.
    /// </summary>
    [TestClass]
    public class CopyDisplayTests
    {
        static readonly XNamespace Bonsai = "https://bonsai-rx.org/2018/workflow";
        static readonly XNamespace Xsi = "http://www.w3.org/2001/XMLSchema-instance";
        static readonly XNamespace Vision = "clr-namespace:OpenRigs.Vision;assembly=OpenRigs.Vision";

        // Halved while it stays at least the copy's width, each halving a 2 by 2 average, then to the copy's own size.
        [TestMethod]
        public void TheCopyIsHalvedDownToItsWidth_KeepingTheDisplaysShape()
        {
            string Steps(int w, int h, int width) => string.Join(" ", DisplayCopies.Steps(w, h, width).Select(s => s.Width + "x" + s.Height));
            Assert.AreEqual("960x540 480x270", Steps(1920, 1080, 480));
            Assert.AreEqual("640x400 480x300", Steps(1280, 800, 480));
            Assert.AreEqual("480x270", Steps(480, 270, 480), "a copy as wide as the display is one same-size step");
            Assert.AreEqual("960x540 480x270 240x135 200x112", Steps(1920, 1080, 200), "112.5 rounds to even");
            Assert.AreEqual("64x64", Steps(64, 64, 480), "a copy wider than the window is the window's, never enlarged");
            Assert.ThrowsException<ArgumentOutOfRangeException>(() => Steps(0, 1080, 480), "a window with no area is refused, not halved for ever");
        }

        [DataTestMethod]
        [DataRow(0.0, 480, "projector.liveView.rate")]
        [DataRow(61.0, 480, "projector.liveView.rate")]
        [DataRow(double.NaN, 480, "projector.liveView.rate")]
        [DataRow(2.0, 0, "projector.liveView.width")]
        [DataRow(2.0, 4097, "projector.liveView.width")]
        public void ARateOrWidthOutOfRangeIsRefused_NamingTheKey(double rate, int width, string key)
        {
            var error = Assert.ThrowsException<ArgumentOutOfRangeException>(() => new DisplayCopies(rate, width));
            StringAssert.Contains(error.Message, key);
        }

        // rig.yml's Rate and Width are mapped in after the workflow subscribes, so at subscription they are still the include's
        // 0 (4 Dec 2026: every start stopped on Rate 0). Subscribing with them at 0 and setting them before any frame does not
        // stop the workflow. No window opens, so no frame comes.
        [TestMethod]
        public void RateAndWidthAtZeroWhenSubscribed_AreNotReadUntilTheFirstFrame()
        {
            var copy = new CopyDisplay { ShaderName = "Gamma" };
            Exception error = null;
            using (copy.Process(Observable.Never<int>()).Subscribe(_ => { }, e => error = e))
            {
                copy.Rate = 10;
                copy.Width = 480;
                Assert.IsNull(error, "CopyDisplay read Rate and Width at subscription: " + error);
            }
        }

        // One copy is queued or in flight at a time, so a slow read never piles up copies.
        [TestMethod]
        public void OneCopyAtATime()
        {
            var copies = new DisplayCopies(60, 480);
            Assert.IsTrue(copies.Due(), "the first copy is due at once");
            Thread.Sleep(50);
            Assert.IsFalse(copies.Due(), "a second copy was due while the first was queued");
        }

        // A 1920 x 1080 picture, red in its top 240 rows, blue in its bottom 240 and between them one white column in four on
        // black: the copy is 480 x 270, red at the top and blue at the bottom (right way up, BGR), and the lines an even grey
        // of a quarter white, each halving averaging them, where one blit to 480 samples the black columns between and drops them.
        [TestMethod]
        public void TheCopyIsTheDisplayShrunk_RightWayUp_FineLinesGrey()
        {
            const int width = 1920, height = 1080, band = 240;
            using (var window = HiddenWindow())
            {
                var texture = GL.GenTexture();
                GL.BindTexture(TextureTarget.Texture2D, texture);
                var pixels = new byte[width * height * 4];   // BGRA, OpenGL's rows bottom up
                for (var row = 0; row < height; row++)
                {
                    var glRow = height - 1 - row;
                    for (var x = 0; x < width; x++)
                    {
                        var i = (glRow * width + x) * 4;
                        byte b, g, r;
                        if (row < band) { b = 0; g = 0; r = 255; }
                        else if (row >= height - band) { b = 255; g = 0; r = 0; }
                        else b = g = r = (byte)(x % 4 == 0 ? 255 : 0);
                        pixels[i] = b; pixels[i + 1] = g; pixels[i + 2] = r; pixels[i + 3] = 255;
                    }
                }
                GL.TexImage2D(TextureTarget.Texture2D, 0, PixelInternalFormat.Rgba8, width, height, 0, PixelFormat.Bgra, PixelType.UnsignedByte, pixels);
                var source = GL.GenFramebuffer();
                GL.BindFramebuffer(FramebufferTarget.Framebuffer, source);
                GL.FramebufferTexture2D(FramebufferTarget.Framebuffer, FramebufferAttachment.ColorAttachment0, TextureTarget.Texture2D, texture, 0);
                GL.BindFramebuffer(FramebufferTarget.Framebuffer, 0);

                var copies = new DisplayCopies(2, 480);
                Assert.IsNull(copies.Collect(), "a copy before any was taken");
                copies.Take(source, width, height);
                GL.Finish();
                IplImage image = null;
                for (var tries = 0; image == null && tries < 100; tries++) { image = copies.Collect(); if (image == null) Thread.Sleep(10); }
                Assert.IsNotNull(image, "the copy never landed");
                Assert.IsNull(copies.Collect(), "a copy was handed on twice");
                Assert.AreEqual(ErrorCode.NoError, GL.GetError());

                Assert.AreEqual(new OpenCV.Net.Size(480, 270), image.Size);
                Assert.AreEqual(IplDepth.U8, image.Depth);
                Assert.AreEqual(3, image.Channels);
                Assert.AreEqual(new Scalar(0, 0, 255, 0), image[30, 240], "red is at the top");
                Assert.AreEqual(new Scalar(255, 0, 0, 0), image[250, 240], "blue is at the bottom");
                var grey = CV.Avg(image.GetSubRect(new Rect(0, 70, 480, 130)));
                var spread = new double[3];
                for (var c = 0; c < 3; c++)
                {
                    using (var channel = new IplImage(new OpenCV.Net.Size(480, 130), IplDepth.U8, 1))
                    {
                        CV.Split(image.GetSubRect(new Rect(0, 70, 480, 130)), c == 0 ? channel : null, c == 1 ? channel : null, c == 2 ? channel : null, null);
                        double min, max;
                        CV.MinMaxLoc(channel, out min, out max);
                        spread[c] = max - min;
                    }
                }
                Assert.IsTrue(Math.Abs(grey.Val0 - 63.75) < 2 && Math.Abs(grey.Val1 - 63.75) < 2 && Math.Abs(grey.Val2 - 63.75) < 2, "the lines average " + grey);
                Assert.IsTrue(spread.All(s => s <= 2), "the lines are not an even grey: " + string.Join(", ", spread));

                copies.Dispose();
                Assert.AreEqual(ErrorCode.NoError, GL.GetError());
                GL.DeleteFramebuffer(source);
                GL.DeleteTexture(texture);
            }
        }

        // A copy that fails (here OpenGL refusing a framebuffer wider than any it allows) is said once on stderr, frees what it
        // made and takes no more; it never throws, and the window's bindings are put back, so the display and the workflow go on.
        [TestMethod]
        public void AFailedCopyIsSaidOnceOnStderr_AndEndsTheCopiesNotTheDisplay()
        {
            using (var window = HiddenWindow())
            {
                var written = new StringWriter();
                var console = Console.Error;
                Console.SetError(written);
                try
                {
                    var copies = new DisplayCopies(2, 480);
                    copies.Take(0, 1 << 20, 1);   // its first halving is 524288 pixels wide
                    while (GL.GetError() != ErrorCode.NoError) { }
                    Assert.IsNull(copies.Collect());
                    copies.Take(0, 64, 64);
                    Assert.IsNull(copies.Collect(), "a copy was taken after the failure");
                    copies.Dispose();
                }
                finally { Console.SetError(console); }
                var lines = written.ToString().Split(new[] { Environment.NewLine }, StringSplitOptions.RemoveEmptyEntries);
                Assert.AreEqual(1, lines.Length, written.ToString());
                StringAssert.StartsWith(lines[0], "CopyDisplay: the live view's copy of the display failed and is off for the rest of the run; the display goes on: OpenGL refused the copy's framebuffer");
                Assert.AreEqual(0, GL.GetInteger(GetPName.ReadFramebufferBinding));
                Assert.AreEqual(0, GL.GetInteger(GetPName.DrawFramebufferBinding));
                Assert.AreEqual(ErrorCode.NoError, GL.GetError());
            }
        }

        // ProjectorDisplay takes the copy after its gamma correction, the window's last draw, and publishes it on
        // Projector-Display.Data, which OpenRigs.LiveView streams; its settings are rig.yml's projector.liveView.
        [TestMethod]
        public void ProjectorDisplayPublishesTheCopy_AfterItsCorrections_FromRigYml()
        {
            XDocument display;
            using (var stream = typeof(CopyDisplay).Assembly.GetManifestResourceStream("OpenRigs.Vision.ProjectorDisplay.bonsai"))
            {
                display = XDocument.Load(stream);
            }
            var group = display.Descendants(Bonsai + "Workflow").Single(w => w.Element(Bonsai + "Nodes").Elements().Elements(Bonsai + "Combinator")
                .Any(c => (string)c.Attribute(Xsi + "type") == "vis:CopyDisplay"));
            var nodes = group.Element(Bonsai + "Nodes").Elements(Bonsai + "Expression").ToList();
            var edges = group.Element(Bonsai + "Edges").Elements(Bonsai + "Edge").ToList();
            var copy = nodes.FindIndex(n => (string)n.Element(Bonsai + "Combinator")?.Attribute(Xsi + "type") == "vis:CopyDisplay");
            var gamma = nodes.FindIndex(n => (string)n.Attribute("Path") == "BonVision:Environment.GammaCorrection.bonsai");
            var publish = nodes.FindIndex(n => (string)n.Element(Bonsai + "Name") == "Projector-Display.Data");
            Assert.IsTrue(edges.Any(e => (int)e.Attribute("From") == gamma && (int)e.Attribute("To") == copy), "the copy is not taken from the gamma correction's frames");
            Assert.IsTrue(edges.Any(e => (int)e.Attribute("From") == copy && (int)e.Attribute("To") == publish), "the copy is not published on Projector-Display.Data");
            Assert.AreEqual("rx:PublishSubject", (string)nodes[publish].Attribute(Xsi + "type"));
            Assert.AreEqual("Gamma", (string)nodes[copy].Element(Bonsai + "Combinator").Element(Vision + "ShaderName"), "the copy follows another shader than the gamma correction's");
            var mappings = display.Descendants(Bonsai + "Property").Where(p => p.Parent.Name == Bonsai + "PropertyMappings")
                .ToDictionary(p => (string)p.Attribute("Name"), p => (string)p.Attribute("Selector"));
            Assert.AreEqual("Enabled", mappings["LiveViewEnabled"]);
            Assert.AreEqual("Rate", mappings["LiveViewRate"]);
            Assert.AreEqual("Width", mappings["LiveViewWidth"]);
            Assert.IsTrue(display.Descendants(Bonsai + "Selector").Any(s => s.Value == "LiveView"),"the mapping does not read rig.yml's projector.liveView");
            Assert.AreEqual("0", (string)nodes[copy].Element(Bonsai + "Combinator").Element(Vision + "Rate"), "a lost mapping must stop the workflow (Rate 0), not stream at a rate of its own");
        }

        // StreamDevices' Display template, on ports of its own, with a stand-in for the copies: each is sent as it comes,
        // JPEG at its own size, never cut to a camera's tile.
        [TestMethod]
        public void TheLiveViewSendsEachCopyWhole()
        {
            NetMQ.NetMQMessage message = null;
            LiveViewDeviceEndTests.WithRig(root => message = LiveViewDeviceEndTests.AssertSeen(root, true, "Projector-Display.video", w =>
                LiveViewDeviceEndTests.Publish(w, "Projector-Display.Data", new StandInCamera())));
            var header = Newtonsoft.Json.Linq.JObject.Parse(message[1].ConvertToString());
            Assert.AreEqual("jpeg", (string)header["enc"], header.ToString());
            Assert.IsNull(header["trim"], "the copy was cut as a camera's frame: " + header);
            using (var image = CV.DecodeImage(Mat.FromArray(message[2].ToByteArray()), LoadImageFlags.Unchanged))
            {
                Assert.AreEqual(new OpenCV.Net.Size(64, 48), image.Size);
            }
        }

        // The whole display on a 64 px window, as ProjectorDisplayTests' rendering test: rig.yml's width 32 arrives on
        // Projector-Display.Data 32 x 32, and the 480 left out is shrunk to the window's 64. Opens a small window on the first display.
        [DataTestMethod]
        [DataRow("  liveView:\n    rate: 10\n    width: 32\n", 32)]
        [DataRow("", 64)]
        public void ProjectorDisplayPublishesACopy_OfRigYmlsWidth_NoWiderThanTheWindow(string liveView, int side)
        {
            if (DisplayDevice.GetDisplay(DisplayIndex.First) == null) Assert.Inconclusive("No display here, so no window can open.");
            ProjectorDisplayTests.RequireHardwareGL();
            var root = Path.Combine(Path.GetTempPath(), "CopyDisplayTests", Guid.NewGuid().ToString("N"));
            var rig = Path.Combine(root, Environment.MachineName);
            Directory.CreateDirectory(Path.Combine(rig, "calibration"));
            ProjectorDisplayTests.WriteIdentityMesh(Path.Combine(rig, "calibration", "Projector-Mesh.csv"));
            ProjectorDisplayTests.WriteGammaRamp(Path.Combine(rig, "calibration", "Projector-Gamma.bmp"));
            File.WriteAllText(Path.Combine(rig, "rig.yml"), "rootPath: " + root + "\nprojector:\n  meshPath: calibration/Projector-Mesh.csv\n"
                + "  gammaPath: calibration/Projector-Gamma.bmp\n" + liveView);
            var xml = $@"<WorkflowBuilder Version=""2.9.0"" xmlns:xsi=""{Xsi}"" xmlns:t=""clr-namespace:OpenRigs.Devices.Tests;assembly=OpenRigs.Devices.Tests"" xmlns=""{Bonsai}"">
  <Workflow>
    <Nodes>
      <Expression xsi:type=""IncludeWorkflow"" Path=""OpenRigs.Devices:ReadLabRig.bonsai"">
        <ConfigRoot>{System.Security.SecurityElement.Escape(root)}</ConfigRoot>
      </Expression>
      <Expression xsi:type=""SubscribeSubject"">
        <Name>RigConfigs</Name>
      </Expression>
      <Expression xsi:type=""MemberSelector"">
        <Selector>Projector</Selector>
      </Expression>
      <Expression xsi:type=""IncludeWorkflow"" Path=""OpenRigs.Vision:ProjectorDisplay.bonsai"">
        <DisplayDevice>First</DisplayDevice>
        <WindowState>Normal</WindowState>
        <Width>64</Width>
        <Height>64</Height>
      </Expression>
      <Expression xsi:type=""SubscribeSubject"">
        <Name>Projector-Display.Data</Name>
      </Expression>
      <Expression xsi:type=""Combinator"">
        <Combinator xsi:type=""t:{nameof(CopySeen)}"" />
      </Expression>
    </Nodes>
    <Edges>
      <Edge From=""1"" To=""2"" Label=""Source1"" />
      <Edge From=""2"" To=""3"" Label=""Source1"" />
      <Edge From=""4"" To=""5"" Label=""Source1"" />
    </Edges>
  </Workflow>
</WorkflowBuilder>";
            WorkflowBuilder builder;
            using (var reader = XmlReader.Create(new StringReader(xml)))
            {
                builder = (WorkflowBuilder)WorkflowBuilder.Serializer.Deserialize(reader);
            }

            CopySeen.Seen.Reset();
            Exception error = null;
            bool copied;
            try
            {
                using (builder.Workflow.BuildObservable().Subscribe(_ => { }, e => error = e))
                {
                    copied = CopySeen.Seen.Wait(TimeSpan.FromSeconds(20));
                }
            }
            finally { try { Directory.Delete(root, true); } catch (IOException) { } }

            Assert.IsNull(error, "ProjectorDisplay stopped: " + error);
            Assert.IsTrue(copied, "no copy of the display came in 20 s");
            // Windows may open the window larger than the 64 px asked for (its smallest window on some desktops), and
            // then the copy keeps that window's shape: rig.yml's width is exact, the default is the window's at most 480.
            if (liveView.Length > 0) Assert.AreEqual(side, CopySeen.Size.Width);
            else Assert.IsTrue(CopySeen.Size.Width >= side && CopySeen.Size.Width <= 480, "the copy is " + CopySeen.Size.Width + " px wide");
        }

        static GameWindow HiddenWindow()
        {
            ProjectorDisplayTests.RequireHardwareGL();
            var window = new GameWindow(1, 1);   // never shown: its context only
            window.MakeCurrent();
            return window;
        }
    }

    /// <summary>Sets <see cref="Seen"/> on the first copy, keeping its size.</summary>
    [Combinator]
    [WorkflowElementCategory(ElementCategory.Sink)]
    public class CopySeen
    {
        internal static readonly ManualResetEventSlim Seen = new ManualResetEventSlim();
        internal static OpenCV.Net.Size Size;

        /// <summary>Passes the copies on, keeping the first's size and setting <see cref="Seen"/>.</summary>
        public IObservable<IplImage> Process(IObservable<IplImage> source)
        {
            return source.Do(image => { if (!Seen.IsSet) { Size = image.Size; Seen.Set(); } });
        }
    }
}
