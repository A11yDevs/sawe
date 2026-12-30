pragma user_version=1;
BEGIN TRANSACTION;
CREATE TABLE attempts (
  attempt_id   text primary key,
  operation_id text not null references operations(operation_id),
  number       integer not null,
  state        text not null,
  receipt      text,
  detail       text,
  created_at   real not null,
  updated_at   real not null,
  unique (operation_id, number)
);
INSERT INTO "attempts" VALUES('at_0e5e74fb072c487d8c06b48919f1b270','op_091007e867ed4a71912423724110351a',1,'submitted','{"execution": "at_0e5e74fb072c487d8c06b48919f1b270", "outcome": "succeeded"}',NULL,1798671704.7434976,1798671704.7464836);
INSERT INTO "attempts" VALUES('at_997e2ffc071e48cd9d2deabbe324aa76','op_ceccb7f21ecd458d94b215b8582b1563',1,'submitted','{"execution": "at_997e2ffc071e48cd9d2deabbe324aa76", "outcome": "succeeded"}',NULL,1798671704.7850146,1798671704.7877755);
CREATE TABLE events (
  id           integer primary key autoincrement,
  operation_id text not null references operations(operation_id),
  at           real not null,
  kind         text not null,
  detail       text
);
INSERT INTO "events" VALUES(1,'op_091007e867ed4a71912423724110351a',1798671704.7390554,'intended','{"target": "report", "resource": "demo-library/document/report", "profile": "documents"}');
INSERT INTO "events" VALUES(2,'op_091007e867ed4a71912423724110351a',1798671704.7435424,'attempt','{"attempt_id": "at_0e5e74fb072c487d8c06b48919f1b270", "number": 1}');
INSERT INTO "events" VALUES(3,'op_091007e867ed4a71912423724110351a',1798671704.7465923,'submitted','{"attempt_id": "at_0e5e74fb072c487d8c06b48919f1b270", "dispatch_id": "at_0e5e74fb072c487d8c06b48919f1b270"}');
INSERT INTO "events" VALUES(4,'op_091007e867ed4a71912423724110351a',1798671704.7539499,'associated','{"work_unit": "report", "reference": "demo-library/structure/f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6", "basis": "produced", "verified": true}');
INSERT INTO "events" VALUES(5,'op_091007e867ed4a71912423724110351a',1798671704.7540031,'observed','{"worker": {"status": "ended", "claimed": "succeeded"}, "delivery": {"status": "confirmed", "confirmed": ["f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6"], "associated": [], "consistent": []}, "objective": {"status": "proven", "effects": {"structure_available": true}, "missing": []}, "compliance": {"status": "compliant", "checks": {"executor": "satisfied", "authorization": "satisfied"}}, "snapshots": {"initial": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": null}, "delivered": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a"}, "current": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": "f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6"}}}');
INSERT INTO "events" VALUES(6,'op_091007e867ed4a71912423724110351a',1798671704.7540724,'worker_completed','"from observation"');
INSERT INTO "events" VALUES(7,'op_091007e867ed4a71912423724110351a',1798671704.7540867,'committed','"from observation"');
INSERT INTO "events" VALUES(8,'op_ceccb7f21ecd458d94b215b8582b1563',1798671704.781528,'intended','{"target": "report", "resource": "demo-library/document/report", "profile": "documents"}');
INSERT INTO "events" VALUES(9,'op_ceccb7f21ecd458d94b215b8582b1563',1798671704.7850568,'attempt','{"attempt_id": "at_997e2ffc071e48cd9d2deabbe324aa76", "number": 1}');
INSERT INTO "events" VALUES(10,'op_ceccb7f21ecd458d94b215b8582b1563',1798671704.7879562,'submitted','{"attempt_id": "at_997e2ffc071e48cd9d2deabbe324aa76", "dispatch_id": "at_997e2ffc071e48cd9d2deabbe324aa76"}');
INSERT INTO "events" VALUES(11,'op_dfd70ef9daee45a8ac2c73000578edbd',1798671704.793452,'adopted','{"dispatch_id": "seen"}');
INSERT INTO "events" VALUES(12,'op_dfd70ef9daee45a8ac2c73000578edbd',1798671704.7958655,'uncertain',NULL);
CREATE TABLE operations (
  operation_id  text primary key,
  operation_key text not null unique,
  capability    text not null,
  target        text not null,
  parameters    text not null default '{}',
  profile       text,
  resource      text,
  dispatch_id   text,
  authority_id  text,
  origin        text,
  expectation   text,
  observation   text,
  executor      text not null default '',
  domain        text,
  unit_id       text,
  state         text not null,
  attempt       integer not null default 0,
  receipt       text,
  detail        text,
  created_at    real not null,
  updated_at    real not null
);
INSERT INTO "operations" VALUES('op_091007e867ed4a71912423724110351a','a7226d778585e33d962c6e87252ca2f0bad1d746ab08d9b181eb87519eaa784c','extract_structure','report','{"snapshot": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": null}}','documents','demo-library/document/report','at_0e5e74fb072c487d8c06b48919f1b270',NULL,NULL,'{"effects": ["structure_available"], "snapshot": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": null}}','{"compliance": {"checks": {"authorization": "satisfied", "executor": "satisfied"}, "status": "compliant"}, "delivery": {"associated": [], "confirmed": ["f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6"], "consistent": [], "status": "confirmed"}, "objective": {"effects": {"structure_available": true}, "missing": [], "status": "proven"}, "snapshots": {"current": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": "f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6"}, "delivered": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a"}, "initial": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": null}}, "worker": {"claimed": "succeeded", "status": "ended"}}','local-demo','documents-demo','report','committed',1,'{"execution": "at_0e5e74fb072c487d8c06b48919f1b270", "outcome": "succeeded"}','receipt_received',1798671704.7384069,1798671704.7540789);
INSERT INTO "operations" VALUES('op_ceccb7f21ecd458d94b215b8582b1563','ffe68e180458685ec0e84d6537904a92efbf110ebe623b316b1e23d1c1144587','validate_structure','report','{"snapshot": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": "f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6"}}','documents','demo-library/document/report','at_997e2ffc071e48cd9d2deabbe324aa76',NULL,NULL,'{"effects": ["validated"], "snapshot": {"source": "b090d7f5b2db483fb0a4de86ab515f380e2636b57708e041a24476d46617c76a", "structure": "f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6"}}',NULL,'local-demo','documents-demo','report','submitted',1,'{"execution": "at_997e2ffc071e48cd9d2deabbe324aa76", "outcome": "succeeded"}','receipt_received',1798671704.7808559,1798671704.7877755);
INSERT INTO "operations" VALUES('op_dfd70ef9daee45a8ac2c73000578edbd','external:seen','extract_structure','report','{}','documents',NULL,'seen',NULL,'external','{"a": 1}',NULL,'local-demo','documents-demo','report','uncertain',0,NULL,NULL,1798671704.7930765,1798671704.7958252);
CREATE TABLE unit_references (
  domain      text not null,
  unit_id     text not null,
  namespace   text not null,
  kind        text not null,
  identifier  text not null,
  basis       text,
  source      text,
  verified    integer,
  locator     text,
  recorded_at real,
  updated_at  real not null,
  primary key (domain, unit_id, namespace, kind, identifier),
  foreign key (domain, unit_id) references units(domain, unit_id)
);
INSERT INTO "unit_references" VALUES('documents-demo','report','demo-library','structure','f1444c00bfd598ee08c78280f6e4c0b3e60b7cc56aa156c41522e14b682bb6d6','produced','op_091007e867ed4a71912423724110351a',1,NULL,1798671704.7538774,1798671704.7538774);
CREATE TABLE units (
  domain            text not null,
  unit_id           text not null,
  subject_namespace text not null,
  subject_kind      text not null,
  subject_id        text not null,
  goal              text not null,
  profile           text,
  locator           text,
  updated_at        real not null,
  primary key (domain, unit_id)
);
INSERT INTO "units" VALUES('documents-demo','report','demo-library','document','report','accessible_export','documents',NULL,1798671704.7783165);
CREATE INDEX operations_state on operations(state);
CREATE UNIQUE INDEX operations_active_resource on operations(resource)
  where resource is not null and origin is null and state in ('intended','submitted','uncertain');
CREATE INDEX work_units on units(updated_at);
CREATE INDEX unit_references_resource on unit_references(namespace, kind, identifier);
CREATE INDEX events_operation on events(operation_id, id);
COMMIT;
