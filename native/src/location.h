#pragma once

// The location must be discoverable before opening SQLite. Only this small
// pointer is shared by copies of the application on the same Windows account.
enum class DataMode { Standard, Custom, Portable };
struct Location {
    DataMode mode=DataMode::Standard;
    Str dir;
    Str file() const {return dir+L"\\notes.db";}
};
struct Locations {
    Str home, portableDir;
    Location standard() const {return {DataMode::Standard,home+L"\\data"};}
    Location portable() const {return {DataMode::Portable,portableDir};}
    Str pointer() const {return home+L"\\location.txt";}
};

inline bool present(const Str& file){
    if(GetFileAttributesW(file.c_str())!=INVALID_FILE_ATTRIBUTES)return true;
    DWORD error=GetLastError();
    if(error==ERROR_FILE_NOT_FOUND||error==ERROR_PATH_NOT_FOUND)return false;
    throw std::runtime_error("无法访问数据文件，请检查磁盘和权限。");
}
inline void ensureDir(const Str& dir){
    if(directory(dir))return;
    SHCreateDirectoryExW(nullptr,dir.c_str(),nullptr);
    if(!directory(dir))throw std::runtime_error("无法创建数据目录，请选择可写文件夹。");
}
inline Str uniqueSuffix(){
    GUID guid{};
    if(FAILED(CoCreateGuid(&guid)))throw std::runtime_error("无法生成临时文件名。");
    wchar_t id[40];StringFromGUID2(guid,id,40);
    return id;
}
inline void publish(const Str& from,const Str& to,bool replace=false){
    if(!MoveFileExW(from.c_str(),to.c_str(),MOVEFILE_WRITE_THROUGH|(replace?MOVEFILE_REPLACE_EXISTING:0)))
        throw std::runtime_error("无法提交文件，请检查写入权限及文件是否被占用。");
}
inline void remember(const Locations& paths,const Location& loc){
    ensureDir(paths.home);
    Str data=loc.mode==DataMode::Standard?L"default":
        (loc.mode==DataMode::Portable?L"portable\n":L"custom\n")+loc.dir;
    std::string bytes=utf8(data);
    Str temp=paths.pointer()+L"."+uniqueSuffix();
    HANDLE h=CreateFileW(temp.c_str(),GENERIC_WRITE,0,nullptr,CREATE_NEW,FILE_ATTRIBUTE_NORMAL,nullptr);
    if(h==INVALID_HANDLE_VALUE)throw std::runtime_error("无法保存数据目录设置。");
    DWORD n=0;
    bool ok=WriteFile(h,bytes.data(),(DWORD)bytes.size(),&n,nullptr) && n==bytes.size() && FlushFileBuffers(h);
    CloseHandle(h);
    try {
        if(!ok) throw std::runtime_error("无法写入数据目录设置。");
        publish(temp,paths.pointer(),true);
    }catch(...){DeleteFileW(temp.c_str());throw;}
}
inline Location locate(const Locations& paths){
    if(!present(paths.pointer())){
        // A portable copy can travel with its data to a fresh account.
        if(!present(paths.standard().file()) && present(paths.portable().file())){
            // An EXE copied into the Python project must not adopt its data/notes.db.
            try{
                Database candidate(paths.portable().file(),true);
                candidate.validateNative();
                return paths.portable();
            }catch(const std::runtime_error&){
                return paths.standard();
            }
        }
        return paths.standard();
    }
    std::ifstream in(paths.pointer().c_str(),std::ios::binary|std::ios::ate);
    if(!in || in.tellg()<1 || in.tellg()>131072)throw std::runtime_error("无法读取数据目录配置。");
    std::string bytes((size_t)in.tellg(),0);
    in.seekg(0);
    if(!in.read(bytes.data(),bytes.size()) || bytes.find('\0')!=std::string::npos)
        throw std::runtime_error("数据目录配置已损坏。");
    auto parts=split(wide(bytes.c_str()),L'\n');
    if(parts.size()==1 && parts[0]==L"default")return paths.standard();
    if(parts.size()!=2 || (parts[0]!=L"portable" && parts[0]!=L"custom") ||
        PathIsRelativeW(parts[1].c_str()) || clean(parts[1]).empty())
        throw std::runtime_error("无法识别数据目录配置。");
    Location loc{parts[0]==L"portable"?DataMode::Portable:DataMode::Custom,clean(parts[1])};
    // Follow the EXE after a move, but let the installed copy keep using
    // the shared location while the original portable folder still exists.
    if(loc.mode==DataMode::Portable && !present(loc.file()) && present(paths.portable().file()))
        return paths.portable();
    return loc;
}
inline std::unique_ptr<Database> openLocation(const Location& loc,bool firstRun=false){
    bool create=firstRun && loc.mode==DataMode::Standard && !present(loc.file());
    if(create) ensureDir(loc.dir);
    if(!create && !present(loc.file()))
        throw std::runtime_error("找不到已保存的 notes.db，请连接原磁盘或重新指定目录。");
    auto result=std::make_unique<Database>(loc.file(),false,create);
    result->validateNative();
    return result;
}

inline void checkNoJournal(const Str& file){
    for(auto ext:{L"-wal",L"-shm",L"-journal"}){
        if(present(file+ext))throw std::runtime_error("目标目录中有数据库日志，请先关闭相关程序或换用空目录。");
    }
}
inline void checkExclusive(const Str& file){
    // A second path to our own database (junctions, hard links) also fails this check.
    HANDLE h=CreateFileW(file.c_str(),GENERIC_READ,0,nullptr,OPEN_EXISTING,0,nullptr);
    if(h==INVALID_HANDLE_VALUE)throw std::runtime_error("目标库正在使用中，或指向当前库。请换用其他目录。");
    CloseHandle(h);
}
inline void checkDestination(const Location& dest){
    const auto file=dest.file();
    if(!present(file)){checkNoJournal(file);return;}
    if(GetFileAttributesW(file.c_str())&(FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY))
        throw std::runtime_error("目标文件不是普通文件，请换用空目录。");
    checkExclusive(file);
    try {
        Database existing(file,true);
        existing.validateNative(true);
    }catch(...){
        throw std::runtime_error("目标 notes.db 不是可用的原生版数据库，已停止迁移。请选择其他目录。");
    }
}

// Only update the live handle after validation and durable publication of the
// location. The source remains untouched, even on cross-volume migrations.
inline Str migrate(const Locations& paths, Location& current, std::unique_ptr<Database>& live,
                   Location dest,bool archiveExisting){
    if(dest.dir.empty() || PathIsRelativeW(dest.dir.c_str()))throw std::runtime_error("无效的数据目录。");
    dest.dir=clean(dest.dir);
    if(dest.dir.empty())throw std::runtime_error("无效的数据目录。");
    if(lower(dest.dir)==lower(current.dir)){
        remember(paths,dest);current=std::move(dest);return {};
    }
    ensureDir(dest.dir);
    checkDestination(dest);
    Str file=dest.file(), temp=file+L".tmp-"+uniqueSuffix(),archive;
    bool archived=false,published=false;
    if(present(file)){
        if(!archiveExisting)throw std::runtime_error("目标已有 notes.db，未覆盖。");
        Str time=timestamp();
        std::replace(time.begin(),time.end(),L':',L'-');
        archive=dest.dir+L"\\notes-backup-"+time+L"-"+uniqueSuffix().substr(1,8)+L".db";
    }
    try {
        {
            Database staged(temp);
            live->copyTo(staged);
        }
        checkDestination(dest);
        if(!archive.empty()){
            // A read-only connection to a WAL database can leave sidecars.
            // Let SQLite checkpoint on close, never rename a DB without its pages.
            {Database prior(file,false,false);prior.validateNative(true);}
            checkExclusive(file);
            checkNoJournal(file);
            publish(file,archive);archived=true;
        }
        publish(temp,file);published=true;
        auto next=openLocation(dest);
        remember(paths,dest);
        current=std::move(dest);
        live.swap(next);
        return archive;
    }catch(...){
        // Roll back directory entries before cleaning up our staging file.
        if(published)publish(file,temp);
        if(archived)publish(archive,file);
        DeleteFileW(temp.c_str());
        throw;
    }
}
