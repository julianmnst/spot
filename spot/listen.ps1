# Hears what the Spotify app is playing, for the visuals. Started by spot.listen.
# Writes PCM to stdout (44100 Hz, stereo, 32 bit float) until its stdin closes. Nothing
# is kept. It listens to Spotify alone where Windows can (10 2004 and later), else
# to the speakers. ASCII only, Windows PowerShell 5.1.
#
# Every block on stdout: uint32 length, then that many bytes.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try {
Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;

[ComImport, Guid("94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAgileObject {}

[ComImport, Guid("41D949AB-9862-444A-80F6-C261334DA5EB"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IActivateHandler { void ActivateCompleted(IActivateOperation op); }

[ComImport, Guid("72A22D78-CDE4-431D-B8CC-843A71199B6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IActivateOperation { void GetActivateResult(out int hr, [MarshalAs(UnmanagedType.IUnknown)] out object o); }

[ComImport, Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioClient {
    [PreserveSig] int Initialize(int mode, uint flags, long buffer, long period, IntPtr format, IntPtr session);
    [PreserveSig] int GetBufferSize(out uint frames);
    [PreserveSig] int GetStreamLatency(out long latency);
    [PreserveSig] int GetCurrentPadding(out uint frames);
    [PreserveSig] int IsFormatSupported(int mode, IntPtr format, out IntPtr closest);
    [PreserveSig] int GetMixFormat(out IntPtr format);
    [PreserveSig] int GetDevicePeriod(out long def, out long min);
    [PreserveSig] int Start();
    [PreserveSig] int Stop();
    [PreserveSig] int Reset();
    [PreserveSig] int SetEventHandle(IntPtr handle);
    [PreserveSig] int GetService(ref Guid iid, [MarshalAs(UnmanagedType.IUnknown)] out object o);
}

[ComImport, Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface ICapture {
    [PreserveSig] int GetBuffer(out IntPtr data, out uint frames, out uint flags, out ulong pos, out ulong qpc);
    [PreserveSig] int ReleaseBuffer(uint frames);
    [PreserveSig] int GetNextPacketSize(out uint frames);
}

[ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDeviceEnumerator {
    [PreserveSig] int EnumAudioEndpoints(int flow, int state, out IntPtr all);
    [PreserveSig] int GetDefaultAudioEndpoint(int flow, int role, out IDevice device);
}

[ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IDevice {
    [PreserveSig] int Activate(ref Guid iid, int context, IntPtr p, [MarshalAs(UnmanagedType.IUnknown)] out object o);
}

[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
class DeviceEnumerator {}

class Handler : IActivateHandler, IAgileObject {
    public ManualResetEvent Done = new ManualResetEvent(false);
    public int Result = -1; public object Client;
    public void ActivateCompleted(IActivateOperation op) {
        try { op.GetActivateResult(out Result, out Client); } catch (Exception e) { Result = e.HResult; }
        Done.Set();
    }
}

public static class SpotEars {
    [DllImport("Mmdevapi.dll", ExactSpelling = true)]
    static extern int ActivateAudioInterfaceAsync([MarshalAs(UnmanagedType.LPWStr)] string path, ref Guid iid,
        IntPtr p, IActivateHandler handler, out IActivateOperation op);

    static Guid IID_Client = new Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2");
    static Guid IID_Capture = new Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317");
    const int RATE = 44100, FRAME = 8;

    static IntPtr Format() {                    // WAVEFORMATEX
        IntPtr f = Marshal.AllocCoTaskMem(18);
        Marshal.WriteInt16(f, 0, 3); Marshal.WriteInt16(f, 2, 2);
        Marshal.WriteInt32(f, 4, RATE); Marshal.WriteInt32(f, 8, RATE * FRAME);
        Marshal.WriteInt16(f, 12, FRAME); Marshal.WriteInt16(f, 14, 32); Marshal.WriteInt16(f, 16, 0);
        return f;
    }

    static void Check(int hr, string what) { if (hr < 0) throw new Exception(what + " 0x" + hr.ToString("X8")); }

    static IAudioClient OfProcess(int pid) {
        IntPtr blob = Marshal.AllocCoTaskMem(12);   // AUDIOCLIENT_ACTIVATION_PARAMS
        Marshal.WriteInt32(blob, 0, 1);             // process loopback
        Marshal.WriteInt32(blob, 4, pid);
        Marshal.WriteInt32(blob, 8, 0);             // the process and its children
        IntPtr pv = Marshal.AllocCoTaskMem(24);     // PROPVARIANT, VT_BLOB
        for (int i = 0; i < 24; i++) Marshal.WriteByte(pv, i, 0);
        Marshal.WriteInt16(pv, 0, 65);
        Marshal.WriteInt32(pv, 8, 12);
        Marshal.WriteIntPtr(pv, 8 + IntPtr.Size, blob);
        Handler h = new Handler(); IActivateOperation op;
        Check(ActivateAudioInterfaceAsync("VAD\\Process_Loopback", ref IID_Client, pv, h, out op), "activate");
        if (!h.Done.WaitOne(4000)) throw new Exception("activate: no answer");
        Check(h.Result, "activate");
        IAudioClient c = (IAudioClient)h.Client;
        Check(c.Initialize(0, 0x00020000u | 0x80000000u | 0x08000000u, 2000000, 0, Format(), IntPtr.Zero), "initialize");
        return c;
    }

    static IAudioClient OfSpeakers() {
        IDevice d; object o;
        Check(((IDeviceEnumerator)new DeviceEnumerator()).GetDefaultAudioEndpoint(0, 1, out d), "speakers");
        Check(d.Activate(ref IID_Client, 23, IntPtr.Zero, out o), "speakers");
        IAudioClient c = (IAudioClient)o;
        Check(c.Initialize(0, 0x00020000u | 0x80000000u | 0x08000000u, 2000000, 0, Format(), IntPtr.Zero), "initialize");
        return c;
    }

    // True: the process ended. False: the sound device changed.
    static bool Run(IAudioClient client, System.Diagnostics.Process p, Stream output) {
        object o; Check(client.GetService(ref IID_Capture, out o), "capture");
        ICapture cap = (ICapture)o;
        byte[] buf = new byte[0];
        client.Start();
        try {
            int n = 0;
            while (true) {
                Thread.Sleep(8);
                if (++n % 125 == 0 && p.HasExited) return true;
                uint frames;
                while (true) {
                    if (cap.GetNextPacketSize(out frames) < 0) return false;
                    if (frames == 0) break;
                    IntPtr data; uint flags; ulong a, b;
                    if (cap.GetBuffer(out data, out frames, out flags, out a, out b) < 0) return false;
                    int bytes = (int)frames * FRAME;
                    if (buf.Length != bytes + 4) buf = new byte[bytes + 4];
                    BitConverter.GetBytes((uint)bytes).CopyTo(buf, 0);
                    if ((flags & 2) != 0) Array.Clear(buf, 4, bytes); else Marshal.Copy(data, buf, 4, bytes);
                    cap.ReleaseBuffer(frames);
                    output.Write(buf, 0, buf.Length); output.Flush();
                }
            }
        } finally { client.Stop(); }
    }

    static int Spotify() {                      // the oldest one is the parent of the others
        System.Diagnostics.Process first = null;
        foreach (System.Diagnostics.Process p in System.Diagnostics.Process.GetProcessesByName("Spotify")) {
            try { if (first == null || p.StartTime < first.StartTime) first = p; } catch { }
        }
        return first == null ? 0 : first.Id;
    }

    public static void Listen() {
        Thread t = new Thread(delegate() {
            Stream output = Console.OpenStandardOutput();
            while (true) {
                try {
                    int pid = Spotify();
                    if (pid != 0) {
                        IAudioClient c;
                        try { c = OfProcess(pid); } catch (Exception e) { Console.Error.WriteLine(e.Message); c = OfSpeakers(); }
                        Run(c, System.Diagnostics.Process.GetProcessById(pid), output);
                        Marshal.FinalReleaseComObject(c);
                    }
                } catch (IOException) { Environment.Exit(0); }
                catch (Exception e) { Console.Error.WriteLine(e.Message); }
                Thread.Sleep(1000);
            }
        });
        t.SetApartmentState(ApartmentState.MTA);
        t.IsBackground = true;
        t.Start();
        Stream input = Console.OpenStandardInput();
        byte[] one = new byte[1];
        while (input.Read(one, 0, 1) > 0) { }
        Environment.Exit(0);
    }
}
'@
[SpotEars]::Listen()
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
}
