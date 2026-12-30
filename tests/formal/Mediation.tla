----------------------------- MODULE Mediation -----------------------------
(* SEP-0004 section 4 and E3a: one request by name. It observes, judges and records, while others record, the policy changes
   and the world does too. Written by hand from the specification, and not from `mediation.py`: the tests of `sawe.mediation` are
   what tie the code to it. `Out` has the guards that are taken out. What is asked may need another record first (`Prepare`): it is made on
   what was judged, and all is judged again. The policy and the world are not under the revision, and the two Gap say so: each
   may change between the judgement and the record. *)
EXTENDS Naturals, FiniteSets, TLC
CONSTANTS MaxRevision, Out
Guards == {"machine", "policy", "revision", "unknown", "sensitive", "bound", "rejudge", "prepared"}
ASSUME Out \subseteq Guards
VARIABLES op, rev, readable, policy, world, pc, action, seen, changed, prep, bad
vars == <<op, rev, readable, policy, world, pc, action, seen, changed, prep, bad>>
On(g) == g \notin Out
States == {"submitted", "uncertain", "committed"}
None == [op |-> "none", rev |-> 0, world |-> 0, policy |-> FALSE]
Admits(s) == s \in {"submitted", "uncertain"}
Init == /\ op = "submitted" /\ rev = 0 /\ readable \in BOOLEAN /\ policy \in BOOLEAN /\ world = 0 /\ pc = "idle"
        /\ action = "none" /\ seen = None /\ changed = 0 /\ prep = 0 /\ bad = {}
If(c, x) == IF c THEN {x} ELSE {}
(* The others. *)
Other == /\ rev < MaxRevision /\ rev' = rev + 1 /\ op' \in {s \in States : op # "committed" /\ s # op}
         /\ UNCHANGED <<readable, policy, world, pc, action, seen, changed, prep, bad>>
Policy == policy' = ~policy /\ UNCHANGED <<op, rev, readable, world, pc, action, seen, changed, prep, bad>>
Reach == readable' = ~readable /\ UNCHANGED <<op, rev, policy, world, pc, action, seen, changed, prep, bad>>
World == world = 0 /\ world' = 1 /\ UNCHANGED <<op, rev, readable, policy, pc, action, seen, changed, prep, bad>>
(* The mediation. *)
Ask(a) == /\ pc = "idle" /\ pc' = "observe" /\ action' = a /\ changed' = 0 /\ prep' = 0 /\ seen' = None
          /\ UNCHANGED <<op, rev, readable, policy, world, bad>>
Refuse == pc' = "idle" /\ seen' = None /\ action' = "none" /\ UNCHANGED <<op, rev, readable, policy, world, changed, prep, bad>>
Human == pc = "observe" /\ action = "sensitive" /\ On("sensitive") /\ Refuse
Observe == /\ pc = "observe" /\ (action = "local" \/ ~On("sensitive"))
           /\ seen' = [op |-> IF readable THEN op ELSE "unknown", rev |-> rev, world |-> world, policy |-> FALSE]
           /\ pc' = "judge" /\ UNCHANGED <<op, rev, readable, policy, world, action, changed, prep, bad>>
Admitted == ~On("machine") \/ Admits(seen.op) \/ (seen.op = "unknown" /\ ~On("unknown"))
Judge == /\ pc = "judge" /\ Admitted /\ (policy \/ ~On("policy")) /\ pc' = "act" /\ seen' = [seen EXCEPT !.policy = policy]
         /\ UNCHANGED <<op, rev, readable, policy, world, action, changed, prep, bad>>
No == pc = "judge" /\ (~Admitted \/ (~policy /\ On("policy"))) /\ Refuse
Wrong == If(seen.op = "unknown", "unknown") \cup If(seen.rev # rev, "stale") \cup If(~Admits(op), "closed")
         \cup If(~seen.policy, "policy") \cup If(action = "sensitive", "outside")
         \cup If(~policy, "GapPolicy") \cup If(world # seen.world, "GapWorld")
Writes == pc = "act" /\ rev < MaxRevision /\ (seen.rev = rev \/ ~On("revision")) /\ rev' = rev + 1 /\ bad' = bad \cup Wrong
Record == /\ Writes /\ op' \in {op, "committed"} /\ pc' = "done"
          /\ UNCHANGED <<readable, policy, world, action, seen, changed, prep>>
Prepare == /\ Writes /\ (prep = 0 \/ ~On("prepared")) /\ prep < 2 /\ prep' = prep + 1 /\ op' = op
           /\ pc' = (IF On("rejudge") THEN "observe" ELSE "reread")
           /\ UNCHANGED <<readable, policy, world, action, seen, changed>>
(* Only without `rejudge`: it reads the revision again after its own record, and goes on with what was judged before. *)
Reread == /\ pc = "reread" /\ seen' = [seen EXCEPT !.rev = rev] /\ pc' = "act"
          /\ UNCHANGED <<op, rev, readable, policy, world, action, changed, prep, bad>>
Stale == pc = "act" /\ seen.rev # rev /\ On("revision")
Again == /\ Stale /\ changed < 2 /\ (changed = 0 \/ ~On("bound")) /\ changed' = changed + 1 /\ pc' = "observe"
         /\ UNCHANGED <<op, rev, readable, policy, world, action, seen, prep, bad>>
Meanwhile == Stale /\ changed >= 1 /\ On("bound") /\ Refuse
Next == \/ Other \/ Policy \/ Reach \/ World \/ (\E a \in {"local", "sensitive"} : Ask(a)) \/ Human \/ Observe \/ Judge \/ No
        \/ Record \/ Prepare \/ Reread \/ Again \/ Meanwhile
Spec == Init /\ [][Next]_vars
TypeOK == op \in States /\ rev \in 0..MaxRevision /\ pc \in {"idle", "observe", "judge", "act", "reread", "done"}
NoUnknown == "unknown" \notin bad
NoStale == "stale" \notin bad
NoClosed == "closed" \notin bad
NoPolicy == "policy" \notin bad
NoOutside == "outside" \notin bad
Bounded == changed <= 1
PreparedOnce == prep <= 1
(* Asked to be violated: that something is done; also after a change; after a record of its own; and what is left open. *)
NeverDone == pc # "done"
NeverAgain == ~(pc = "done" /\ changed = 1)
NeverPrepared == ~(pc = "done" /\ prep = 1 /\ changed = 1)
NeverHuman == action # "sensitive"
GapPolicy == "GapPolicy" \notin bad
GapWorld == "GapWorld" \notin bad
=============================================================================
