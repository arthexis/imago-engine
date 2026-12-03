"""Supernal Library: immutable patterns and exact representation matching."""
import hashlib
import json
import sqlite3
from .ontology import identifier, Invalid, new_aspects
from .world import encode, Conflict

class Library:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=5)
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS patterns(id TEXT PRIMARY KEY, kind TEXT NOT NULL, defaults TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS assets(hash TEXT PRIMARY KEY, data BLOB NOT NULL);
        CREATE TABLE IF NOT EXISTS variants(pattern TEXT NOT NULL REFERENCES patterns(id), signature TEXT NOT NULL, role TEXT NOT NULL, style TEXT NOT NULL, hash TEXT NOT NULL REFERENCES assets(hash), provenance TEXT NOT NULL, license TEXT NOT NULL, PRIMARY KEY(pattern,signature,role,style));
        """)
    def close(self):
        self.db.close()
    def register_pattern(self, pattern, kind, defaults):
        identifier(pattern);identifier(kind)
        new_aspects(defaults)
        values=(pattern,kind,encode(defaults))
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO patterns VALUES(?,?,?)",values)
            if self.db.execute("SELECT * FROM patterns WHERE id=?",(pattern,)).fetchone()!=values:
                raise Conflict("immutable pattern; choose a new version")
    def instantiate(self,pattern,entity_id):
        identifier(pattern);identifier(entity_id)
        row=self.db.execute("SELECT kind,defaults FROM patterns WHERE id=?",(pattern,)).fetchone()
        if not row:
            raise Invalid("unknown pattern")
        return {"op":"create","id":entity_id,"kind":row[0],"properties":json.loads(row[1]),"pattern":pattern}
    def register_variant(self,pattern,signature,role,style,data,*,provenance,license):
        identifier(pattern);identifier(style)
        if role not in ("sprite","tile","animation","audio","examination"):
            raise Invalid("unsupported asset role")
        if not isinstance(data,bytes) or not 0<len(data)<=8*1024*1024:
            raise Invalid("invalid asset size")
        if not isinstance(signature,dict) or not signature or len(encode(signature))>4096:
            raise Invalid("invalid visible appearance signature")
        if not all(isinstance(x,str) and 0<len(x)<=512 for x in (provenance,license)):
            raise Invalid("provenance and license required")
        # Trusted authoring input only; actual image validation/promotion is later.
        digest=hashlib.sha256(data).hexdigest()
        key=(pattern,encode(signature),role,style)
        values=(*key,digest,provenance,license)
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO assets VALUES(?,?)",(digest,data))
            self.db.execute("INSERT OR IGNORE INTO variants VALUES(?,?,?,?,?,?,?)",values)
            if self.db.execute("SELECT * FROM variants WHERE pattern=? AND signature=? AND role=? AND style=?",key).fetchone()!=values:
                raise Conflict("immutable variant; choose a new signature or pattern version")
        return digest
    def lookup(self,pattern,signature,role,style):
        row=self.db.execute("SELECT hash,provenance,license FROM variants WHERE pattern=? AND signature=? AND role=? AND style=?",(pattern,encode(signature),role,style)).fetchone()
        return dict(zip(("hash","provenance","license"),row)) if row else None
    def asset(self,digest):
        row=self.db.execute("SELECT data FROM assets WHERE hash=?",(digest,)).fetchone()
        if not row or hashlib.sha256(row[0]).hexdigest()!=digest:
            raise Invalid("missing or corrupt asset")
        return row[0]
