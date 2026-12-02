# Gives the terminal window spot runs in a taskbar button of its own, with spot's icon,
# while spot runs. When its stdin closes (spot quit or crashed) the window goes back
# to how it was. Started by spot.taskbar. ASCII only, Windows PowerShell 5.1.
#
# Window: the window handle, or 0 for the window in front (from WSL).
param([string]$Window, [string]$Icon, [string]$Relaunch)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

[StructLayout(LayoutKind.Sequential, Pack = 4)]
public struct PropKey { public Guid Format; public uint Id; }

[StructLayout(LayoutKind.Sequential)]
public struct PropVariant { public ushort Type; public ushort R1, R2, R3; public IntPtr Value; public IntPtr Extra; }

[ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IPropertyStore {
    [PreserveSig] int GetCount(out uint count);
    [PreserveSig] int GetAt(uint i, out PropKey key);
    [PreserveSig] int GetValue(ref PropKey key, out PropVariant value);
    [PreserveSig] int SetValue(ref PropKey key, ref PropVariant value);
    [PreserveSig] int Commit();
}

public static class SpotBar {
    [DllImport("shell32.dll")]
    static extern int SHGetPropertyStoreForWindow(IntPtr hwnd, ref Guid iid, [MarshalAs(UnmanagedType.Interface)] out IPropertyStore store);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr hwnd, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)]
    static extern IntPtr LoadImage(IntPtr inst, string name, uint type, int cx, int cy, uint flags);

    static readonly Guid Store = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
    static readonly Guid Model = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
    static IntPtr oldSmall, oldBig;

    static void Set(IntPtr hwnd, uint id, string text) {
        Guid iid = Store;
        IPropertyStore store;
        if (SHGetPropertyStoreForWindow(hwnd, ref iid, out store) != 0) return;
        PropKey key = new PropKey { Format = Model, Id = id };
        PropVariant value = new PropVariant();
        if (text != null) { value.Type = 31; value.Value = Marshal.StringToCoTaskMemUni(text); }    // VT_LPWSTR
        store.SetValue(ref key, ref value);
        store.Commit();
        if (text != null) Marshal.FreeCoTaskMem(value.Value);
        Marshal.ReleaseComObject(store);
    }

    public static void Own(IntPtr hwnd, string icon, string relaunch) {
        if (!string.IsNullOrEmpty(relaunch)) {           // what a pinned button starts
            Set(hwnd, 2, relaunch);
            Set(hwnd, 4, "spot");
            Set(hwnd, 3, icon);
        }
        Set(hwnd, 5, "spot.terminal");                  // a group of its own
        oldSmall = SendMessage(hwnd, 0x7F, IntPtr.Zero, IntPtr.Zero);         // WM_GETICON
        oldBig = SendMessage(hwnd, 0x7F, new IntPtr(1), IntPtr.Zero);
        IntPtr small = LoadImage(IntPtr.Zero, icon, 1, 16, 16, 0x10);          // IMAGE_ICON, LR_LOADFROMFILE
        IntPtr big = LoadImage(IntPtr.Zero, icon, 1, 32, 32, 0x10);
        if (small != IntPtr.Zero) SendMessage(hwnd, 0x80, IntPtr.Zero, small); // WM_SETICON
        if (big != IntPtr.Zero) SendMessage(hwnd, 0x80, new IntPtr(1), big);
    }

    public static void GiveBack(IntPtr hwnd) {
        Set(hwnd, 5, null);
        Set(hwnd, 2, null);
        Set(hwnd, 4, null);
        Set(hwnd, 3, null);
        SendMessage(hwnd, 0x80, IntPtr.Zero, oldSmall);
        SendMessage(hwnd, 0x80, new IntPtr(1), oldBig);
    }
}
'@

$hwnd = [IntPtr][long]$Window
if ($hwnd -eq [IntPtr]::Zero) { $hwnd = [SpotBar]::GetForegroundWindow() }
if ($hwnd -eq [IntPtr]::Zero) { exit 1 }
[SpotBar]::Own($hwnd, $Icon, $Relaunch)
[Console]::Out.WriteLine('ok')
try {
    while ($null -ne [Console]::In.ReadLine()) { }
} finally {
    [SpotBar]::GiveBack($hwnd)
}
