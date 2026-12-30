// Built against Windows .NET Framework in a one-use directory. No clipboard or key events.
using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;
using System.Windows.Forms;
using System.Threading;

partial class FocusedField {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr window,out int pid);
    static bool Owner(IntPtr hwnd, int pid) {
        int actual;
        return hwnd!=IntPtr.Zero && GetForegroundWindow()==hwnd &&
            GetWindowThreadProcessId(hwnd,out actual)!=0 && actual==pid;
    }
    static readonly Regex Sensitive = new Regex(
        @"password|passphrase|passcode|one.time|verification|security code|\b(pin|otp|cvv|cvc|card number|terminal|shell|console|command|address bar|omnibox|urlbar|search|run dialog)\b|credit card|كلمة المرور|كلمة السر|التحقق|بحث|عنوان",
        RegexOptions.IgnoreCase|RegexOptions.CultureInvariant);
    static bool Allowed(AutomationElement item, bool visible) {
        if(item==null)return false;
        var c=item.Current;
        return (c.ControlType==ControlType.Edit || c.ControlType==ControlType.Document)
            && c.IsEnabled && !c.IsPassword && (!visible || c.IsKeyboardFocusable) &&
            (!visible || c.HasKeyboardFocus && !c.IsOffscreen)
            && !Sensitive.IsMatch(c.Name+" "+c.AutomationId+" "+c.ClassName);
    }
    static ValuePattern EmptyWritable(AutomationElement item) {
        object value;
        if(!item.TryGetCurrentPattern(ValuePattern.Pattern,out value))return null;
        var vp=(ValuePattern)value;
        if(vp.Current.IsReadOnly || vp.Current.Value!="")return null;
        object text;
        if(item.TryGetCurrentPattern(TextPattern.Pattern,out text)) {
            string first=((TextPattern)text).DocumentRange.GetText(1);
            if(first!="" && first!="\r")return null;
        }
        return vp;
    }
    static bool InWindow(AutomationElement item, IntPtr hwnd) {
        var window=AutomationElement.FromHandle(hwnd);
        var tree=TreeWalker.RawViewWalker;
        for(int i=0;i<36 && item!=null;i++,item=tree.GetParent(item)) {
            if(Automation.Compare(item,window))return true;
            if(Regex.IsMatch(item.Current.ClassName+" "+item.Current.AutomationId,
               @"(?i)terminal|consolewindow|commandline|omnibox|urlbar|addressband|password|credential"))return false;
        }
        return false;
    }
    static string Transfer(IntPtr hwnd,int pid,int intendedFocus,string data) {
        if(!Owner(hwnd,pid))return "changed";
        var item=AutomationElement.FocusedElement;
        if(!Allowed(item,true) || !InWindow(item,hwnd))return "unsupported";
        // Browser content can belong to a renderer. It must be a descendant of the foreground window.
        if(item.Current.ControlType==ControlType.Document && item.Current.ProcessId!=pid)return "unsupported";
        if(intendedFocus>0 && item.Current.NativeWindowHandle!=0 && item.Current.NativeWindowHandle!=intendedFocus)return "changed";
        var field=EmptyWritable(item);
        if(field==null)return "notempty";
        if(!Automation.Compare(item,AutomationElement.FocusedElement) || !Allowed(item,true)
           || !Owner(hwnd,pid) || field.Current.IsReadOnly || field.Current.Value!="")return "changed";
        field.SetValue(data);
        return field.Current.Value==data ? "inserted" : "verify";
    }
    static string SelfTest() {
        // The diagnostic uses only its own hidden controls, never the foreground window.
        using(var form=new Form())using(var edit=new TextBox()) {
            edit.AccessibleName="Type a message to Sample Contact";
            form.Controls.Add(edit);
            var item=AutomationElement.FromHandle(edit.Handle);
            if(!TestGuards(AutomationElement.FromHandle(form.Handle),item))return "guard-policy";
            if(!Allowed(item,false))return "unavailable:"+item.Current.ControlType.ProgrammaticName;
            var value=EmptyWritable(item);
            if(value==null)return "missing";
            Console.InputEncoding=new UTF8Encoding(false,true);
            string line=Console.In.ReadToEnd();
            if(line!="Hello مرحبا")return "encoding";
            value.SetValue(line);
            if(edit.Text!=line || EmptyWritable(item)!=null)return "nonempty";
            edit.Clear(); edit.ReadOnly=true;
            if(EmptyWritable(item)!=null)return "readonly";
            edit.ReadOnly=false; edit.PasswordChar='*';
            if(Allowed(AutomationElement.FromHandle(edit.Handle),false))return "password";
        }
        return "passed";
    }
    [MTAThread]
    static int Main(string[] args) {
        try {
            if(args.Length==1 && args[0]=="--self-test"){Console.Write(SelfTest());return 0;}
            if(args.Length==3 && args[0]=="--song"){
                Console.InputEncoding=new UTF8Encoding(false,true);
                Console.Write(PlaySong(new IntPtr(long.Parse(args[1])),int.Parse(args[2]),Console.In.ReadToEnd()));
                return 0;
            }
            bool direct=args.Length==6 && args[3]=="--direct";
            if(!direct&&args.Length!=3)return 1;
            IntPtr hwnd=new IntPtr(long.Parse(args[0]));int pid=int.Parse(args[1]);
            int focus=int.Parse(args[2]);
            if(!Owner(hwnd,pid))return 2;
            var name=Process.GetProcessById(pid).ProcessName;
            if(Regex.IsMatch(name,@"(?i)^(cmd|conhost|powershell.*|pwsh|windowsterminal.*|python.*|bash|wsl|mintty|wezterm.*|regedit|taskmgr|explorer|mmc|mshta|rundll32|credentialui.*|keepass.*|1password|bitwarden|putty|wt|node|ssh|runas|wscript|cscript)$"))return 2;
            Console.InputEncoding=new UTF8Encoding(false,true);
            if(direct){
                Console.Write(Direct(hwnd,pid,args[4],args[5]));
                return 0;
            }
            string data=Console.In.ReadToEnd();
            if(String.IsNullOrWhiteSpace(data) || data.Length>8000 || Regex.IsMatch(data,@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]"))return 3;
            Console.Write(Transfer(hwnd,pid,focus,data));
            return 0;
        } catch(Exception) {Console.Write("verify");return 4;}
    }
}
