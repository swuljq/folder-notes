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
void testLocations(){
    const Str root=clean(L"build\\location-test-"+uniqueSuffix());
    Locations paths{root+L"\\account",root+L"\\application\\data"};
    Location loc=locate(paths);
    assert(loc.mode==DataMode::Standard);
    auto live=openLocation(loc,true);
    Note item{L"C:\\项目 空格",L"迁移测试",L"第一行\n第二行",colors[4],L"项目,工具"};
    Settings original;
    original.width=515;original.dark=false;original.opacity=47;original.hotkey=L"Ctrl+Alt+M";
    live->save(original);live->put(item);
    auto saved=live->find(item.path);
    // Leave a committed change in the WAL so a raw file copy would miss it.
    sqlite3* writer=nullptr;
    assert(sqlite3_open(utf8(loc.file()).c_str(),&writer)==SQLITE_OK);
    assert(sqlite3_exec(writer,"PRAGMA journal_mode=WAL;UPDATE preferences SET width=516",
        nullptr,nullptr,nullptr)==SQLITE_OK);
    assert(present(loc.file()+L"-wal"));
    auto verify=[&](){
        auto n=live->find(item.path);
        auto prefs=live->load();
        assert(n.content==item.content && n.color==item.color && n.tags==item.tags);
        assert(n.updated==saved.updated && n.created==saved.created);
        assert(prefs.width==516 && prefs.opacity==47 && !prefs.dark && prefs.hotkey==original.hotkey);
    };
    Location custom{DataMode::Custom,root+L"\\中文 路径"};
    migrate(paths,loc,live,custom,false);
    assert(sqlite3_close(writer)==SQLITE_OK);
    verify();
    assert(locate(paths).dir==custom.dir);
    live.reset();live=openLocation(locate(paths));verify();
    live->put({L"C:\\extra",L"新增",L"after switch"});
    assert(Database(paths.standard().file(),true).all().size()==1);
    assert(Database(custom.file(),true).all().size()==2);
    // An existing database must never be replaced without explicit agreement.
    auto expectFailure=[](auto f){
        bool failed=false;try{f();}catch(const std::exception&){failed=true;}
        assert(failed);
    };
    expectFailure([&]{migrate(paths,loc,live,paths.standard(),false);});
    Location foreign{DataMode::Custom,root+L"\\foreign"};
    ensureDir(foreign.dir);
    {std::ofstream out(foreign.file().c_str());out<<"unrelated";}
    expectFailure([&]{migrate(paths,loc,live,foreign,true);});
    assert(locate(paths).dir==custom.dir && live->all().size()==2);
    // Fail the final pointer replacement after publishing a staged database.
    HANDLE lock=CreateFileW(paths.pointer().c_str(),GENERIC_READ,FILE_SHARE_READ,nullptr,OPEN_EXISTING,0,nullptr);
    assert(lock!=INVALID_HANDLE_VALUE);
    expectFailure([&]{migrate(paths,loc,live,paths.standard(),true);});
    CloseHandle(lock);
    assert(locate(paths).dir==custom.dir && live->all().size()==2);
    assert(Database(paths.standard().file(),true).all().size()==1);
    migrate(paths,loc,live,paths.portable(),false);
    assert(locate(paths).mode==DataMode::Portable);
    Locations otherExe{paths.home,root+L"\\installed\\data"};
    assert(locate(otherExe).dir==paths.portableDir);
    Locations newUser{root+L"\\new-user",paths.portableDir};
    assert(locate(newUser).dir==paths.portableDir);
    Locations unrelated{newUser.home,foreign.dir};
    assert(locate(unrelated).mode==DataMode::Standard);
    verify();
    Str archive=migrate(paths,loc,live,paths.standard(),true);
    assert(locate(paths).mode==DataMode::Standard && live->all().size()==2);
    assert(Database(archive,false,false).all().size()==1);
    verify();live.reset();
    assert(locate(paths).dir==paths.standard().dir);
    expectFailure([&]{openLocation({DataMode::Custom,root+L"\\missing"});});
    assert(!directory(root+L"\\missing"));
    for(auto path:{archive,custom.file(),paths.pointer(),paths.standard().file(),paths.portable().file(),foreign.file()})
        DeleteFileW(path.c_str());
    for(auto dir:{paths.standard().dir,paths.home,paths.portableDir,root+L"\\application",foreign.dir,custom.dir,root})
        RemoveDirectoryW(dir.c_str());
    puts("Location migration, reopen, portable, existing DB, rollback and restore PASS");
}
int main(int argc,char**argv){
    try {
        instance=GetModuleHandleW(nullptr);OleInitialize(nullptr);
        dpi=argc>1?atoi(argv[1]):96; testing=true;
        locations={L"C:\\Users\\User\\AppData\\Local\\FolderNotesNative",L"D:\\Folder Notes\\data"};
        activeLocation=locations.standard();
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
        testLocations();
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
        SendMessageW(manager,WM_VSCROLL,SB_PAGEDOWN,0);
        RECT c{},r{};GetClientRect(manager,&r);GetWindowRect(ctl(manager,NativeTips),&c);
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
