#define FN_TEST
#include "main.cpp"
#include <cassert>
#include <cstdio>
void memory(const char* phase){
    PROCESS_MEMORY_COUNTERS_EX pm{};
    GetProcessMemoryInfo(GetCurrentProcess(),(PROCESS_MEMORY_COUNTERS*)&pm,sizeof pm);
    printf("%s working set %.2f MiB, private committed %.2f MiB, GDI %lu, USER %lu\n",phase,
        pm.WorkingSetSize/1048576.,pm.PrivateUsage/1048576.,GetGuiResources(GetCurrentProcess(),0),GetGuiResources(GetCurrentProcess(),1));
    fflush(stdout);
}
void capture(HWND w,const Str& file){
    RECT r;GetClientRect(w,&r);
    auto dc=GetDC(w);
    Buffer b(dc,r.right,r.bottom);
    paintView(b.dc,w,dip(r.right),dip(r.bottom));
    for(HWND h=GetWindow(w,GW_CHILD);h;h=GetWindow(h,GW_HWNDNEXT)){
        if(!(GetWindowLongPtrW(h,GWL_STYLE)&WS_VISIBLE))continue;
        RECT child;GetWindowRect(h,&child);MapWindowPoints(nullptr,w,(POINT*)&child,2);
        auto state=SaveDC(b.dc);
        SetViewportOrgEx(b.dc,child.left,child.top,nullptr);
        IntersectClipRect(b.dc,0,0,child.right-child.left,child.bottom-child.top);
        SendMessageW(h,WM_PRINT,(WPARAM)b.dc,PRF_CLIENT|PRF_NONCLIENT|PRF_CHILDREN);
        RestoreDC(b.dc,state);
    }
    CLSID png{0x557cf406,0x1a04,0x11d3,{0x9a,0x73,0,0,0xf8,0x1e,0xf3,0x2e}};
    Gdiplus::Bitmap image(b.bmp,nullptr);
    assert(image.Save(file.c_str(),&png)==Gdiplus::Ok);
    ReleaseDC(w,dc);
}
int main(int argc,char**argv){
    try {
        instance=GetModuleHandleW(nullptr);OleInitialize(nullptr);
        dpi=argc>1?atoi(argv[1]):96; testing=true;
        db=std::make_unique<Database>(L":memory:");
        cfg=db->load();
        registerClasses();
        host=CreateWindowExW(WS_EX_TOOLWINDOW,AppClass,L"test",WS_POPUP,0,0,0,0,nullptr,nullptr,instance,nullptr);
        assert(host);
        watcher.configure(host,cfg);
        Sleep(120);memory("startup");
        Note n{L"C:\\Windows",L"项目源代码",L"**Folder Notes** 桌面应用\n- 入口文件：`main.cpp`",colors[0],L"开发,工具"};
        db->put(n);db->put({L"C:\\Users",L"用户文档",L"整理工作区和日常文档",colors[1],L"工作,归档"});
        db->put({L"C:\\Program Files",L"软件安装目录",L"常用应用和插件",colors[4],L"系统"});
        db->put({L"Z:\\Missing",L"往期项目",L"历史版本和设计稿",colors[5],L"归档"});
        assert(db->find(L"c:/WINDOWS/").title==n.title);
        db->exportFile(L"build\\sample.json");
        if(GetFileAttributesW(L"build\\legacy.db")!=INVALID_FILE_ATTRIBUTES){
            auto legacy=db->readFile(L"build\\legacy.db");
            auto json=db->readFile(L"build\\legacy.json");
            assert(legacy.size()==1 && json.size()==1 && legacy[0].title==L"中文备注");
            assert(legacy[0].content==json[0].content && legacy[0].tags==L"项目,测试");
            assert(db->merge(legacy,false)==1 && db->merge(json,false)==0);
            db->erase(legacy[0].path);
            puts("Python database + JSON import PASS");
        }
        auto rows=db->readFile(L"build\\sample.json");assert(rows.size()==4);
        assert(db->merge(rows,false)==0);
        db->erase(n.path);assert(db->merge(rows,false)==1);
        try{db->relocate(n.path,L"C:\\Users");assert(false);}catch(...){}
        assert(db->find(n.path).content==n.content);
        db->relocate(n.path,L"C:\\windows\\System32");db->relocate(L"C:\\Windows\\System32",n.path);
        cfg.opacity=55;db->save(cfg);assert(db->load().opacity==55);
        watcher.stop();
        manager=window(false,nullptr);assert(manager);makeManager();
        SendDlgItemMessageW(manager,Notes,LB_SETCURSEL,0,0);selection();
        Str prefix=L"build\\"+to_wstring(dpi);
        capture(manager,prefix+L"-manager.png");
        SetDlgItemTextW(manager,Search,L"归档");assert(filtered.size()==2);
        SetDlgItemTextW(manager,Search,L"");assert(filtered.size()==4);
        switchPage(true);capture(manager,prefix+L"-settings.png");
        assert(draft().opacity==55 && draft().dark);
        command(manager,Light,0);assert(!draft().dark);
        SendDlgItemMessageW(manager,Opacity,TBM_SETPOS,TRUE,88);
        assert(draft().opacity==88);
        SetWindowPos(manager,nullptr,0,0,px(890),px(510),SWP_NOZORDER|SWP_NOMOVE);
        SendMessageW(manager,WM_VSCROLL,SB_PAGEDOWN,0);
        RECT c{},r{};GetClientRect(manager,&r);GetWindowRect(ctl(manager,Files),&c);
        MapWindowPoints(nullptr,manager,(POINT*)&c,2);assert(c.bottom<=r.bottom);
        
        editor=window(true,manager);makeEditor(n.path);capture(editor,prefix+L"-editor.png");
        assert(get(editor,Title)==n.title);memory("manager+editor");
        closeEditor();disposeManager();memory("closed");
        for(int i=0;i<25;i++){manager=window(false,nullptr);makeManager();disposeManager();}
        memory("25 cycles");
        SendMessageW(host,WM_TIMER,3,0);
        assert(!graphicsToken && fonts.empty());
        memory("idle cleanup");
        manager=window(false,nullptr);makeManager();assert(graphicsToken);disposeManager();
        releaseUI();db.reset();OleUninitialize();puts("PASS");
    }catch(const std::exception& e){puts(e.what());return 2;}
}
