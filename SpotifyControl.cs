// Windows media transport only. Never falls back to global media keys.
using System;
using Windows.Media.Control;
using Windows.Foundation;
class SpotifyControl {
    static T Complete<T>(IAsyncOperation<T> operation) {
        var info=(IAsyncInfo)operation;
        for(int n=0;n<150 && info.Status==AsyncStatus.Started;n++)System.Threading.Thread.Sleep(20);
        if(info.Status==AsyncStatus.Error)throw info.ErrorCode;
        if(info.Status!=AsyncStatus.Completed)throw new TimeoutException();
        return operation.GetResults();
    }
    static bool Spotify(string app) {
        return String.Equals(app,"SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify",StringComparison.OrdinalIgnoreCase)
            || String.Equals(app,"Spotify.exe",StringComparison.OrdinalIgnoreCase);
    }
    static string Run(string action) {
        var manager=Complete(GlobalSystemMediaTransportControlsSessionManager.RequestAsync());
        GlobalSystemMediaTransportControlsSession selected=null;
        foreach(var session in manager.GetSessions()) {
            if(!Spotify(session.SourceAppUserModelId))continue;
            if(selected!=null)return "ambiguous";
            selected=session;
        }
        if(selected==null)return "absent";
        if(action=="probe")return "available";
        var controls=selected.GetPlaybackInfo().Controls;
        if(!Spotify(selected.SourceAppUserModelId))return "changed";
        switch(action) {
            case "next":return !controls.IsNextEnabled ? "disabled" : Complete(selected.TrySkipNextAsync()) ? "accepted":"rejected";
            case "previous":return !controls.IsPreviousEnabled ? "disabled" : Complete(selected.TrySkipPreviousAsync()) ? "accepted":"rejected";
            case "pause":return !controls.IsPauseEnabled ? "disabled" : Complete(selected.TryPauseAsync()) ? "accepted":"rejected";
            case "play":return !controls.IsPlayEnabled ? "disabled" : Complete(selected.TryPlayAsync()) ? "accepted":"rejected";
            default:return "invalid";
        }
    }
    static void Main(string[] args) {
        try {Console.Write(args.Length==1?Run(args[0]):"invalid");}
        catch(Exception){Console.Write("unavailable");}
    }
}
