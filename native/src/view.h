#pragma once
enum Id {
    All=100, Tags, Import, Export, Options, Search, Add, Notes, Edit, Open, Preview, Move, Remove,
    Enabled=200, Delay, Theme, Light, Width, Shortcut, Opacity, Save, CustomData, PortableData, DefaultData, Context, Startup, NativeTips, Files,
    Path=300, Browse, Title, Labels, Content, DeleteNote, Cancel, Submit, Swatch=320,
    TrayEnable=400,Quit
};
constexpr UINT TrayMsg=WM_APP+1;
const wchar_t *AppClass=L"FolderNotes.Native.Host.1",*ViewClass=L"FolderNotes.Native.View.1";
HINSTANCE instance;
HWND host=nullptr,manager=nullptr,editor=nullptr,tip=nullptr;
std::unique_ptr<Database> db;
Settings cfg;
Watcher watcher;
Note current,shown;
vector<Note> notes;
vector<int> filtered;
vector<Str> tags;
Str tag;
bool settingsPage=false,settingUp=false,previewing=false,registered=false,testing=false;
int cardW=0,cardH=0,scrollY=0;
std::map<Str,bool> existsCache;
HBRUSH paleBrush,whiteBrush,railBrush;
ULONG_PTR graphicsToken=0;
void graphics(){
    if(graphicsToken) return;
    Gdiplus::GdiplusStartupInput in;
    Gdiplus::GdiplusStartup(&graphicsToken,&in,nullptr);
}
HWND ctl(HWND w,int id){return GetDlgItem(w,id);}
Str caption(HWND h){
    Str s(GetWindowTextLengthW(h)+1,0);
    s.resize(GetWindowTextW(h,s.data(),(int)s.size()));return s;
}
Str get(HWND w,int id){return trim(caption(ctl(w,id)));}
int message(HWND owner,const Str& s,UINT style=MB_ICONINFORMATION) {
    return MessageBoxW(owner,s.c_str(),L"Folder Notes",style);
}
bool confirm(HWND w,const Str& s) {return message(w,s,MB_ICONQUESTION|MB_YESNO|MB_DEFBUTTON2)==IDYES;}
void redraw(HWND w){if(w)InvalidateRect(w,nullptr,FALSE);}
LRESULT CALLBACK buttonTrack(HWND w,UINT m,WPARAM wp,LPARAM lp,UINT_PTR,DWORD_PTR){
    if(m==WM_MOUSEMOVE && !GetPropW(w,L"over")){
        SetPropW(w,L"over",(HANDLE)1);TRACKMOUSEEVENT ev{sizeof ev,TME_LEAVE,w};TrackMouseEvent(&ev);redraw(w);
    } else if(m==WM_MOUSELEAVE){RemovePropW(w,L"over");redraw(w);}
    else if(m==WM_SETCURSOR){SetCursor(LoadCursor(nullptr,IDC_HAND));return TRUE;}
    return DefSubclassProc(w,m,wp,lp);
}
HWND child(HWND w,int id,LPCWSTR type,const Str& s,DWORD flags) {
    HWND h=CreateWindowExW(0,type,s.c_str(),WS_CHILD|WS_VISIBLE|WS_TABSTOP|flags,
        0,0,0,0,w,(HMENU)(INT_PTR)id,instance,nullptr);
    SendMessageW(h,WM_SETFONT,(WPARAM)font(13),FALSE);
    if(!wcscmp(type,L"BUTTON")) SetWindowSubclass(h,buttonTrack,1,0);
    return h;
}
HWND button(HWND w,int id,const Str& s){return child(w,id,L"BUTTON",s,BS_OWNERDRAW);}
HWND input(HWND w,int id,const Str& hint,bool multi=false){
    HWND h=child(w,id,L"EDIT",L"",multi?ES_MULTILINE|ES_WANTRETURN|ES_AUTOVSCROLL|WS_VSCROLL:ES_AUTOHSCROLL);
    SendMessageW(h,EM_SETLIMITTEXT,multi?1024*1024:32767,0);
    SendMessageW(h,EM_SETCUEBANNER,TRUE,(LPARAM)hint.c_str());return h;
}
HWND list(HWND w,int id,int height){
    HWND h=child(w,id,L"LISTBOX",L"",LBS_OWNERDRAWFIXED|LBS_NOINTEGRALHEIGHT|LBS_NOTIFY|WS_VSCROLL);
    SendMessageW(h,LB_SETITEMHEIGHT,0,px(height));return h;
}
void place(HWND w,int id,int x,int y,int width,int height){
    if(w==manager && id>=Enabled && id<=Files) y-=scrollY;
    if(HWND h=ctl(w,id)) MoveWindow(h,px(x),px(y),px(width),px(height),TRUE);
}
void layout(HWND w,int width,int height){
    if(w==editor){
        place(w,Path,35,89,width-204,23);place(w,Browse,width-147,81,123,37);
        int half=(width-64)/2;
        place(w,Title,35,164,half-22,24);place(w,Labels,51+half,164,half-22,24);
        place(w,Content,35,243,width-70,height-378);
        for(int i=0;i<8;i++)place(w,Swatch+i,72+i*36,height-110,28,28);
        place(w,DeleteNote,24,height-58,104,37);place(w,Cancel,width-273,height-58,71,37);
        place(w,Submit,width-191,height-58,167,37);
    }else if(w==manager){
        scrollY=settingsPage?std::clamp(scrollY,0,std::max(0,770-height)):0;
        SCROLLINFO si{sizeof(si),SIF_PAGE|SIF_POS|SIF_RANGE,0,settingsPage?769:0,(UINT)height,scrollY};
        if(!testing) SetScrollInfo(w,SB_VERT,&si,TRUE);
        place(w,All,14,82,168,37);place(w,Tags,14,161,168,height-320);
        place(w,Import,14,height-139,168,37);place(w,Export,14,height-98,168,37);
        place(w,Options,14,height-57,168,37);
        int l=222,r=width-26;
        place(w,Search,l+36,84,r-l-50,24);place(w,Add,r-112,24,112,37);
        place(w,Notes,l,130,r-l,height-220);
        int x=l;
        for(auto pair:{std::pair<int,int>{Edit,105},{Open,118},{Preview,105},{Move,105}}){
            place(w,pair.first,x,height-56,pair.second,36);x+=12+pair.second;
        }
        place(w,Remove,r-80,height-56,80,36);
        int half=(width-306)/2,right=262+half;
        place(w,Enabled,241,90,276,34);
        place(w,Delay,253,158,half-24,22);place(w,Theme,right,150,half/2-3,38);
        place(w,Light,right+half/2+3,150,half/2-3,38);
        place(w,Width,253,228,half-24,22);place(w,Shortcut,right+12,228,half-24,22);
        place(w,Opacity,239,298,half+4,32);place(w,Save,242,357,110,36);
        place(w,Files,r-161,447,141,36);
        place(w,CustomData,242,499,145,36);
        place(w,PortableData,399,499,141,36);
        place(w,DefaultData,552,499,140,36);
        for(int i=0;i<3;i++)place(w,Context+i,r-179,594+i*45,157,35);
    }
    redraw(w);
}
void relayout(HWND w){
    RECT r;GetClientRect(w,&r);layout(w,dip(r.right),dip(r.bottom));
}
void switchPage(bool prefs){
    settingsPage=prefs;scrollY=0;relayout(manager);
    for(int id=Search;id<=Remove;id++)ShowWindow(ctl(manager,id),prefs?SW_HIDE:SW_SHOW);
    for(int id=Enabled;id<=Files;id++)ShowWindow(ctl(manager,id),prefs?SW_SHOW:SW_HIDE);
    redraw(ctl(manager,All));redraw(ctl(manager,Options));redraw(manager);
    SetFocus(ctl(manager,prefs?Delay:Search));
}
Note* selected(){
    int i=(int)SendDlgItemMessageW(manager,Notes,LB_GETCURSEL,0,0);
    return i>=0 && i<(int)filtered.size()?&notes[filtered[i]]:nullptr;
}
void selection(){
    for(int id=Edit;id<=Remove;id++) EnableWindow(ctl(manager,id),selected()!=nullptr);
}
void filter(){
    Str q=lower(get(manager,Search));
    HWND h=ctl(manager,Notes);
    SendMessageW(h,WM_SETREDRAW,FALSE,0);
    SendMessageW(h,LB_RESETCONTENT,0,0);filtered.clear();
    for(int i=0;i<(int)notes.size();i++){
        auto& n=notes[i];
        if(!tag.empty()){
            auto tt=split(n.tags);
            if(std::find(tt.begin(),tt.end(),tag)==tt.end())continue;
        }
        if(!q.empty() && lower(n.title).find(q)==Str::npos && lower(n.path).find(q)==Str::npos &&
           lower(n.content).find(q)==Str::npos && lower(n.tags).find(q)==Str::npos) continue;
        filtered.push_back(i);SendMessageW(h,LB_ADDSTRING,0,i);
    }
    SendMessageW(h,WM_SETREDRAW,TRUE,0);
    ShowWindow(h,settingsPage||filtered.empty()?SW_HIDE:SW_SHOW);
    redraw(h);redraw(manager);selection();
}
void refresh(){
    if(!manager)return;
    existsCache.clear();
    notes=db->all();
    std::set<Str> distinct;
    for(auto& n:notes) for(auto& t:split(n.tags))distinct.insert(t);
    tags.assign(distinct.begin(),distinct.end());
    HWND h=ctl(manager,Tags);SendMessageW(h,LB_RESETCONTENT,0,0);
    if(!distinct.count(tag))tag.clear();
    for(int i=0;i<(int)tags.size();i++){
        SendMessageW(h,LB_ADDSTRING,0,i);
        if(tags[i]==tag)SendMessageW(h,LB_SETCURSEL,i,0);
    }
    filter();redraw(ctl(manager,All));
}
Settings draft(){
    Settings s=cfg;
    s.enabled=GetWindowLongPtrW(ctl(manager,Enabled),GWLP_USERDATA)!=0;
    s.dark=GetWindowLongPtrW(ctl(manager,Theme),GWLP_USERDATA)!=0;
    s.opacity=(int)SendDlgItemMessageW(manager,Opacity,TBM_GETPOS,0,0);
    s.hotkey=get(manager,Shortcut);
    s.delay=_wtoi(get(manager,Delay).c_str());s.width=_wtoi(get(manager,Width).c_str());
    return s;
}
void syncSystem(){
    SetDlgItemTextW(manager,Context,hasMenu()?L"移除右键菜单":L"添加到右键菜单");
    SetDlgItemTextW(manager,Startup,startup()?L"关闭开机自启":L"开启开机自启");
    SetDlgItemTextW(manager,NativeTips,nativeTips()?L"全局关闭原生提示":L"恢复原生提示");
    redraw(manager);
}
void makeManager(){
    settingUp=true;
    button(manager,All,L"全部备注");list(manager,Tags,36);
    button(manager,Import,L"导入备份");button(manager,Export,L"导出备份");button(manager,Options,L"设置");
    input(manager,Search,L"搜索文件夹、路径、标签或备注内容");
    button(manager,Add,L"新建备注");list(manager,Notes,76);
    button(manager,Edit,L"编辑备注");button(manager,Open,L"打开文件夹");button(manager,Preview,L"预览卡片");
    button(manager,Move,L"迁移路径");button(manager,Remove,L"删除");
    SetWindowLongPtrW(button(manager,Enabled,L"启用资源管理器悬停显示备注"),GWLP_USERDATA,cfg.enabled);
    SetWindowTextW(input(manager,Delay,L"80 – 1500"),to_wstring(cfg.delay).c_str());
    SetWindowLongPtrW(button(manager,Theme,L"深色"),GWLP_USERDATA,cfg.dark);
    button(manager,Light,L"浅色");
    SetWindowTextW(input(manager,Width,L"240 – 560"),to_wstring(cfg.width).c_str());
    SetWindowTextW(input(manager,Shortcut,L"Ctrl+Alt+N"),cfg.hotkey.c_str());
    HWND slider=child(manager,Opacity,TRACKBAR_CLASSW,L"",TBS_NOTICKS|TBS_HORZ);
    SendMessageW(slider,TBM_SETRANGE,TRUE,MAKELPARAM(10,100));SendMessageW(slider,TBM_SETPOS,TRUE,cfg.opacity);
    button(manager,Save,L"保存设置");button(manager,Context,L"");button(manager,Startup,L"");
    button(manager,NativeTips,L"");button(manager,Files,L"打开当前目录");
    button(manager,CustomData,L"自定义目录…");button(manager,PortableData,L"便携模式");
    button(manager,DefaultData,L"恢复默认目录");
    syncSystem();settingUp=false;relayout(manager);switchPage(false);refresh();
}
void loadEditor(const Str& path){
    current=db->find(path);
    SetDlgItemTextW(editor,Path,path.c_str());SetDlgItemTextW(editor,Title,current.title.c_str());
    SetDlgItemTextW(editor,Labels,current.tags.c_str());
    Str body;
    for(auto c:current.content){if(c=='\n') body+=L'\r';if(c!='\r')body+=c;}
    SetDlgItemTextW(editor,Content,body.c_str());
    ShowWindow(ctl(editor,DeleteNote),current.path.empty()?SW_HIDE:SW_SHOW);
    SetWindowTextW(editor,current.path.empty()?L"添加目录备注":L"编辑目录备注");
    for(int i=0;i<8;i++)redraw(ctl(editor,Swatch+i));
    redraw(editor);
}
void makeEditor(const Str& path){
    input(editor,Path,L"输入文件夹路径或在右侧选择");button(editor,Browse,L"选择文件夹");
    input(editor,Title,L"默认使用文件夹名称");input(editor,Labels,L"多个标签用逗号分隔");
    input(editor,Content,L"",true);
    SendDlgItemMessageW(editor,Content,WM_SETFONT,(WPARAM)font(14),TRUE);
    for(int i=0;i<8;i++)button(editor,Swatch+i,colors[i]);
    button(editor,DeleteNote,L"删除备注");button(editor,Cancel,L"取消");button(editor,Submit,L"保存备注   Ctrl+Enter");
    loadEditor(path);relayout(editor);
}

void paintSettings(HDC d,int width){
    int r=width-26,half=(width-306)/2,right=262+half;
    auto s=draft();
    text(d,L"设置",box(222,20,300,42),23,ink,BOLD);
    roundBox(d,box(222,76,r-222,334),white,12,lineColor);
    fill(d,box(236,68,76,18),white);
    text(d,L"悬浮卡片",box(243,61,140,30),15,ink,BOLD);
    for(int i=0;i<4;i++){
        const wchar_t* names[]={L"悬停延迟（毫秒）",L"卡片主题",L"卡片最大宽度（px）",L"快速编辑快捷键"};
        int x=i%2?right:242,y=i/2*70+121;
        text(d,names[i],box(x,y,half,28),12,muted);
        if(i!=1)roundBox(d,box(x,y+29,half,38),field,8,lineColor);
    }
    text(d,L"卡片不透明度",box(242,272,170,22),13,ink,BOLD);
    text(d,to_wstring(s.opacity)+L"%",box(242,272,half,22),13,violet,BOLD,DT_RIGHT);
    text(d,L"更透明",box(242,329,100,20),12,muted);
    text(d,L"完全不透明",box(242,329,half,20),12,muted,0,DT_RIGHT);
    { using namespace Gdiplus; Graphics g(d);
        LinearGradientBrush b(Point(px(right),px(270)),Point(px(right+half),px(385)),
            Color(255,162,201,253),Color(255,244,188,231));
        g.FillRectangle(&b,px(right),px(271),px(half),px(122));
        SolidBrush purple(Color(110,117,105,217));
        Point p[]={{px(right+half/2),px(271)},{px(right+half*4/5),px(271)},
            {px(right+half/2),px(393)},{px(right+half/5),px(393)}};
        g.FillPolygon(&purple,p,4);
    }
    int cw=std::min(half-16,275),ch=85;
    Note n{L"",L"",L"**项目资料** · 设计稿与会议记录",colors[4],L"",L"",timestamp()};
    Buffer card(d,px(cw),px(ch));renderCard(card.dc,n,s,cw,ch);
    int x=px(right+(half-cw)/2),y=px(289);
    auto region=CreateRoundRectRgn(x,y,x+px(cw),y+px(ch),px(22),px(22));
    int saved=SaveDC(d); ExtSelectClipRgn(d,region,RGN_AND);
    AlphaBlend(d,x,y,px(cw),px(ch),card.dc,0,0,px(cw),px(ch),{AC_SRC_OVER,0,(BYTE)(s.opacity*255/100),0});
    RestoreDC(d,saved);DeleteObject(region);
    roundBox(d,box(222,429,r-222,125),white,12,lineColor);
    fill(d,box(236,420,76,18),white);
    text(d,L"数据目录",box(243,413,160,30),15,ink,BOLD);
    auto mode=activeLocation.mode;
    const wchar_t* label=mode==DataMode::Standard?L"默认目录":
        mode==DataMode::Portable?L"便携模式":L"自定义目录";
    text(d,Str(label)+L"    ·    notes.db",box(243,443,255,21),12,violet,BOLD);
    text(d,activeLocation.dir,box(243,464,r-417,24),13,ink,0,DT_PATH_ELLIPSIS);
    roundBox(d,box(222,576,r-222,163),white,12,lineColor);
    fill(d,box(236,567,126,18),white);
    text(d,L"Windows 集成",box(243,560,180,30),15,ink,BOLD);
    text(d,L"资源管理器右键菜单",box(243,594,300,35));
    text(d,L"开机自动启动",box(243,639,300,35));
    text(d,L"Windows 原生文件夹悬停提示",box(243,684,300,35));
}
void paintView(HDC d,HWND w,int width,int height){
    fill(d,box(0,0,width+2,height+2),white);
    if(w==manager){
        fill(d,box(0,0,196,height+1),side);
        fill(d,box(195,0,1,height+1),lineColor);
        folder(d,21,27,violet);text(d,L"Folder Notes",box(60,17,134,46),18,ink,BOLD);
        text(d,L"标签",box(25,135,110,24),12,muted);
        fill(d,box(14,height-150,168,1),lineColor);
        if(settingsPage){
            int state=SaveDC(d);
            OffsetViewportOrgEx(d,0,-px(scrollY),nullptr);
            paintSettings(d,width);RestoreDC(d,state);return;
        }
        Str heading=tag.empty()?L"全部备注":tag;
        int tw=std::min(330,measure(d,heading,23,BOLD)+3);
        text(d,heading,box(222,20,tw,43),23,ink,BOLD);
        text(d,to_wstring(filtered.size()),box(232+tw,21,80,43),14,muted);
        roundBox(d,box(222,76,width-248,38),field,8,lineColor);
        text(d,L"\uE721",box(232,76,23,38),15,muted,ICON);
        fill(d,box(222,height-74,width-248,1),lineColor);
        if(filtered.empty()){
            int x=(196+width)/2,y=height/2;
            folder(d,x-15,y-30,violet);
            text(d,notes.empty()?L"还没有备注":L"没有找到匹配的备注",box(x-220,y+10,440,26),15,ink,BOLD,DT_CENTER);
            text(d,notes.empty()?L"新建备注，或从左侧导入 Python 版的 notes.db 或 JSON 备份":L"试试其他关键词或标签",
                box(x-245,y+42,490,24),12,muted,0,DT_CENTER);
        }
    }else if(w==editor) {
        folder(d,24,26,color(current.color));
        text(d,caption(editor),box(67,17,302,46),23,ink,BOLD);
        auto edge=[](int id){return GetFocus()==ctl(editor,id)?violet:lineColor;};
        roundBox(d,box(24,81,width-183,38),field,8,edge(Path));
        int half=(width-64)/2;
        text(d,L"标题",box(24,128,150,24),13,ink,BOLD);
        text(d,L"标签",box(40+half,128,150,24),13,ink,BOLD);
        roundBox(d,box(24,156,half,38),field,8,edge(Title));
        roundBox(d,box(40+half,156,half,38),field,8,edge(Labels));
        text(d,L"备注内容",box(24,201,180,27),13,ink,BOLD);
        text(d,L"支持 Markdown",box(width-195,201,171,27),12,muted,0,DT_RIGHT);
        roundBox(d,box(24,232,width-48,height-356),field,8,edge(Content));
        text(d,L"色标",box(24,height-110,45,28),13,ink,BOLD);
        fill(d,box(24,height-74,width-48,1),lineColor);
    }
}
void paintItem(const DRAWITEMSTRUCT& it){
    HDC d=it.hDC; int id=it.CtlID;
    auto rect=it.rcItem;int w=dip(rect.right-rect.left),h=dip(rect.bottom-rect.top);
    int saved=SaveDC(d);
    OffsetViewportOrgEx(d,rect.left,rect.top,nullptr);
    bool sel=(it.itemState&ODS_SELECTED)!=0;
    bool disabled=it.itemState&ODS_DISABLED;
    bool nav=id>=All&&id<=Options;
    fill(d,box(0,0,w+1,h+1),nav?side:white);
    if(id==Notes && it.itemID<filtered.size()){
        auto& n=notes[filtered[it.itemID]];
        if(sel)roundBox(d,box(0,2,w-3,h-4),chosen,10);
        else fill(d,box(12,h-2,w-24,1),lineColor);
        folder(d,12,h/2-15,color(n.color));
        int mid=w*42/100,t=w-98;
        text(d,n.name(),box(58,13,mid-75,23),14,ink,BOLD);
        auto [entry,added]=existsCache.try_emplace(n.path,false);
        if(added)entry->second=directory(n.path);
        bool ok=entry->second;
        text(d,ok?n.path:L"路径失效 · "+n.path,box(58,39,mid-75,23),12,ok?muted:danger,0,DT_PATH_ELLIPSIS);
        Str snippet;
        for(auto c:n.content.substr(0,160))if(c!='*'&&c!=96&&c!=13)snippet+=c==10?L' ':c;
        text(d,snippet,box(mid,n.tags.empty()?26:13,t-mid-18,23),13,RGB(66,74,99));
        int x=mid;
        for(auto& label:split(n.tags)){
            int tw=std::min(t-x-12,measure(d,label,11)+18);if(tw<26)break;
            roundBox(d,box(x,40,tw,21),sel?white:side,6);
            text(d,label,box(x+7,40,tw-13,21),11,muted);x+=tw+6;
        }
        text(d,n.updated.substr(0,10),box(t,13,95,23),12,muted);
        if(n.updated.size()>11)text(d,n.updated.substr(11,5),box(t,39,95,23),12,muted);
    }else if(id==Tags){
        if(it.itemID<tags.size()){
            if(sel)roundBox(d,box(0,0,w,h),chosen);
            text(d,L"\uE8EC",box(12,0,23,h),15,sel?violet:muted,ICON);
            text(d,tags[it.itemID],box(41,0,w-45,h),13,sel?violet:ink,sel?BOLD:0);
        }
    }else if(id>=Swatch && id<Swatch+8){
        auto c=colors[id-Swatch];
        roundBox(d,box(1,1,26,26),color(c),13,(it.itemState&ODS_FOCUS)?ink:CLR_INVALID);
        if(lower(c)==lower(current.color))text(d,L"\uE73E",box(0,0,w,h),15,white,ICON,DT_CENTER);
    }else if(id!=Notes){
        bool primary=id==Add||id==Submit||id==Save;
        bool del=id==Remove||id==DeleteNote;
        bool on=(id==All&&tag.empty()&&!settingsPage)||(id==Options&&settingsPage);
        if(id==Theme||id==Light)on=(id==Theme)==(GetWindowLongPtrW(ctl(manager,Theme),GWLP_USERDATA)!=0);
        if(id==CustomData || id==PortableData || id==DefaultData)
            on=id==(activeLocation.mode==DataMode::Standard?DefaultData:
                activeLocation.mode==DataMode::Portable?PortableData:CustomData);
        bool over=GetPropW(it.hwndItem,L"over")!=nullptr;
        COLORREF bg=primary?(over?RGB(77,65,190):violet):on||sel?chosen:over?RGB(239,240,252):nav?side:white;
        COLORREF fg=disabled?RGB(158,162,180):primary?white:on?violet:del?danger:ink;
        roundBox(d,box(0,0,w,h),bg,8,(it.itemState&ODS_FOCUS)?RGB(156,148,235):nav||primary||del||id==Enabled?bg:lineColor);
        wchar_t glyph=0;
        switch(id){
        case All:glyph=0xE8FD;break; case Import:glyph=0xE896;break;case Export:glyph=0xE898;break;
        case Options:glyph=0xE713;break;case Add:glyph=0xE710;break;case Edit:glyph=0xE70F;break;
        case Open:case Browse:glyph=0xE838;break;case Preview:glyph=0xE890;break;case Move:glyph=0xE8AB;break;
        case DeleteNote:case Remove:glyph=0xE74D;break;case Save:glyph=0xE73E;break;
        case Enabled:glyph=GetWindowLongPtrW(it.hwndItem,GWLP_USERDATA)?0xE73D:0xE739;break;
        }
        Str title=caption(it.hwndItem);
        int x=nav||id==Enabled?11:std::max(6,(w-measure(d,title,13,primary||on?BOLD:0)-(glyph?24:0))/2);
        if(glyph){text(d,Str(1,glyph),box(x,0,21,h),16,id==Enabled?violet:fg,ICON);x+=24;}
        text(d,title,box(x,0,w-x-2,h),13,fg,primary||on?BOLD:0);
    }
    RestoreDC(d,saved);
}


