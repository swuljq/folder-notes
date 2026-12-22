#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#define UNICODE
#define _UNICODE
#include <windows.h>
#include <objidl.h>
#include <gdiplus.h>
#include <shellapi.h>
#include <shlobj.h>
#include <shlwapi.h>
#include <commctrl.h>
#include <commdlg.h>
#include <psapi.h>
#include <map>
#include <set>
#include <cmath>
#include "storage.h"
#include "explorer.h"
#pragma comment(linker,"/manifestdependency:\"type='win32' name='Microsoft.Windows.Common-Controls' version='6.0.0.0' processorArchitecture='*' publicKeyToken='6595b64144ccf1df' language='*'\"")

#include "location.h"
#include "system.h"
#include "paint.h"
#include "view.h"

NOTIFYICONDATAW tray{};
UINT taskbarCreated=0;
void notify(const Str& msg){
    tray.uFlags=NIF_INFO;
    wcscpy_s(tray.szInfoTitle,L"Folder Notes");
    wcsncpy_s(tray.szInfo,msg.c_str(),_TRUNCATE);
    tray.dwInfoFlags=NIIF_INFO;
    Shell_NotifyIconW(NIM_MODIFY,&tray);
}
void addTray(){
    tray.cbSize=sizeof tray;tray.hWnd=host;tray.uID=1;
    tray.uFlags=NIF_ICON|NIF_MESSAGE|NIF_TIP;
    tray.uCallbackMessage=TrayMsg;tray.hIcon=LoadIconW(instance,MAKEINTRESOURCE(101));
    wcscpy_s(tray.szTip,L"Folder Notes · 目录悬浮备注");
    Shell_NotifyIconW(NIM_ADD,&tray);
}
void hideCard(){
    KillTimer(host,1);KillTimer(host,2);
    previewing=false;
    if(tip){DestroyWindow(tip);tip=nullptr;}
    shown=Note{};
    if(host && !manager && !editor && !testing) SetTimer(host,3,15000,nullptr);
}
void showCard(const Note& n,bool preview){
    hideCard();
    if(n.path.empty())return;
    graphics();
    shown=n;previewing=preview;
    POINT pt{};GetCursorPos(&pt);
    MONITORINFO mi{sizeof mi};GetMonitorInfoW(MonitorFromPoint(pt,MONITOR_DEFAULTTONEAREST),&mi);
    RECT r=mi.rcWork;
    HDC d=GetDC(nullptr);
    int desired=268;
    for(auto& row:split(n.content.substr(0,1600),L'\n'))
        desired=std::max(desired,measure(d,row,14)+43);
    cardW=std::min({cfg.width,dip(r.right-r.left)-20,desired});
    cardH=body(d,n,cardW,cfg.dark,false,std::min(550,dip(r.bottom-r.top)-82));
    ReleaseDC(nullptr,d);
    int w=px(cardW),h=px(cardH),x=pt.x+px(17),y=pt.y+px(21);
    if(x+w>r.right-5)x=pt.x-w-px(12);
    if(y+h>r.bottom-5)y=pt.y-h-px(12);
    x=std::clamp(x,int(r.left+4),int(r.right-w-4));
    y=std::clamp(y,int(r.top+4),int(r.bottom-h-4));
    tip=CreateWindowExW(WS_EX_TOOLWINDOW|WS_EX_LAYERED|WS_EX_TRANSPARENT|WS_EX_TOPMOST|WS_EX_NOACTIVATE,
        ViewClass,L"",WS_POPUP,x,y,w,h,nullptr,nullptr,instance,nullptr);
    SetWindowRgn(tip,CreateRoundRectRgn(0,0,w+1,h+1,px(22),px(22)),FALSE);
    SetLayeredWindowAttributes(tip,0,(BYTE)(cfg.opacity*255/100),LWA_ALPHA);
    ShowWindow(tip,SW_SHOWNOACTIVATE);
    if(preview)SetTimer(host,1,3500,nullptr);
    else if(nativeTips()){suppressTip();SetTimer(host,2,130,nullptr);}
}
HWND window(bool edit,HWND owner){
    graphics();
    int w=edit?570:1000,h=edit?540:680;
    MONITORINFO mi{sizeof mi};GetMonitorInfoW(MonitorFromWindow(owner,MONITOR_DEFAULTTOPRIMARY),&mi);
    RECT r=mi.rcWork;
    DWORD style=WS_OVERLAPPEDWINDOW|WS_CLIPCHILDREN;
    RECT rect=box(0,0,w,h);AdjustWindowRectEx(&rect,style,FALSE,0);
    int width=std::min<int>(rect.right-rect.left,r.right-r.left);
    int height=std::min<int>(rect.bottom-rect.top,r.bottom-r.top);
    return CreateWindowExW(0,ViewClass,edit?L"编辑目录备注":L"Folder Notes · 目录悬浮备注管理中心",style,
        (r.left+r.right-width)/2,(r.top+r.bottom-height)/2,width,height,owner,nullptr,instance,nullptr);
}
void front(HWND h){
    ShowWindow(h,IsIconic(h)?SW_RESTORE:SW_SHOW);SetForegroundWindow(h);
}
void showManager(){
    if(editor){front(editor);return;}
    if(!manager){
        manager=window(false,nullptr);
        if(!manager) throw std::runtime_error("Cannot create manager");
        makeManager();
    }
    else refresh();
    front(manager);
}
void showEditor(Str path){
    hideCard();
    if(editor){front(editor);return;}
    editor=window(true,manager);
    if(!editor)throw std::runtime_error("Cannot create editor");
    if(manager)EnableWindow(manager,FALSE);
    makeEditor(clean(path));front(editor);SetFocus(ctl(editor,path.empty()?Path:Content));
}
void closeEditor(){
    HWND h=editor;
    if(manager)EnableWindow(manager,TRUE);
    editor=nullptr;DestroyWindow(h);current=Note{};
    if(manager)SetForegroundWindow(manager);
    else if(!testing)SetTimer(host,3,15000,nullptr);
}
void commitNote(){
    Str p=clean(get(editor,Path)),content=get(editor,Content);
    if(p.empty()||content.empty()){message(editor,L"请选择文件夹并填写备注内容。");return;}
    if(lower(p)!=lower(current.path) && !db->find(p).path.empty() &&
       !confirm(editor,L"目标文件夹已有备注，确定覆盖吗？"))return;
    if(!directory(p) && lower(p)!=lower(current.path) && !confirm(editor,L"路径当前不可用，仍要保存吗？"))return;
    content.erase(std::remove(content.begin(),content.end(),L'\r'),content.end());
    Str tagsText=get(editor,Labels);
    std::replace(tagsText.begin(),tagsText.end(),L'，',L',');
    db->put({p,get(editor,Title),content,current.color,tagsText});
    closeEditor();refresh();
}
void applySettings(){
    auto s=draft();
    if(s.delay<80 || s.delay>1500 || s.width<240 || s.width>560){
        message(manager,L"悬停延迟范围为 80–1500 毫秒，卡片宽度范围为 240–560 px。");return;
    }
    if(s.hotkey!=cfg.hotkey || !registered) {
        UnregisterHotKey(host,1);
        registered=hotkey(host,s.hotkey);
        if(!registered) {
            registered=hotkey(host,cfg.hotkey);
            message(manager,L"快捷键已被占用或格式不正确，请尝试 Ctrl+Alt+M。");return;
        }
    }
    db->save(s);cfg=s;hideCard();watcher.configure(host,cfg);
    message(manager,L"设置已保存。");
}
void changeDirectory(int id){
    Location next;
    if(id==DefaultData) next=locations.standard();
    else if(id==PortableData) next=locations.portable();
    else {
        Str chosen=pickFolder(manager);
        if(chosen.empty())return;
        next={DataMode::Custom,clean(chosen)};
        if(lower(next.dir)==lower(locations.standard().dir))next=locations.standard();
        else if(lower(next.dir)==lower(locations.portableDir))next=locations.portable();
    }
    if(lower(next.dir)==lower(activeLocation.dir)){
        message(manager,L"已在使用此目录。\n"+next.dir);return;
    }
    checkDestination(next);
    bool existing=present(next.file());
    Str prompt=L"将当前的 "+to_wstring(notes.size())+L" 条备注和已保存的设置迁移到：\n"+next.file()+
        L"\n\n原库将原样保留在：\n"+activeLocation.file();
    if(existing)prompt+=L"\n\n目标已有数据库。继续将把目标库另存为带时间戳的备份，再使用当前数据。两份数据不会合并。";
    if(!confirm(manager,prompt+L"\n\n立即迁移并切换吗？"))return;
    Str archive=migrate(locations,activeLocation,db,next,existing);
    for(int b=CustomData;b<=DefaultData;b++)redraw(ctl(manager,b));
    redraw(manager);
    Str msg=L"数据目录已切换，后续修改将写入：\n"+activeLocation.file();
    if(!archive.empty())msg+=L"\n\n原目标库已备份到：\n"+archive;
    message(manager,msg);
}

// A missing drive must not silently create an empty database.
bool openUserData(){
    Str home=known(FOLDERID_LocalAppData);
    if(home.empty())throw std::runtime_error("Cannot locate LocalAppData");
    locations={home+L"\\FolderNotesNative",clean(exePath.substr(0,exePath.find_last_of(L'\\'))+L"\\data")};
    for(;;){
        try{
            activeLocation=locate(locations);
            db=openLocation(activeLocation,!present(locations.pointer()));
            return true;
        }catch(const std::exception& e){
            Str msg=L"无法打开备注数据库。\n"+activeLocation.dir+L"\n"+wide(e.what())+
                L"\n\n连接原磁盘后选“是”重试，选“否”重新指定含有 notes.db 的目录，或取消退出。";
            int result=message(nullptr,msg,MB_YESNOCANCEL|MB_ICONWARNING);
            if(result==IDCANCEL)return false;
            if(result==IDYES)continue;
        }
        auto dir=clean(pickFolder(nullptr));
        if(dir.empty())return false;
        try{
            Location found{DataMode::Custom,dir};
            if(lower(dir)==lower(locations.standard().dir))found=locations.standard();
            else if(lower(dir)==lower(locations.portableDir))found=locations.portable();
            auto recovered=openLocation(found);
            recovered->validateNative(true);
            remember(locations,found);
            activeLocation=found;db=std::move(recovered);return true;
        }catch(const std::exception& e){message(nullptr,wide(e.what()),MB_ICONWARNING);}
    }
}
void command(HWND w,int id,int event){
    if(settingUp)return;
    if(w==editor){
        if(event==EN_SETFOCUS||event==EN_KILLFOCUS)redraw(editor);
        if(id>=Swatch && id<Swatch+8){
            current.color=colors[id-Swatch];
            for(int i=0;i<8;i++)redraw(ctl(editor,Swatch+i));
            redraw(editor);
        }
        if(id==Cancel || id==IDCANCEL)closeEditor();
        else if(id==Submit)commitNote();
        else if(id==Browse){
            Str p=pickFolder(editor);
            if(!p.empty()){
                if(db->find(p).path.empty())SetDlgItemTextW(editor,Path,p.c_str());
                else if(get(editor,Content).empty()||confirm(editor,L"所选文件夹已有备注，载入它会替换当前编辑内容。继续吗？"))
                    loadEditor(p);
            }
        }else if(id==DeleteNote && !current.path.empty() && confirm(editor,L"删除此备注？\n"+current.path)){
            db->erase(current.path);closeEditor();refresh();
        }
        return;
    }
    if(id==Quit){PostMessageW(host,WM_CLOSE,0,0);return;}
    if(id==TrayEnable){
        cfg.enabled=!cfg.enabled;db->save(cfg);watcher.configure(host,cfg);hideCard();
        if(manager){SetWindowLongPtrW(ctl(manager,Enabled),GWLP_USERDATA,cfg.enabled);redraw(ctl(manager,Enabled));}
        return;
    }
    if(id==Add){showEditor({});return;}
    if(id==All){
        if(w==host){showManager();return;}
        tag.clear();SendDlgItemMessageW(manager,Tags,LB_SETCURSEL,-1,0);
        switchPage(false);filter();
    }else if(id==Tags && event==LBN_SELCHANGE){
        int i=(int)SendDlgItemMessageW(manager,Tags,LB_GETCURSEL,0,0);
        if(i>=0 && i<(int)tags.size()){tag=tags[i];switchPage(false);filter();}
    }else if(id==Search && event==EN_CHANGE) filter();
    else if(id==Notes && event==LBN_SELCHANGE)selection();
    else if(id==Options){switchPage(true);syncSystem();}
    else if(id==Enabled){
        HWND b=ctl(manager,id);SetWindowLongPtrW(b,GWLP_USERDATA,!GetWindowLongPtrW(b,GWLP_USERDATA));redraw(b);
    }else if(id==Theme || id==Light){
        SetWindowLongPtrW(ctl(manager,Theme),GWLP_USERDATA,id==Theme);
        redraw(ctl(manager,Theme));redraw(ctl(manager,Light));redraw(manager);
    }else if(id==Shortcut)redraw(manager);
    else if(id==Save)applySettings();
    else if(id>=CustomData && id<=DefaultData)changeDirectory(id);
    else if(id>=Context && id<=Files){
        if(id==Context) toggleMenu();
        if(id==Startup)toggleStartup();
        if(id==NativeTips && confirm(manager,L"此操作会更改当前用户所有资源管理器窗口的原生悬停提示。是否继续？"))toggleTips();
        if(id==Files)ShellExecuteW(manager,L"open",activeLocation.dir.c_str(),nullptr,nullptr,SW_SHOWNORMAL);
        syncSystem();
    }else if(id==Export){
        Str file=pickFile(manager,true);
        if(!file.empty()){db->exportFile(file);message(manager,L"备份已保存。");}
    }else if(id==Import){
        Str file=pickFile(manager,false);if(file.empty()) return;
        auto rows=db->readFile(file);
        if(rows.empty()){message(manager,L"文件中没有可导入的备注。");return;}
        int mode=message(manager,L"找到 "+to_wstring(rows.size())+L" 条备注。\n是否覆盖同路径的已有备注？\n选“否”只导入新增项。",
            MB_YESNOCANCEL|MB_ICONQUESTION|MB_DEFBUTTON2);
        if(mode==IDCANCEL)return;
        int added=db->merge(rows,mode==IDYES);
        refresh();message(manager,L"已导入 "+to_wstring(added)+L" 条备注。");
    }else if(auto n=selected()){
        if(id==Edit || (id==Notes && event==LBN_DBLCLK))showEditor(n->path);
        else if(id==Preview)showCard(*n,true);
        else if(id==Open){
            if(directory(n->path))ShellExecuteW(manager,L"open",n->path.c_str(),nullptr,nullptr,SW_SHOWNORMAL);
            else message(manager,L"找不到文件夹，可使用“迁移路径”重新绑定。");
        }else if(id==Remove && confirm(manager,L"确定删除备注？\n"+n->path)){
            db->erase(n->path);refresh();
        }else if(id==Move){
            Str old=n->path,p=pickFolder(manager);if(p.empty())return;
            if(lower(old)!=lower(p)&&!db->find(p).path.empty()){message(manager,L"目标文件夹已有备注，迁移已取消。");return;}
            db->relocate(old,p);refresh();
        }
    }
}

void trayMenu(){
    HMENU menu=CreatePopupMenu();
    AppendMenuW(menu,MF_STRING,All,L"打开备注管理中心");
    AppendMenuW(menu,MF_STRING,Add,L"新建目录备注…");
    AppendMenuW(menu,MF_SEPARATOR,0,nullptr);
    AppendMenuW(menu,MF_STRING|(cfg.enabled?MF_CHECKED:0),TrayEnable,L"启用悬停显示");
    AppendMenuW(menu,MF_SEPARATOR,0,nullptr);
    AppendMenuW(menu,MF_STRING,Quit,L"退出 Folder Notes");
    POINT p;GetCursorPos(&p);SetForegroundWindow(host);
    int id=TrackPopupMenu(menu,TPM_RETURNCMD|TPM_RIGHTBUTTON,p.x,p.y,0,host,nullptr);
    DestroyMenu(menu);if(id)command(host,id,0);
}
void disposeManager(){
    auto h=manager;manager=nullptr;DestroyWindow(h);
    vector<Note>().swap(notes);vector<int>().swap(filtered);vector<Str>().swap(tags);tag.clear();
    existsCache.clear();settingsPage=false;scrollY=0;db->shrink();
    if(!testing)SetTimer(host,3,15000,nullptr);
}
LRESULT CALLBACK proc(HWND w,UINT m,WPARAM wp,LPARAM lp){
    try {
        if(w==host){
            if(taskbarCreated && m==taskbarCreated){addTray();return 0;}
            switch(m){
            case TrayMsg:
                if(lp==WM_LBUTTONUP)showManager();
                if(lp==WM_RBUTTONUP)trayMenu();
                return 0;
            case WM_HOTKEY:if(!editor){hideCard();watcher.hotkey();}return 0;
            case HOVER_RESULT:{
                std::unique_ptr<Hit> hit((Hit*)lp);
                if(!hit){if(!previewing)hideCard();return 0;}
                if(hit->edit){
                    if(hit->path.empty())notify(L"请将鼠标停在资源管理器或桌面的文件夹上。");
                    else showEditor(hit->path);
                }else if(!editor && !previewing && cfg.enabled){
                    POINT p{};GetCursorPos(&p);
                    if(PtInRect(&hit->rect,p))showCard(db->find(hit->path),false);
                }
                return 0;
            }
            case WM_TIMER:
                if(wp==1)hideCard();
                else if(wp==2 && tip)suppressTip();
                else if(wp==3){
                    KillTimer(host,3);
                    if(!manager && !editor && !tip){
                        clearFonts();
                        db->shrink();
                        if(graphicsToken){
                            Gdiplus::GdiplusShutdown(graphicsToken);
                            graphicsToken=0;
                        }
                    }
                }
                return 0;
            case WM_COPYDATA:{
                auto cd=(COPYDATASTRUCT*)lp;
                if(!cd || cd->dwData!=0x464E31 || !cd->lpData || cd->cbData<2 || cd->cbData>65536 || cd->cbData%2)return FALSE;
                Str p((wchar_t*)cd->lpData,cd->cbData/2-1);
                if(p.empty())showManager();else showEditor(p);
                return TRUE;
            }
            case WM_CLOSE:
                if(editor && !confirm(editor,L"退出将丢弃未保存的备注。继续吗？"))return 0;
                PostQuitMessage(0);return 0;
            }
        }
        if(w==manager || w==editor || w==tip){
            switch(m){
            case WM_CLOSE:
                if(w==editor)closeEditor();else if(w==manager && !editor)disposeManager();else if(w==tip)hideCard();
                return 0;
            case WM_GETMINMAXINFO:
                if(w!=tip){
                    auto mm=(MINMAXINFO*)lp;
                    mm->ptMinTrackSize={px(w==editor?510:865),px(w==editor?500:475)};
                }return 0;
            case WM_SIZE:if(w!=tip && wp!=SIZE_MINIMIZED)relayout(w);return 0;
            case WM_ERASEBKGND:return 1;
            case WM_PAINT:{
                PAINTSTRUCT ps;HDC d=BeginPaint(w,&ps);RECT r;GetClientRect(w,&r);
                if(r.right && r.bottom){
                    Buffer b(d,r.right,r.bottom);
                    if(w==tip)renderCard(b.dc,shown,cfg,cardW,cardH);
                    else paintView(b.dc,w,dip(r.right),dip(r.bottom));
                    BitBlt(d,0,0,r.right,r.bottom,b.dc,0,0,SRCCOPY);
                }
                EndPaint(w,&ps);return 0;
            }
            case WM_CTLCOLORLISTBOX:
                if((HWND)lp==ctl(manager,Tags)){SetBkColor((HDC)wp,side);return (LRESULT)railBrush;}
                SetBkColor((HDC)wp,white);return (LRESULT)whiteBrush;
            case WM_CTLCOLOREDIT:
                SetTextColor((HDC)wp,ink);SetBkColor((HDC)wp,field);return (LRESULT)paleBrush;
            case WM_CTLCOLORSTATIC:SetBkColor((HDC)wp,white);return (LRESULT)whiteBrush;
            case WM_DRAWITEM:paintItem(*(DRAWITEMSTRUCT*)lp);return TRUE;
            case WM_COMMAND:command(w,LOWORD(wp),HIWORD(wp));return 0;
            case WM_MOUSEWHEEL:
                if(w==manager && settingsPage){
                    scrollY-=GET_WHEEL_DELTA_WPARAM(wp)/WHEEL_DELTA*60;
                    relayout(w);return 0;
                }
                break;
            case WM_VSCROLL:
                if(w==manager && settingsPage && !lp){
                    switch(LOWORD(wp)){
                    case SB_LINEDOWN:scrollY+=32;break;
                    case SB_LINEUP:scrollY-=32;break;
                    case SB_PAGEDOWN:scrollY+=240;break;
                    case SB_PAGEUP:scrollY-=240;break;
                    case SB_THUMBTRACK:case SB_THUMBPOSITION:scrollY=HIWORD(wp);break;
                    }
                    relayout(w);return 0;
                }
                break;
            case WM_HSCROLL:if(w==manager)redraw(w);return 0;
            }
        }
    }catch(const std::exception& e){
        message(editor?editor:manager,L"操作失败\n"+wide(e.what()),MB_ICONWARNING);return 0;
    }
    return DefWindowProcW(w,m,wp,lp);
}
void registerClasses(){
    INITCOMMONCONTROLSEX init{sizeof init,ICC_STANDARD_CLASSES|ICC_BAR_CLASSES};InitCommonControlsEx(&init);
    WNDCLASSW wc{};wc.lpfnWndProc=proc;wc.hInstance=instance;wc.hCursor=LoadCursorW(nullptr,IDC_ARROW);
    wc.hIcon=LoadIconW(instance,MAKEINTRESOURCE(101));wc.lpszClassName=AppClass;
    if(!RegisterClassW(&wc))throw std::runtime_error("Window registration failed");
    wc.lpszClassName=ViewClass;wc.style=CS_HREDRAW|CS_VREDRAW;
    if(!RegisterClassW(&wc))throw std::runtime_error("View registration failed");
    paleBrush=CreateSolidBrush(field);whiteBrush=CreateSolidBrush(white);railBrush=CreateSolidBrush(side);
}
void releaseUI(){
    hideCard();if(editor)closeEditor();if(manager)disposeManager();
    if(host)DestroyWindow(host);
    clearFonts();DeleteObject(paleBrush);DeleteObject(whiteBrush);DeleteObject(railBrush);
    if(graphicsToken)Gdiplus::GdiplusShutdown(graphicsToken);
}
int runApp(){
    int argc=0;auto argv=CommandLineToArgvW(GetCommandLineW(),&argc);
    Str editPath;bool silent=false;
    for(int i=1;i<argc;i++){
        if(Str(argv[i])==L"--silent")silent=true;
        else if(Str(argv[i])==L"--edit" && i+1<argc)editPath=argv[++i];
    }
    LocalFree(argv);
    HANDLE mutex=CreateMutexW(nullptr,FALSE,L"Local\\FolderNotes.Native.Single.1");
    if(mutex && GetLastError()==ERROR_ALREADY_EXISTS){
        HWND other=nullptr;
        for(int i=0;i<30 && !other;i++){
            other=FindWindowW(AppClass,nullptr);if(!other)Sleep(50);
        }
        if(other && !silent){
            DWORD pid;GetWindowThreadProcessId(other,&pid);AllowSetForegroundWindow(pid);
            COPYDATASTRUCT cd{0x464E31,(DWORD)((editPath.size()+1)*2),(void*)editPath.c_str()};
            DWORD_PTR result=0;
            SendMessageTimeoutW(other,WM_COPYDATA,0,(LPARAM)&cd,SMTO_ABORTIFHUNG,3000,&result);
        }
        CloseHandle(mutex);return 0;
    }
    if(!openUserData()){CloseHandle(mutex);return 1;}
    cfg=db->load();
    registerClasses();
    host=CreateWindowExW(WS_EX_TOOLWINDOW,AppClass,L"Folder Notes Native",WS_POPUP,0,0,0,0,nullptr,nullptr,instance,nullptr);
    if(!host)throw std::runtime_error("Tray startup failed");
    taskbarCreated=RegisterWindowMessageW(L"TaskbarCreated");
    addTray();
    registered=hotkey(host,cfg.hotkey);
    if(!registered)notify(L"快捷键已被占用，请退出 Python 版或在设置中更换快捷键。");
    watcher.configure(host,cfg);
    if(!editPath.empty())showEditor(editPath);
    else if(!silent)showManager();
    MSG m{};
    while(GetMessageW(&m,nullptr,0,0)>0){
        if(m.message==WM_KEYDOWN){
            bool ctrl=GetKeyState(VK_CONTROL)<0;
            if(editor && ctrl && (m.wParam==VK_RETURN||m.wParam=='S')){
                SendMessageW(editor,WM_COMMAND,Submit,0);continue;
            }
            if(manager&&!editor&&ctrl&&m.wParam=='F'){
                switchPage(false);filter();SendDlgItemMessageW(manager,Search,EM_SETSEL,0,-1);continue;
            }
            if(m.wParam==VK_ESCAPE && (editor||manager)){
                PostMessageW(editor?editor:manager,WM_CLOSE,0,0);continue;
            }
            if(manager&&!editor&&m.wParam==VK_RETURN && GetFocus()==ctl(manager,Notes)){
                SendMessageW(manager,WM_COMMAND,Edit,0);continue;
            }
            HWND top=editor?editor:manager;
            if(top && m.wParam==VK_TAB && IsDialogMessageW(top,&m))continue;
        }
        TranslateMessage(&m);DispatchMessageW(&m);
    }
    Shell_NotifyIconW(NIM_DELETE,&tray);UnregisterHotKey(host,1);watcher.stop();
    releaseUI();db.reset();CloseHandle(mutex);return 0;
}

#ifndef FN_TEST
int WINAPI wWinMain(HINSTANCE inst,HINSTANCE,LPWSTR,int) {
    instance=inst;
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_SYSTEM_AWARE);
    dpi=GetDpiForSystem();
    wchar_t path[32768];GetModuleFileNameW(nullptr,path,32768);exePath=path;
    OleInitialize(nullptr);
    try {int code=runApp();OleUninitialize();return code;}
    catch(const std::exception& e){message(nullptr,L"启动失败\n"+wide(e.what()),MB_ICONERROR);return 1;}
}
#endif
