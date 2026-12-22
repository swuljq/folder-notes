#pragma once
#include <UIAutomation.h>
#include <exdisp.h>
#include <shlguid.h>
#include <wrl/client.h>
#include <atomic>
using Microsoft::WRL::ComPtr;
constexpr UINT HOVER_RESULT=WM_APP+10;
struct Hit {Str path; RECT rect{}; POINT pt{}; bool edit=false;};
Str cls(HWND w) {wchar_t c[128]{};GetClassNameW(w,c,128);return c;}
Str known(REFKNOWNFOLDERID id){
    PWSTR p=nullptr; Str s;
    if(SUCCEEDED(SHGetKnownFolderPath(id,0,nullptr,&p))) s=p;
    CoTaskMemFree(p);return s;
}
Str resolveAlias(const Str& name) {
    auto i=name.find(L":)");
    if(i!=Str::npos && i>0 && name[i-1] >= L'A' && name[i-1]<=L'Z' && i+2==name.size())
        return name.substr(i-1,2)+L"\\";
    Str n=lower(name);
    if(n==L"桌面"||n==L"desktop") return known(FOLDERID_Desktop);
    if(n==L"下载"||n==L"downloads") return known(FOLDERID_Downloads);
    if(n==L"文档"||n==L"documents") return known(FOLDERID_Documents);
    if(n==L"图片"||n==L"pictures") return known(FOLDERID_Pictures);
    if(n==L"音乐"||n==L"music") return known(FOLDERID_Music);
    if(n==L"视频"||n==L"videos") return known(FOLDERID_Videos);
    for(auto id:{FOLDERID_Profile,FOLDERID_SkyDrive}){
        Str p=known(id);
        if(n==lower(base(p)) || (id==FOLDERID_SkyDrive && n==L"onedrive")) return p;
    }
    return {};
}
Str itemPath(IShellItem* item,SIGDN format=SIGDN_FILESYSPATH) {
    PWSTR p=nullptr;Str s;
    if(item && SUCCEEDED(item->GetDisplayName(format,&p))) s=p;
    CoTaskMemFree(p);return s;
}
class Detector {
    ComPtr<IUIAutomation> uia;
    ComPtr<IUIAutomationTreeWalker> walker;
    ComPtr<IShellWindows> shell;
    ULONGLONG used=0;
    using Element=ComPtr<IUIAutomationElement>;
    Str name(IUIAutomationElement* e,bool id=false){
        BSTR b=nullptr;
        if(id) e->get_CurrentAutomationId(&b); else e->get_CurrentName(&b);
        Str s=b?b:L"";SysFreeString(b);return trim(s);
    }
    Element parent(IUIAutomationElement* e) {
        Element p;walker->GetParentElement(e,&p);return p;
    }
    Str tree(Element el) {
        vector<Str> parts;
        for(int i=0;i<24 && el;++i,el=parent(el.Get())){
            CONTROLTYPEID t=0;el->get_CurrentControlType(&t);
            if(t!=UIA_TreeItemControlTypeId) break;
            Str n=name(el.Get());
            Str root=resolveAlias(n);
            if(!root.empty()) {
                for(auto it=parts.rbegin();it!=parts.rend();++it) root+=L"\\"+*it;
                root=clean(root);
                if(directory(root)) return root;
            }
            parts.push_back(n);
        }
        return {};
    }
    Str fromView(HWND root,HWND under,const Str& label) {
        if(!shell && FAILED(CoCreateInstance(CLSID_ShellWindows,nullptr,CLSCTX_ALL,IID_PPV_ARGS(&shell)))) return {};
        long count=0;
        if(FAILED(shell->get_Count(&count))){shell.Reset();return {};}
        ComPtr<IFolderView2> view;
        for(long i=0;i<count;i++) {
            VARIANT ix{};ix.vt=VT_I4;ix.lVal=i;
            ComPtr<IDispatch> disp;ComPtr<IWebBrowserApp> web;ComPtr<IServiceProvider> service;
            ComPtr<IShellBrowser> browser;ComPtr<IShellView> sv;
            SHANDLE_PTR handle=0;HWND child=nullptr,tab=nullptr;
            if(FAILED(shell->Item(ix,&disp))|| !disp || FAILED(disp.As(&web)) ||
                FAILED(web->get_HWND(&handle)) || (HWND)handle!=root || FAILED(disp.As(&service)) ||
                FAILED(service->QueryService(SID_STopLevelBrowser,IID_PPV_ARGS(&browser))) ||
                FAILED(browser->QueryActiveShellView(&sv)) || !sv) continue;
            // The shell view or its containing tab can identify the pane under the pointer.
            // A failed GetWindow on one interface need not invalidate the other.
            sv->GetWindow(&child);
            browser->GetWindow(&tab);
            bool exact=(child && (child==under || IsChild(child,under))) ||
                (tab && tab!=root && (tab==under || IsChild(tab,under)));
            if(!exact && !(child && IsWindowVisible(child))) continue;
            if(SUCCEEDED(sv.As(&view)) && exact) break;
        }
        if(!view) return {};
        ComPtr<IShellItem> dir;
        if(FAILED(view->GetFolder(IID_PPV_ARGS(&dir)))){
            ComPtr<IPersistFolder2> folder;
            PIDLIST_ABSOLUTE pidl=nullptr;
            if(SUCCEEDED(view->GetFolder(IID_PPV_ARGS(&folder))) &&
                SUCCEEDED(folder->GetCurFolder(&pidl)) && pidl){
                SHCreateItemFromIDList(pidl,IID_PPV_ARGS(&dir));
                CoTaskMemFree(pidl);
            }
        }
        if(dir) {
            Str path=itemPath(dir.Get());
            if(!path.empty()) {
                Str candidate=clean(path+L"\\"+label);
                if(directory(candidate)) return candidate;
            }
        }
        // Shell items expose real paths for virtual folders, search results and localized labels.
        int countItems=0; view->ItemCount(SVGIO_ALLVIEW,&countItems);
        Str match;
        for(int i=0;i<std::min(250,countItems);i++){
            ComPtr<IShellItem> item;
            if(FAILED(view->GetItem(i,IID_PPV_ARGS(&item)))) continue;
            if(lower(itemPath(item.Get(),SIGDN_NORMALDISPLAY))!=lower(label)) continue;
            Str p=itemPath(item.Get());
            if(directory(p)) {
                if(!match.empty() && match!=p) return {};
                match=p;
            }
        }
        return match;
    }
public:
    void release(bool force=false) {
        if(force || (used && GetTickCount64()-used>30000)){
            shell.Reset();walker.Reset();uia.Reset();used=0;
        }
    }
    Str detect(POINT pt, RECT& rect) {
        HWND w=WindowFromPoint(pt),root=GetAncestor(w,GA_ROOT);
        auto c=cls(root);
        bool desktop=c==L"Progman"||c==L"WorkerW";
        if(!desktop && c!=L"CabinetWClass" && c!=L"ExploreWClass") return {};
        used=GetTickCount64();
        if(!uia && FAILED(CoCreateInstance(CLSID_CUIAutomation,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&uia)))) return {};
        if(!walker && FAILED(uia->get_RawViewWalker(&walker))) return {};
        Element el;uia->ElementFromPoint(pt,&el);
        for(int i=0;i<8 && el;i++,el=parent(el.Get())) {
            CONTROLTYPEID t=0; el->get_CurrentControlType(&t);
            if(t!=UIA_ListItemControlTypeId && t!=UIA_DataItemControlTypeId && t!=UIA_TreeItemControlTypeId) continue;
            el->get_CurrentBoundingRectangle(&rect);
            if(t==UIA_TreeItemControlTypeId) return tree(el);
            Str label=name(el.Get()),parentDir;
            Element sub; walker->GetFirstChildElement(el.Get(),&sub);
            for(int j=0;sub && j<20;j++){
                Str id=name(sub.Get(),true);
                if(id==L"System.ItemNameDisplay" || id==L"System.ItemFolderPathDisplay" || id==L"System.ItemFolderPathDisplayNarrow"){
                    ComPtr<IUIAutomationValuePattern> value;
                    BSTR b=nullptr;
                    if(SUCCEEDED(sub->GetCurrentPatternAs(UIA_ValuePatternId,IID_PPV_ARGS(&value))) && value)
                        value->get_CurrentValue(&b);
                    Str text=b?b:name(sub.Get());SysFreeString(b);
                    if(!text.empty()) (id==L"System.ItemNameDisplay"?label:parentDir)=text;
                }
                Element next;walker->GetNextSiblingElement(sub.Get(),&next);sub=next;
            }
            if(label.empty()) return {};
            if(desktop) {
                for(auto id:{FOLDERID_Desktop,FOLDERID_PublicDesktop}){
                    Str dir=known(id);
                    if(!dir.empty() && directory(dir+L"\\"+label)) return dir+L"\\"+label;
                }
                return {};
            }
            if(!parentDir.empty() && directory(parentDir+L"\\"+label)) return parentDir+L"\\"+label;
            Str result=fromView(root,w,label);
            if(!result.empty()) return result;
            if(label.find(L":)")!=Str::npos) return resolveAlias(label);
            return {};
        }
        return {};
    }
};

// The UI thread never waits on Explorer. Disabled monitoring sleeps until signalled.
class Watcher {
    HANDLE event=nullptr,thread=nullptr;
    HWND owner=nullptr;
    std::atomic<bool> stopping{},probe{},enabled{true};
    std::atomic<int> delay{220};
    void run(){
        Detector detector;
        POINT last{}; ULONGLONG since=0;
        bool checked=false,active=false; RECT bounds{};
        DWORD interval=0;
        while(!stopping){
            // Shell view proxies use an STA window. Dispatch COM calls even while
            // the detector is idle, without polling when monitoring is disabled.
            DWORD result=MsgWaitForMultipleObjectsEx(1,&event,interval,QS_ALLINPUT,MWMO_INPUTAVAILABLE);
            if(result==WAIT_OBJECT_0+1){
                MSG msg{};
                while(PeekMessageW(&msg,nullptr,0,0,PM_REMOVE)){
                    if(msg.message==WM_QUIT)return;
                    TranslateMessage(&msg);
                    DispatchMessageW(&msg);
                }
            }
            if(stopping) break;
            bool edit=probe.exchange(false);
            if(!enabled && !edit){detector.release(true);interval=INFINITE;active=false;continue;}
            POINT p{}; if(!GetCursorPos(&p)){interval=250;continue;}
            auto now=GetTickCount64();
            detector.release();
            if(active && !PtInRect(&bounds,p)){
                PostMessageW(owner,HOVER_RESULT,0,0);active=false;since=0;
            }
            if(!since || abs(p.x-last.x)>4 || abs(p.y-last.y)>4 || result==WAIT_OBJECT_0) {
                last=p;since=now;checked=false;
            }
            int ms=delay.load();
            if(edit || (!checked && !active && now-since>=(DWORD)ms)){
                checked=true;
                auto h=std::make_unique<Hit>();h->pt=p;h->edit=edit;
                h->path=detector.detect(p,h->rect);
                if(!h->path.empty() || edit){
                    bounds=h->rect;
                    if(IsRectEmpty(&bounds)) bounds={p.x-6,p.y-6,p.x+7,p.y+7};
                    h->rect=bounds;
                    active=!edit;
                    if(PostMessageW(owner,HOVER_RESULT,0,(LPARAM)h.get())) h.release();
                }
            }
            if(!enabled) {detector.release(true); interval=INFINITE;}
            else if(active) interval=45;
            else if(checked && now-since>1000) interval=std::min(ms/2,180);
            else interval=checked?45:std::clamp(ms-int(now-since),1,40);
        }
    }
    static DWORD WINAPI entry(void* param) {
        // In the MTA, Explorer can reject IShellView::GetWindow with
        // RPC_E_CANTCALLOUT_ININPUTSYNCCALL, even with a valid UIA hit.
        HRESULT hr=CoInitializeEx(nullptr,COINIT_APARTMENTTHREADED);
        static_cast<Watcher*>(param)->run();
        if(SUCCEEDED(hr)) CoUninitialize();
        return 0;
    }
public:
    void configure(HWND h,const Settings& s) {
        if(!thread) owner=h;
        delay=s.delay;enabled=s.enabled;
        if(!event) event=CreateEventW(nullptr,FALSE,FALSE,nullptr);
        if(!thread) thread=CreateThread(nullptr,0,entry,this,0,nullptr);
        if(!event || !thread) throw std::runtime_error("Watcher startup failed");
        SetEvent(event);
    }
    void hotkey(){probe=true;SetEvent(event);}
    void stop(){
        stopping=true;SetEvent(event);
        if(thread && WaitForSingleObject(thread,1800)==WAIT_TIMEOUT) ExitProcess(0);
        if(thread) CloseHandle(thread);
        if(event) CloseHandle(event);
    }
};
