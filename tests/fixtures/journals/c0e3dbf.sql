-- Schema written by c0e3dbf, with the columns of managed observation.
CREATE TABLE operations (
  operation_id  text primary key,
  operation_key text not null unique,
  capability    text not null,
  target        text not null,
  parameters    text not null default '{}',
  profile       text,
  worktree      text,
  task          text,
  dispatch_id   text,
  authority_id  text,
  origin        text,
  run_id        text,
  expectation   text,
  observation   text,
  state         text not null,
  attempt       integer not null default 0,
  receipt       text,
  detail        text,
  created_at    real not null,
  updated_at    real not null
);
CREATE INDEX operations_state on operations(state);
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
CREATE TABLE work_units (
  unit_id      text primary key,
  repository   text not null,
  issue        integer,
  pr           integer,
  pr_basis     text,
  profile      text,
  refs         text not null default '[]',
  updated_at   real not null
);
CREATE TABLE events (
  id           integer primary key autoincrement,
  operation_id text not null references operations(operation_id),
  at           real not null,
  kind         text not null,
  detail       text
);
CREATE INDEX events_operation on events(operation_id, id);
CREATE UNIQUE INDEX operations_active_worktree on operations(worktree) where worktree is not null and state in ('intended','submitted','uncertain');
