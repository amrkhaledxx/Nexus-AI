// Companion to FocusedField. Never synthesize a key or infer a recipient from message text.
using System;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Automation;
using System.Threading;
using System.Runtime.InteropServices;
using System.Diagnostics;

partial class FocusedField {
    const RegexOptions CI=RegexOptions.IgnoreCase|RegexOptions.CultureInvariant;
    static readonly Regex ChatBox=new Regex(@"^(?:(?:type|write|enter) a message|message(?: box)?|اكتب رسالة|اكتب رسالتك|كتابة رسالة)(?:\.{3}|…)?$|^(?:InputTextBox|MessageInput|MessageInputBox|ComposeBox|MessageTextBox|ComposeTextBox|chat-input|editable-message-text)$",CI);
    static readonly Regex NamedBox=new Regex(@"^(?:type a message to|write a message to|message to|اكتب رسالة (?:إلى|الى|ل))\s*(.+)$",CI);
    static readonly Regex TitleId=new Regex(@"^(?:ConversationTitle|ChatTitle|ChatTitleText|ConversationHeaderTitle|HeaderTitle|ChatHeaderTitle|ContactNameTextBlock|conversation-info-header-chat-title)$",CI);
    static readonly Regex FindBox=new Regex(@"(?:\bsearch\b|searchbox|searchinput|searchfield|searchtext|البحث|بحث|ابحث|دور علي)",CI);
    static readonly Regex Risky=new Regex(@"password|passphrase|passcode|one.time|verification|security code|\b(?:pin|otp|cvv|cvc|card number|terminal|shell|console|command|address bar|address and search bar|omnibox|urlbar|run dialog)\b|credit card|كلمة المرور|كلمة السر|التحقق|عنوان",CI);
    static readonly Regex SendName=new Regex(@"^(?:Send|Send message|إرسال|ارسال|إرسال رسالة|ارسال رسالة)$",CI);
    static bool Same(string a,string b){return String.Equals(a,b,StringComparison.OrdinalIgnoreCase);}
    static bool Clean(string s){return !Regex.IsMatch(s,@"[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]");}
    static string ReadPart(){
        string part=Console.ReadLine();
        return new UTF8Encoding(false,true).GetString(Convert.FromBase64String(part));
    }
    static string Pack(string s){return Convert.ToBase64String(Encoding.UTF8.GetBytes(s));}
    static string Receipt(string code,string id,string name){return code+"|"+Pack(id)+"|"+Pack(name);}
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
    static extern int GetApplicationUserModelId(IntPtr process,ref uint len,StringBuilder id);
    [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access,bool inherit,int pid);
    [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr handle);
    static bool IsWhatsApp(int pid) {return Package(pid,"5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App");}
    static string PlaySong(IntPtr hwnd,int pid,string title) {
        int actual;
        if(!Clean(title)||title.Trim()==""||title.Length>120||GetWindowThreadProcessId(hwnd,out actual)==0||actual!=pid||
            !Package(pid,"SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"))return "changed";
        AutomationElement match=null;
        foreach(AutomationElement b in OfType(AutomationElement.FromHandle(hwnd),ControlType.Button)){
            if(!Same(b.Current.Name,"Play "+title)&&!Same(b.Current.Name,"تشغيل "+title))continue;
            if(match!=null)return "ambiguous";
            match=b;
        }
        object pattern;
        if(match==null||match.Current.IsOffscreen||!match.Current.IsEnabled||
            !match.TryGetCurrentPattern(InvokePattern.Pattern,out pattern)||
            (!Same(match.Current.Name,"Play "+title)&&!Same(match.Current.Name,"تشغيل "+title)))return "missing";
        ((InvokePattern)pattern).Invoke();return "requested";
    }
    static bool Package(int pid,string expected) {
        IntPtr process=OpenProcess(0x1000,false,pid);
        if(process==IntPtr.Zero)return false;
        try {
            uint len=512;
            var id=new StringBuilder((int)len);
            return GetApplicationUserModelId(process,ref len,id)==0 &&
                Same(id.ToString(),expected);
        } finally {CloseHandle(process);}
    }
    static bool Target(AutomationElement e,string mode) {
        if(e==null)return false;
        var x=e.Current;
        if(!x.IsEnabled||x.IsPassword||x.IsOffscreen||!x.IsKeyboardFocusable)return false;
        if(x.ControlType!=ControlType.Edit && x.ControlType!=ControlType.Document)return false;
        string label=x.Name+" "+x.AutomationId+" "+x.ClassName;
        if(Risky.IsMatch(label))return false;
        if(mode=="search")return x.ControlType==ControlType.Edit && FindBox.IsMatch(label);
        if(FindBox.IsMatch(label))return false;
        if(mode=="chat")return ChatBox.IsMatch(x.Name.Trim())||ChatBox.IsMatch(x.AutomationId)||NamedBox.IsMatch(x.Name);
        return mode=="here" && Allowed(e,true);
    }
    static string Identity(AutomationElement e) {
        int[] id=e.GetRuntimeId();
        if(id==null || id.Length<2)throw new InvalidOperationException();
        return e.Current.ProcessId+"."+String.Join(".",id);
    }
    static AutomationElementCollection OfType(AutomationElement root,ControlType type) {
        return root.FindAll(TreeScope.Descendants,new AndCondition(
            new PropertyCondition(AutomationElement.ControlTypeProperty,type),
            new PropertyCondition(AutomationElement.IsOffscreenProperty,false)));
    }
    static bool ValidRecipient(string s) {
        return !String.IsNullOrWhiteSpace(s)&&s.Length<=90&&Clean(s)&&!ChatBox.IsMatch(s)
          && !Regex.IsMatch(s,@"^(?:WhatsApp|you|me|online|typing|متصل|أنت)$",CI);
    }
    static string Recipient(AutomationElement root,AutomationElement input) {
        var named=NamedBox.Match(input.Current.Name.Trim());
        if(named.Success && ValidRecipient(named.Groups[1].Value.Trim()))return named.Groups[1].Value.Trim();
        // Query only known header identifiers, not the text of chat messages.
        string[] ids={"ConversationTitle","ChatTitle","ChatTitleText","ConversationHeaderTitle","HeaderTitle",
                      "ChatHeaderTitle","ContactNameTextBlock","conversation-info-header-chat-title"};
        Condition[] filters=Array.ConvertAll(ids,s=>(Condition)new PropertyCondition(AutomationElement.AutomationIdProperty,s));
        var headers=root.FindAll(TreeScope.Descendants,new OrCondition(filters));
        string name="";
        foreach(AutomationElement h in headers) {
            if(h.Current.IsOffscreen || !TitleId.IsMatch(h.Current.AutomationId))continue;
            string value=h.Current.Name.Trim();
            if(!ValidRecipient(value))continue;
            if(name!="" && name!=value)return "";
            name=value;
        }
        return name;
    }
    static int VisibleNames(AutomationElement root,string name,out AutomationElement choice) {
        choice=null;
        foreach(ControlType kind in new[]{ControlType.ListItem,ControlType.DataItem}) {
            var entries=root.FindAll(TreeScope.Descendants,new AndCondition(
                new PropertyCondition(AutomationElement.ControlTypeProperty,kind),
                new PropertyCondition(AutomationElement.NameProperty,name,PropertyConditionFlags.IgnoreCase),
                new PropertyCondition(AutomationElement.IsOffscreenProperty,false)));
            foreach(AutomationElement entry in entries) {
                if(!Same(entry.Current.Name.Trim(),name))continue;
                if(choice!=null)return 2;
                choice=entry;
            }
        }
        return choice==null ? 0 : 1;
    }
    static bool ChatSearchName(string name) {
        return Regex.IsMatch(name.Trim(),@"^(?:Search or start a new chat|Search chats|Search chat list|Search your chats|Search chats and contacts|بحث أو بدء دردشة جديدة|البحث أو بدء دردشة جديدة|البحث في الدردشات|بحث في الدردشات)(?:…|\.{3})?$",CI);
    }
    static string SearchChatList(AutomationElement root,string name,IntPtr hwnd,int pid) {
        AutomationElement field=null;
        foreach(AutomationElement e in OfType(root,ControlType.Edit)){
            if(!Target(e,"search") || !ChatSearchName(e.Current.Name))continue;
            if(field!=null)return "ambiguous";
            field=e;
        }
        if(field==null||!InWindow(field,hwnd)||!Owner(hwnd,pid))return "unsupported";
        var vp=EmptyWritable(field);
        if(vp==null)return "notempty";
        string uid=Identity(field);
        field.SetFocus();Thread.Sleep(80);
        if(!Stable(field,hwnd,pid,"search",uid)||!ChatSearchName(field.Current.Name)||
           vp.Current.IsReadOnly||vp.Current.Value!=""||!Owner(hwnd,pid))return "changed";
        vp.SetValue(name);
        Thread.Sleep(450);
        if(!Owner(hwnd,pid)||vp.Current.Value!=name)return "verify";
        // A search may include chats, messages and contacts. Do not click a search hit.
        return "searched";
    }
    static string OpenOnly(AutomationElement root,string who,IntPtr hwnd,int pid,bool search) {
        if(!ValidRecipient(who)||!Owner(hwnd,pid))return "recipient";
        AutomationElement choice;
        int count=VisibleNames(root,who,out choice);
        if(count>1)return "ambiguous";
        var current=Box(root,hwnd,pid,"chat",false);
        if(current!=null&&Same(Recipient(root,current),who)&&Owner(hwnd,pid))return "opened";
        if(count==0&&search)return SearchChatList(root,who,hwnd,pid);
        string result=SelectChat(root,who,hwnd,pid);
        if(result!="selected")return result;
        for(int i=0;i<9&&Owner(hwnd,pid);i++){
            Thread.Sleep(130);
            var box=Box(root,hwnd,pid,"chat",true);
            if(box!=null&&Same(Recipient(root,box),who)&&Owner(hwnd,pid))return "opened";
        }
        return "unverified";
    }
    static string SelectChat(AutomationElement root,string name,IntPtr hwnd,int pid) {
        if(!ValidRecipient(name))return "recipient";
        AutomationElement choice;
        if(VisibleNames(root,name,out choice)>1)return "ambiguous";
        if(choice==null || !choice.Current.IsEnabled)return "recipient";
        object pattern;
        if(!choice.TryGetCurrentPattern(SelectionItemPattern.Pattern,out pattern))return "recipient";
        var selection=(SelectionItemPattern)pattern;
        if(!Owner(hwnd,pid)||!Same(choice.Current.Name.Trim(),name))return "changed";
        if(!selection.Current.IsSelected)selection.Select();
        return "selected";
    }
    static AutomationElement Box(AutomationElement root,IntPtr hwnd,int pid,string mode,bool allowFocus) {
        var focused=AutomationElement.FocusedElement;
        if(Target(focused,mode)&&InWindow(focused,hwnd))return focused;
        if(!allowFocus || mode!="chat")return null;
        AutomationElement candidate=null;
        foreach(var kind in new[]{ControlType.Edit,ControlType.Document}) {
            foreach(AutomationElement e in OfType(root,kind)){
                if(!Target(e,mode))continue;
                if(candidate!=null)return null;
                candidate=e;
            }
        }
        if(candidate==null||!Owner(hwnd,pid)||!InWindow(candidate,hwnd))return null;
        candidate.SetFocus();Thread.Sleep(90);
        return Automation.Compare(candidate,AutomationElement.FocusedElement)?candidate:null;
    }
    static bool Stable(AutomationElement box,IntPtr hwnd,int pid,string mode,string id) {
        var focus=AutomationElement.FocusedElement;
        return focus!=null && Automation.Compare(focus,box) && Identity(focus)==id &&
               Target(focus,mode) && focus.Current.HasKeyboardFocus && InWindow(focus,hwnd) && Owner(hwnd,pid);
    }
    static AutomationElement SendButton(AutomationElement root,AutomationElement box) {
        AutomationElement match=null;
        var area=box.Current.BoundingRectangle;
        if(area.IsEmpty||area.Height<5 || area.Width<5)return null;
        foreach(AutomationElement b in OfType(root,ControlType.Button)){
            if(!SendName.IsMatch(b.Current.Name.Trim())||!b.Current.IsEnabled)continue;
            var rect=b.Current.BoundingRectangle;
            if(rect.IsEmpty||rect.Width<4||rect.Height<4||rect.Bottom<area.Top-12||rect.Top>area.Bottom+12||
                Math.Min(Math.Abs(rect.Left-area.Right),Math.Abs(rect.Right-area.Left))>190)continue;
            if(match!=null)return null;
            match=b;
        }
        return match;
    }
    static bool Binding(string name,string id,string target,string uid,string expected,string actual) {
        return ValidRecipient(name) && target==name && id.Length>0 && uid==id && expected.Trim().Length>0 && expected==actual;
    }
    static bool TestGuards(AutomationElement root,AutomationElement box) {
        // A hidden synthetic form only. There is no call to Direct or Invoke here.
        if(!ChatSearchName("Search or start a new chat")||!ChatSearchName("Search chats")||
            ChatSearchName("Search messages")||ChatSearchName("Type a message to Sample Contact"))return false;
        if(Recipient(root,box)!="Sample Contact")return false;
        string uid=Identity(box);
        if(!Binding("Sample Contact",uid,"Sample Contact",uid,"Hello","Hello"))return false;
        if(Binding("Sample Contact",uid,"Other",uid,"Hello","Hello"))return false;
        if(Binding("Sample Contact",uid,"Sample Contact",uid+"1","Hello","Hello"))return false;
        if(Binding("Sample Contact",uid,"Sample Contact",uid,"Hello","changed"))return false;
        if(Binding("",uid,"",uid,"Hello","Hello"))return false;
        if(!SendName.IsMatch("Send")||!SendName.IsMatch("إرسال")||SendName.IsMatch("Send money"))return false;
        return FindBox.IsMatch("Search messages") && !FindBox.IsMatch("Type a message");
    }
    static string Direct(IntPtr hwnd,int pid,string mode,string op) {
        string who=ReadPart(),id=ReadPart(),prior=ReadPart(),body=ReadPart();
        if(mode!="here"&&mode!="chat"&&mode!="search")return "unsupported";
        if(!Owner(hwnd,pid) || (mode=="chat"&&!IsWhatsApp(pid)))return "changed";
        if(!Clean(who+prior+body)||who.Length>90||body.Length>4000||prior.Length>4000)return "unsupported";
        var root=AutomationElement.FromHandle(hwnd);
        if(op=="open"||op=="find"){
            if(mode!="chat"||id!=""||prior!=""||body!="")return "unsupported";
            return OpenOnly(root,who,hwnd,pid,op=="find");
        }
        bool initial=id=="";
        var box=Box(root,hwnd,pid,mode,initial&&who!="");
        if(initial&&mode=="chat"&&who!=""&&(box==null||!Same(Recipient(root,box),who))) {
            string result=SelectChat(root,who,hwnd,pid);
            if(result!="selected")return result;
            for(int i=0;i<8 && Owner(hwnd,pid);i++) {
                Thread.Sleep(120);box=Box(root,hwnd,pid,mode,true);
                if(box!=null&&Same(Recipient(root,box),who))break;
            }
        }
        if(box==null)return "unsupported";
        string current=Identity(box),recipient=mode=="chat"?Recipient(root,box):"";
        AutomationElement duplicate;
        if(mode=="chat"&&recipient!=""&&VisibleNames(root,recipient,out duplicate)>1)return "ambiguous";
        if(!initial&&id!=current)return "changed";
        if(who!=""&&!Same(recipient,who))return "recipient";
        if(!initial&&who!=recipient)return "changed";
        if(!Stable(box,hwnd,pid,mode,current))return "changed";
        object pattern;
        if(!box.TryGetCurrentPattern(ValuePattern.Pattern,out pattern))return "unsupported";
        var value=(ValuePattern)pattern;
        if(value.Current.IsReadOnly)return "unsupported";
        if(value.Current.Value!=prior || (prior=="" && EmptyWritable(box)==null))return initial?"notempty":"changed";
        if(op=="probe" && initial && prior=="")return Receipt("ready",current,recipient);
        if(op=="send"){
            if(initial||mode!="chat"||!ValidRecipient(who)||prior.Trim()==""||body!="")return "changed";
            var button=SendButton(root,box);
            if(button==null||!button.TryGetCurrentPattern(InvokePattern.Pattern,out pattern))return "nosend";
            if(!Binding(who,id,Recipient(root,box),Identity(box),prior,value.Current.Value)||
               !Stable(box,hwnd,pid,mode,id)||value.Current.Value!=prior||
               !SendName.IsMatch(button.Current.Name.Trim())||!button.Current.IsEnabled||button.Current.IsOffscreen||
               !Owner(hwnd,pid))return "changed";
            ((InvokePattern)pattern).Invoke();
            return "requested";
        }
        if(op!="write" || body.Trim()=="" || (prior!=""&&(initial||!body.StartsWith(prior+" ",StringComparison.Ordinal))))return "unsupported";
        if(mode=="search" && (initial||prior!=""))return "unsupported";
        if(mode=="chat"&&Recipient(root,box)!=recipient)return "changed";
        if(!Stable(box,hwnd,pid,mode,current)||value.Current.Value!=prior)return "changed";
        value.SetValue(body);
        Thread.Sleep(85);
        if(!Stable(box,hwnd,pid,mode,current)||value.Current.Value!=body)return "verify";
        if(mode=="chat"&&Recipient(root,box)!=recipient)return "verify";
        return Receipt("written",current,recipient);
    }
}
