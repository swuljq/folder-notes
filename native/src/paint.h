#pragma once
int dpi=96;
int px(int n){return MulDiv(n,dpi,96);}
int dip(int n){return MulDiv(n,96,dpi);}
RECT box(int x,int y,int w,int h){return {px(x),px(y),px(x+w),px(y+h)};}
constexpr COLORREF ink=RGB(32,36,58),muted=RGB(102,113,139),violet=RGB(96,85,217),
    white=RGB(255,255,255),side=RGB(245,246,252),field=RGB(248,249,252),
    lineColor=RGB(226,229,239),chosen=RGB(231,229,254),danger=RGB(192,51,76);
const Str colors[]={L"#3B82F6",L"#10B981",L"#F59E0B",L"#EF4444",L"#8B5CF6",L"#EC4899",L"#06B6D4",L"#64748B"};
COLORREF color(const Str& s){
    if(s.size()!=7 || s[0]!='#') return violet;
    auto i=wcstoul(s.c_str()+1,nullptr,16);return RGB(i>>16,i>>8,i);
}
std::map<int,HFONT> fonts;
enum Face { BOLD=1, ITALIC=2, STRIKE=4, CODE=8, ICON=16 };
HFONT font(int size,int flags=0){
    auto& f=fonts[size*64+flags];
    // Let Windows apply the user's font smoothing (including ClearType).
    // Forcing grayscale GDI drops fine strokes in small YaHei UI glyphs.
    if(!f) f=CreateFontW(-px(size),0,0,0,flags&BOLD?FW_BOLD:FW_NORMAL,flags&ITALIC,0,flags&STRIKE,
        DEFAULT_CHARSET,OUT_DEFAULT_PRECIS,CLIP_DEFAULT_PRECIS,DEFAULT_QUALITY,DEFAULT_PITCH,flags&ICON?L"Segoe MDL2 Assets":
        flags&CODE?L"Consolas":L"Microsoft YaHei UI");
    return f;
}
void clearFonts(){for(auto f:fonts) DeleteObject(f.second);fonts.clear();}
struct Buffer {
    HDC dc; HBITMAP bmp; HGDIOBJ old;
    Buffer(HDC target,int w,int h) {
        dc=CreateCompatibleDC(target);
        bmp=CreateCompatibleBitmap(target,w,h);
        old=SelectObject(dc,bmp);SetBkMode(dc,TRANSPARENT);
    }
    ~Buffer(){SelectObject(dc,old);DeleteObject(bmp);DeleteDC(dc);}
};
void fill(HDC d,RECT r,COLORREF c) {
    SetDCBrushColor(d,c);FillRect(d,&r,(HBRUSH)GetStockObject(DC_BRUSH));
}
void roundBox(HDC d,RECT r,COLORREF bg,int rad=8,COLORREF border=CLR_INVALID) {
    using namespace Gdiplus;
    Graphics g(d);g.SetSmoothingMode(SmoothingModeAntiAlias);
    int x=r.left,y=r.top,w=r.right-x-1,h=r.bottom-y-1;
    int a=std::min({px(rad*2),w,h}); if(a<=0)return;
    GraphicsPath path;
    path.AddArc(x,y,a,a,180,90);path.AddArc(x+w-a,y,a,a,270,90);
    path.AddArc(x+w-a,y+h-a,a,a,0,90);path.AddArc(x,y+h-a,a,a,90,90);path.CloseFigure();
    Color c;c.SetFromCOLORREF(bg);SolidBrush b(c);g.FillPath(&b,&path);
    if(border!=CLR_INVALID){c.SetFromCOLORREF(border);Pen pen(c);g.DrawPath(&pen,&path);}
}
void text(HDC d,const Str& s,RECT r,int size=13,COLORREF c=ink,int flags=0,UINT align=DT_LEFT) {
    auto old=SelectObject(d,font(size,flags)); SetBkMode(d,TRANSPARENT);SetTextColor(d,c);
    DrawTextW(d,s.c_str(),(int)s.size(),&r,DT_VCENTER|DT_SINGLELINE|DT_NOPREFIX|DT_END_ELLIPSIS|align);
    SelectObject(d,old);
}
int measure(HDC d,const Str& s,int size,int flags=0){
    auto old=SelectObject(d,font(size,flags));SIZE z{};
    GetTextExtentPoint32W(d,s.c_str(),(int)s.size(),&z);SelectObject(d,old);
    return dip(z.cx);
}
void folder(HDC d,int x,int y,COLORREF c) {
    roundBox(d,box(x,y+1,16,13),c,3);
    roundBox(d,box(x,y+5,33,23),c,4);
    fill(d,box(x+3,y+7,27,2),white);
    fill(d,box(x+19,y+18,10,2),white);fill(d,box(x+19,y+22,6,1),white);
}

// Build the text runs once per paint. Measurement uses the same wrapping as drawing.
int body(HDC d,const Note& n,int width,bool dark,bool draw,int limit) {
    auto fg=dark?RGB(234,237,250):ink;
    int y=11;
    size_t pos=0;
    bool fence=false;
    while(pos<n.content.size() && y+22<=limit) {
        size_t end=n.content.find(L'\n',pos);
        Str row=n.content.substr(pos,end-pos);
        pos=end==Str::npos?n.content.size():end+1;
        size_t spaces=row.find_first_not_of(L" \t");
        row=trim(row);
        if(row.empty()){y+=7;continue;}
        if(row.rfind(L"~~~",0)==0 || row.rfind(L"```",0)==0){fence=!fence;continue;}
        int size=14,style=fence?CODE:0;
        int left=15+(int)std::min<size_t>(spaces,10)*6;
        if(!fence) {
            if(row==L"---"||row==L"***"){if(draw) fill(d,box(15,y+4,width-30,1),muted);y+=10;continue;}
            if(row[0]=='#' && row.find(L' ')<=4){size=16;style=BOLD;row=row.substr(row.find(L' ')+1);}
            if(row.rfind(L"> ",0)==0){if(draw)fill(d,box(left,y+2,3,18),color(n.color));left+=10;row.erase(0,2);}
            if(row.size()>=2 && row[1]==' ' && wcschr(L"-*+",row[0])) row=L"•  "+row.substr(2);
            for(auto prefix:{L"•  [x] ",L"•  [X] ",L"•  [ ] "})
                if(row.rfind(prefix,0)==0) row=Str(prefix[4]==' '?L"☐  ":L"☑  ")+row.substr(7);
        }
        int x=left;
        for(size_t i=0;i<row.size() && y+22<=limit;) {
            size_t j=i;
            while(j<row.size()){
                wchar_t c=row[j];
                if(!fence && wcschr(L"*~`_",c)){
                    bool two=j+1<row.size() && row[j+1]==c;
                    int bit=c=='`'?CODE:two?(c=='~'?STRIKE:BOLD):c=='*'?ITALIC:0;
                    if((style&CODE) && bit!=CODE) bit=0;
                    size_t len=two && c!='`'?2:1;
                    if(bit && ((style&bit)||row.find(row.substr(j,len),j+len)!=Str::npos)){
                        if(j!=i) break;
                        style^=bit; j+=len;i=j;continue;
                    }
                }
                j++;
            }
            if(j==i) continue;
            int sz=style&CODE?13:size;
            auto old=SelectObject(d,font(sz,style));int fit=0;SIZE z{};
            GetTextExtentExPointW(d,row.c_str()+i,(int)(j-i),px(width-15-x),&fit,nullptr,&z);
            SelectObject(d,old);
            if(!fit && x>left){x=left;y+=23;continue;}
            fit=std::max(1,fit);
            if(i+fit<row.size() && IS_HIGH_SURROGATE(row[i+fit-1])) fit++;
            Str run=row.substr(i,fit);int w=measure(d,run,sz,style);
            if(draw){
                if(style&CODE)fill(d,box(x,y+1,w,20),dark?RGB(54,59,86):chosen);
                text(d,run,box(x,y,w+3,22),sz,style&CODE?(dark?RGB(180,197,255):violet):fg,style);
            }
            x+=w;i+=fit;
            if(i<j){x=left;y+=23;}
        }
        y+=23;
    }
    if(draw && pos<n.content.size()) text(d,L"…",box(width-33,y-22,20,20),14,muted);
    return std::min(y+44,limit+44);
}
void renderCard(HDC d,const Note& n,const Settings& cfg,int width,int h) {
    COLORREF bg=cfg.dark?RGB(32,34,54):white, dim=cfg.dark?RGB(181,188,211):muted;
    fill(d,box(0,0,width,h),bg);
    body(d,n,width,cfg.dark,true,h-44);
    fill(d,box(15,h-37,width-30,1),cfg.dark?RGB(62,66,91):lineColor);
    roundBox(d,box(15,h-24,10,10),color(n.color),5);
    text(d,n.updated.substr(0,16),box(32,h-33,width-145,27),11,dim);
    text(d,cfg.hotkey+L"  编辑",box(width-128,h-33,113,27),11,dim,0,DT_RIGHT);
}

