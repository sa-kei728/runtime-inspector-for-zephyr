BEGIN TRANSACTION;
CREATE TABLE layouts (id INTEGER PRIMARY KEY, run INTEGER NOT NULL, kind TEXT NOT NULL, names TEXT NOT NULL);
INSERT INTO "layouts" VALUES(1,1,'threads','[["threads","0x20000430","net","cpu_percent"],["threads","0x20000430","net","priority"],["threads","0x20000430","net","stack_size"],["threads","0x20000430","net","stack_used"]]');
INSERT INTO "layouts" VALUES(2,1,'metrics','[["heap","0x1000","0x1000","free"],["heap","0x1000","0x1000","most_used"],["heap","0x1000","0x1000","used"],["stats","0x3000","sensor","reads"]]');
INSERT INTO "layouts" VALUES(3,1,'threads','[["threads","0x1","idle","cpu_percent"],["threads","0x1","idle","priority"],["threads","0x1","idle","stack_size"],["threads","0x1","idle","stack_used"],["threads","0x20000430","net","cpu_percent"],["threads","0x20000430","net","priority"],["threads","0x20000430","net","stack_size"],["threads","0x20000430","net","stack_used"]]');
CREATE TABLE looks (
    id INTEGER PRIMARY KEY, layout INTEGER NOT NULL, time INTEGER NOT NULL, data TEXT NOT NULL,
    missing_since INTEGER, missing_because TEXT
);
INSERT INTO "looks" VALUES(1,1,1798365958438,'[null,0,1000,250]',NULL,NULL);
INSERT INTO "looks" VALUES(2,2,1798365958438,'[300,200,100,5]',NULL,NULL);
INSERT INTO "looks" VALUES(3,3,1798365958490,'[90.0,0,1000,250,10.0,0,1000,250]',NULL,NULL);
INSERT INTO "looks" VALUES(4,2,1798365958490,'[300,200,300,9]',NULL,NULL);
CREATE TABLE runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    address TEXT NOT NULL, fw TEXT NOT NULL, board TEXT NOT NULL, zephyr TEXT NOT NULL,
    beat_time INTEGER NOT NULL, uptime_ms REAL NOT NULL
);
INSERT INTO "runs" VALUES(1,'127.0.0.1:42641','0.1.0','qemu_cortex_m3','4.5.1',1798365958490,2000.0);
CREATE INDEX layouts_of_run ON layouts (run, kind);
CREATE INDEX looks_over_time ON looks (layout, time);
CREATE INDEX gaps ON looks (layout) WHERE missing_since IS NOT NULL;
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('runs',1);
COMMIT;
PRAGMA user_version = 1;
