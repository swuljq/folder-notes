#pragma once
Str exePath;
Locations locations;
Location activeLocation;
const Str runKey=L"Software\\Microsoft\\Windows\\CurrentVersion\\Run";
const Str explorerKey=L"Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Advanced";
const Str menuKey=L"Software\\Classes\\Directory\\shell\\FolderNotesNative";
const Str bgKey=L"Software\\Classes\\Directory\\Background\\shell\\FolderNotesNative";
Str quoted(const Str& s){return L"\""+s+L"\"";}
void regSet(const Str& key,const Str& name,const Str& value) {
    if(RegSetKeyValueW(HKEY_CURRENT_USER,key.c_str(),name.c_str(),REG_SZ,value.c_str(),DWORD((value.size()+1)*2)))
        throw std::runtime_error("Registry write failed");
}
Str regRead(const Str& key,const Str& name) {
    wchar_t buf[2048]{};DWORD cb=sizeof buf;
    if(RegGetValueW(HKEY_CURRENT_USER,key.c_str(),name.c_str(),RRF_RT_REG_SZ,nullptr,buf,&cb))return {};
    return buf;
}
bool nativeTips(){
    DWORD flag=1,cb=4;
    if(RegGetValueW(HKEY_CURRENT_USER,explorerKey.c_str(),L"ShowInfoTip",RRF_RT_REG_DWORD,nullptr,&flag,&cb))return true;
    return flag!=0;
}
void toggleTips(){
    DWORD flag=!nativeTips();
    if(RegSetKeyValueW(HKEY_CURRENT_USER,explorerKey.c_str(),L"ShowInfoTip",REG_DWORD,&flag,4))
        throw std::runtime_error("Cannot change ShowInfoTip");
    DWORD_PTR out=0;
    SendMessageTimeoutW(HWND_BROADCAST,WM_SETTINGCHANGE,0,(LPARAM)L"ShellState",SMTO_ABORTIFHUNG,300,&out);
}
bool startup(){return regRead(runKey,L"FolderNotesNative")==quoted(exePath)+L" --silent";}
void toggleStartup(){
    if(startup()) RegDeleteKeyValueW(HKEY_CURRENT_USER,runKey.c_str(),L"FolderNotesNative");
    else regSet(runKey,L"FolderNotesNative",quoted(exePath)+L" --silent");
}
bool hasMenu(){return regRead(menuKey+L"\\command",L"").rfind(quoted(exePath),0)==0;}
void toggleMenu(){
    bool remove=hasMenu();
    for(const auto& key:{menuKey,bgKey}){
        if(remove){RegDeleteTreeW(HKEY_CURRENT_USER,key.c_str());continue;}
        regSet(key,L"",L"编辑目录备注 · Folder Notes");
        regSet(key,L"Icon",quoted(exePath)+L",0");
        regSet(key+L"\\command",L"",quoted(exePath)+L" --edit "+quoted(key==menuKey?L"%1":L"%V"));
    }
    SHChangeNotify(SHCNE_ASSOCCHANGED,SHCNF_IDLIST,nullptr,nullptr);
}
bool hotkey(HWND w,const Str& text){
    DWORD mods=MOD_NOREPEAT,key=0;
    for(auto& s:split(lower(text),'+')){
        if(s==L"ctrl")mods|=MOD_CONTROL;
        else if(s==L"alt")mods|=MOD_ALT;
        else if(s==L"shift")mods|=MOD_SHIFT;
        else if(s==L"win")mods|=MOD_WIN;
        else if(!key && s.size()==1 && iswalnum(s[0]))key=towupper(s[0]);
        else if(!key && s[0]=='f' && _wtoi(s.c_str()+1)>0 && _wtoi(s.c_str()+1)<=24)
            key=VK_F1+_wtoi(s.c_str()+1)-1;
        else return false;
    }
    return key && mods!=MOD_NOREPEAT && RegisterHotKey(w,1,mods,key);
}
Str pickFolder(HWND owner){
    ComPtr<IFileOpenDialog> dlg;
    if(FAILED(CoCreateInstance(CLSID_FileOpenDialog,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&dlg))))return {};
    FILEOPENDIALOGOPTIONS opt=0;dlg->GetOptions(&opt);
    dlg->SetOptions(opt|FOS_PICKFOLDERS|FOS_FORCEFILESYSTEM|FOS_NOCHANGEDIR);
    ComPtr<IShellItem> item;
    if(FAILED(dlg->Show(owner)) || FAILED(dlg->GetResult(&item)))return {};
    return itemPath(item.Get());
}
Str pickFile(HWND owner,bool save){
    wchar_t file[32768]{};
    if(save)wcscpy_s(file,L"folder_notes_backup.json");
    OPENFILENAMEW of{sizeof of};of.hwndOwner=owner;of.lpstrFile=file;of.nMaxFile=32768;
    of.lpstrFilter=save?L"JSON 备份\0*.json\0":L"Folder Notes 备份和数据库\0*.json;*.db\0";
    of.lpstrDefExt=L"json";of.Flags=OFN_EXPLORER|OFN_NOCHANGEDIR|OFN_PATHMUSTEXIST|
        (save?OFN_OVERWRITEPROMPT:OFN_FILEMUSTEXIST);
    if(!(save?GetSaveFileNameW(&of):GetOpenFileNameW(&of)))return {};
    Str path=file;
    if(save && lower(path.substr(path.find_last_of('.')+1))!=L"json")
        throw std::runtime_error("Choose a .json filename");
    return path;
}
void suppressTip(){
    HWND w=nullptr;
    for(int i=0;i<64 && (w=FindWindowExW(nullptr,w,L"tooltips_class32",nullptr));i++){
        if(!IsWindowVisible(w)) continue;
        DWORD pid=0;GetWindowThreadProcessId(w,&pid);
        HANDLE h=OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,pid);
        if(!h)continue;
        wchar_t file[MAX_PATH];DWORD n=MAX_PATH;
        if(QueryFullProcessImageNameW(h,0,file,&n) && lower(base(file))==L"explorer.exe")
            PostMessageW(w,TTM_POP,0,0);
        CloseHandle(h);
    }
}
