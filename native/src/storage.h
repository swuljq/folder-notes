#pragma once
#include <winsqlite/winsqlite3.h>
#include <fstream>
#include <stdexcept>
#include <algorithm>
#include <vector>
#include <string>
#include <memory>
using Str = std::wstring;
using std::vector;
using std::to_wstring;

Str trim(const Str& s) {
    auto i=s.find_first_not_of(L" \r\n\t");
    return i==Str::npos ? L"" : s.substr(i,s.find_last_not_of(L" \r\n\t")-i+1);
}
Str lower(Str s) {
    if (!s.empty()) CharLowerBuffW(s.data(),(DWORD)s.size());
    return s;
}
std::string utf8(const Str& s) {
    int n=WideCharToMultiByte(CP_UTF8,0,s.c_str(),-1,nullptr,0,nullptr,nullptr);
    std::string out(n,0);
    WideCharToMultiByte(CP_UTF8,0,s.c_str(),-1,out.data(),n,nullptr,nullptr);
    if (n) out.pop_back();
    return out;
}
Str wide(const char* s) {
    int n=MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s,-1,nullptr,0);
    if (!n) throw std::runtime_error("Invalid UTF-8");
    Str out(n,0);
    MultiByteToWideChar(CP_UTF8,0,s,-1,out.data(),n);
    out.pop_back();
    return out;
}
Str clean(Str path) {
    path=trim(path);
    if(path.size()>1 && path.front()=='"' && path.back()=='"') path=path.substr(1,path.size()-2);
    if(path.empty()) return {};
    if(path.size()==2 && path[1]==':') path+=L"\\";
    wchar_t buf[32768];
    DWORD n=GetFullPathNameW(path.c_str(),32768,buf,nullptr);
    if(!n || n>=32768) return {};
    path=buf;
    while(path.size()>3 && path.back()=='\\') path.pop_back();
    return path;
}
Str base(const Str& path) {
    return path.size()<=3 ? path : path.substr(path.find_last_of(L"\\/")+1);
}
bool directory(const Str& path) {
    auto attr=GetFileAttributesW(path.c_str());
    return attr!=INVALID_FILE_ATTRIBUTES && (attr&FILE_ATTRIBUTE_DIRECTORY);
}
Str timestamp() {
    SYSTEMTIME t; GetLocalTime(&t);
    wchar_t buf[48];
    swprintf_s(buf,L"%04u-%02u-%02u %02u:%02u:%02u",t.wYear,t.wMonth,t.wDay,t.wHour,t.wMinute,t.wSecond);
    return buf;
}
vector<Str> split(const Str& s, wchar_t sep=',') {
    vector<Str> v;
    for(size_t i=0;i<s.size();) {
        size_t end=s.find(sep,i);
        Str x=trim(s.substr(i,end-i));
        if(!x.empty()) v.push_back(x);
        if(end==Str::npos) break;
        i=end+1;
    }
    return v;
}
struct Note {
    Str path,title,content,color=L"#3B82F6",tags,created,updated;
    Str name() const { return title.empty()?base(path):title; }
};
struct Settings {
    int delay=220,width=360,opacity=96;
    bool dark=true,enabled=true;
    Str hotkey=L"Ctrl+Alt+N";
};

class Statement {
    sqlite3_stmt* stmt=nullptr;
    sqlite3* db;
    void check(int rc) {
        if(rc!=SQLITE_OK && rc!=SQLITE_DONE && rc!=SQLITE_ROW)
            throw std::runtime_error(sqlite3_errmsg(db));
    }
public:
    explicit Statement(sqlite3* d,const char* sql):db(d) {
        check(sqlite3_prepare_v2(db,sql,-1,&stmt,nullptr));
    }
    Statement(const Statement&)=delete;
    ~Statement(){sqlite3_finalize(stmt);}
    void bind(int i,const Str& s) {check(sqlite3_bind_text16(stmt,i,s.c_str(),-1,SQLITE_TRANSIENT));}
    bool step(){int rc=sqlite3_step(stmt); check(rc); return rc==SQLITE_ROW;}
    Str get(int i) {
        auto p=static_cast<const wchar_t*>(sqlite3_column_text16(stmt,i));
        return p?p:L"";
    }
    int num(int i){return sqlite3_column_int(stmt,i);}
    Note note(){return {get(0),get(1),get(2),get(3),get(4),get(5),get(6)};}
};

class Database {
    std::unique_ptr<sqlite3,decltype(&sqlite3_close)> handle{nullptr,sqlite3_close};
    sqlite3* db=nullptr;
    void exec(const char* sql) {
        if(sqlite3_exec(db,sql,nullptr,nullptr,nullptr)!=SQLITE_OK)
            throw std::runtime_error(sqlite3_errmsg(db));
    }
public:
    explicit Database(const Str& file,bool readOnly=false,bool create=true) {
        int rc=sqlite3_open_v2(utf8(file).c_str(),&db,readOnly?SQLITE_OPEN_READONLY:
            (create?SQLITE_OPEN_CREATE:0)|SQLITE_OPEN_READWRITE,nullptr);
        handle.reset(db);
        if(rc!=SQLITE_OK) throw std::runtime_error("Cannot open database");
        sqlite3_busy_timeout(db,2500);
        exec("PRAGMA cache_size=-384;PRAGMA trusted_schema=OFF;");
        if(!readOnly && sqlite3_db_readonly(db,"main")!=0)
            throw std::runtime_error("数据库只读，请检查目录权限。");
        if(!readOnly && create) exec(
            "CREATE TABLE IF NOT EXISTS notes(path TEXT PRIMARY KEY,display_path TEXT NOT NULL,"
            "title TEXT NOT NULL,content TEXT NOT NULL,color TEXT NOT NULL,tags TEXT NOT NULL,"
            "created_at TEXT NOT NULL,updated_at TEXT NOT NULL);"
            "CREATE TABLE IF NOT EXISTS preferences(id INTEGER PRIMARY KEY,delay INTEGER,width INTEGER,"
            "opacity INTEGER,dark INTEGER,enabled INTEGER,hotkey TEXT)");
    }
    void validateNative(bool full=false) {
        // Prepare both queries without loading any note bodies into memory.
        Statement notes(db,"SELECT path,display_path,title,content,color,tags,created_at,updated_at FROM notes LIMIT 0");
        load();
        if(full) {
            Statement check(db,"PRAGMA quick_check");
            if(!check.step() || check.get(0)!=L"ok")
                throw std::runtime_error("数据库完整性检查失败。");
        }
    }
    void copyTo(Database& dest) {
        // SQLite's backup API includes committed WAL pages and copies all tables.
        auto b=sqlite3_backup_init(dest.db,"main",db,"main");
        if(!b) throw std::runtime_error(sqlite3_errmsg(dest.db));
        int rc=sqlite3_backup_step(b,-1);
        int done=sqlite3_backup_finish(b);
        if(rc!=SQLITE_DONE || done!=SQLITE_OK)
            throw std::runtime_error("复制数据库失败，请检查剩余空间和文件占用。");
        dest.exec("PRAGMA journal_mode=DELETE");
        dest.validateNative(true);
    }
    Settings load() {
        Statement q(db,"SELECT delay,width,opacity,dark,enabled,hotkey FROM preferences WHERE id=1");
        if(!q.step()) return {};
        return {std::clamp(q.num(0),80,1500),std::clamp(q.num(1),240,560),
            std::clamp(q.num(2),10,100),bool(q.num(3)),bool(q.num(4)),q.get(5)};
    }
    void save(const Settings& s) {
        Statement q(db,"INSERT OR REPLACE INTO preferences VALUES(1,?,?,?,?,?,?)");
        q.bind(1,to_wstring(s.delay)); q.bind(2,to_wstring(s.width)); q.bind(3,to_wstring(s.opacity));
        q.bind(4,s.dark?L"1":L"0"); q.bind(5,s.enabled?L"1":L"0"); q.bind(6,s.hotkey); q.step();
    }
    Note find(const Str& path) {
        Statement q(db,"SELECT display_path,title,content,color,tags,created_at,updated_at FROM notes WHERE path=?");
        q.bind(1,lower(clean(path))); return q.step()?q.note():Note{};
    }
    vector<Note> all() {
        Statement q(db,"SELECT display_path,title,content,color,tags,created_at,updated_at FROM notes ORDER BY updated_at DESC");
        vector<Note> v; while(q.step()) v.push_back(q.note());
        return v;
    }
    void put(Note n,bool importing=false) {
        n.path=clean(n.path);
        if(n.path.empty() || trim(n.content).empty()) throw std::runtime_error("Invalid note");
        if(!importing || n.updated.empty()) n.updated=timestamp();
        if(n.created.empty()) n.created=n.updated;
        Statement q(db,"INSERT INTO notes(path,display_path,title,content,color,tags,created_at,updated_at)"
            " VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(path) DO UPDATE SET display_path=excluded.display_path,"
            "title=excluded.title,content=excluded.content,color=excluded.color,tags=excluded.tags,updated_at=excluded.updated_at");
        q.bind(1,lower(n.path));q.bind(2,n.path);q.bind(3,n.title);q.bind(4,n.content);
        q.bind(5,n.color);q.bind(6,n.tags);q.bind(7,n.created);q.bind(8,n.updated);q.step();
    }
    void erase(const Str& path) {
        Statement q(db,"DELETE FROM notes WHERE path=?");q.bind(1,lower(clean(path)));q.step();
    }
    void relocate(const Str& old,const Str& dest) {
        Str path=clean(dest);
        if(path.empty()) throw std::runtime_error("Invalid path");
        Statement q(db,"UPDATE notes SET path=?,display_path=?,updated_at=? WHERE path=?");
        q.bind(1,lower(path));q.bind(2,path);q.bind(3,timestamp());q.bind(4,lower(old));q.step();
    }
    void exportFile(const Str& file) {
        Statement q(db,"SELECT json_object('path',path,'display_path',display_path,'title',title,"
            "'content',content,'color',color,'tags',tags,'created_at',created_at,'updated_at',updated_at) FROM notes");
        Str temp=file+L".tmp-"+to_wstring(GetCurrentProcessId());
        std::ofstream f(temp.c_str(),std::ios::binary);
        f<<"{\"version\":1,\"exported_at\":\""<<utf8(timestamp())<<"\",\"notes\":[";
        bool first=true;
        while(q.step()){if(!first) f<<","; first=false; f<<"\n"<<utf8(q.get(0));}
        f<<"]}\n";f.close();
        if(!f || !MoveFileExW(temp.c_str(),file.c_str(),MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH))
            throw std::runtime_error("Cannot save backup");
    }
    vector<Note> readFile(const Str& file) {
        if(lower(file.substr(file.find_last_of('.')+1))==L"db") return Database(file,true).all();
        std::ifstream in(file.c_str(),std::ios::binary|std::ios::ate);
        if(!in || in.tellg()<1 || in.tellg()>64*1024*1024) throw std::runtime_error("Invalid or oversized backup");
        std::string text((size_t)in.tellg(),0);
        in.seekg(0); if(!in.read(text.data(),text.size())) throw std::runtime_error("Read failed");
        Str doc=wide(text.c_str()); if(!doc.empty() && doc[0]==0xfeff) doc.erase(0,1);
        Statement q(db,"SELECT coalesce(json_extract(value,'$.display_path'),json_extract(value,'$.path')),"
            "json_extract(value,'$.title'),json_extract(value,'$.content'),coalesce(json_extract(value,'$.color'),'#3B82F6'),"
            "json_extract(value,'$.tags'),json_extract(value,'$.created_at'),json_extract(value,'$.updated_at') "
            "FROM json_each(?1,CASE WHEN json_type(?1)='array' THEN '$' ELSE '$.notes' END) WHERE type='object'");
        q.bind(1,doc);
        vector<Note> v; while(q.step()) v.push_back(q.note());
        return v;
    }
    int merge(const vector<Note>& notes,bool overwrite) {
        int count=0;
        exec("BEGIN IMMEDIATE");
        try {
            for(auto& n:notes) {
                if(!overwrite && !find(n.path).path.empty()) continue;
                put(n,true); ++count;
            }
            exec("COMMIT");
        } catch(...) {exec("ROLLBACK");throw;}
        return count;
    }
    void shrink(){sqlite3_db_release_memory(db);}
};
