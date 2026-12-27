------------------------------ MODULE Kernel ------------------------------
(* SEP-0003, prototype for Q2-B. One operation of the kernel, two actors and one rival for its resource: generation,
   attempts, revision, resource, calls and the recovery of a receipt. Written from IQ-01 to IQ-08. One action is one
   transaction, or one reading. Left out: authorization, a process that dies in a transaction, `failed`, a third actor. *)
EXTENDS Naturals, Sequences, FiniteSets, TLC
CONSTANTS Actors, MaxGeneration, MaxCalls, Out        \* Out: the guards that are taken out
Guards == {"begin_generation", "begin_attempt", "begin_resource", "release_generation", "release_attempt", "reopen_attempt",
           "reopen_resource", "reserve_resource", "revision", "last_attempt", "receipt", "one_call", "another_if_unsent"}
ASSUME Out \subseteq Guards /\ Actors # {}      \* a name that is no guard takes nothing out, and TLC would approve it
VARIABLES op, gen, att, calls, rival, who, bad,
          did                      \* the event that led here: a label, that no guard and no property reads
vars == <<op, gen, att, calls, rival, who, bad>>
On(g) == g \notin Out
Begun == {"started", "uncertain"}
Holds == {"intended", "submitted", "uncertain"}
Idle == [at |-> "idle", gen |-> 0, mine |-> 0, fresh |-> FALSE]
Active == att # <<>> /\ att[Len(att)] \in Begun
If(c, x) == IF c THEN {x} ELSE {}
Init == op = "none" /\ gen = 0 /\ att = <<>> /\ calls = <<>> /\ rival = FALSE /\ who = [a \in Actors |-> Idle] /\ bad = {} /\ did = <<"", "">>
(* Whoever writes makes old what the others read. *)
Wrote(a, w) == who' = [b \in Actors |-> IF b = a THEN w ELSE [who[b] EXCEPT !.fresh = FALSE]]
Read(a, w) == who' = [who EXCEPT ![a] = w]
Is(a, where) == who[a].at = where
Old(a) == who[a].gen # gen

Reserve(a) == /\ Is(a, "idle") /\ op = "none" /\ ~(rival /\ On("reserve_resource"))
              /\ op' = "intended" /\ gen' = 1 /\ Wrote(a, [Idle EXCEPT !.at = "held", !.gen = 1]) /\ bad' = bad \cup If(rival, "IQ04r")
              /\ UNCHANGED <<att, calls, rival>>
Same == UNCHANGED <<op, gen, att, calls, rival, bad>>
ReserveRefused(a) == Is(a, "idle") /\ op = "none" /\ rival /\ On("reserve_resource") /\ Read(a, Idle) /\ Same
Take(a) == Is(a, "idle") /\ op = "intended" /\ Read(a, [Idle EXCEPT !.at = "held", !.gen = gen]) /\ Same
Close(a) == Is(a, "idle") /\ op = "intended" /\ ~Active /\ op' = "not_committed" /\ Wrote(a, Idle) /\ UNCHANGED <<gen, att, calls, rival, bad>>
Reads(a) == Is(a, "idle") /\ op = "uncertain" /\ Read(a, [Idle EXCEPT !.at = "reader", !.mine = Len(att), !.fresh = TRUE]) /\ Same
Observe(a) == Is(a, "idle") /\ op # "none" /\ Wrote(a, Idle) /\ Same
MayReopen(a) == /\ Is(a, "idle") /\ op = "not_committed" /\ gen < MaxGeneration
                /\ On("reopen_attempt") => \A n \in DOMAIN att : att[n] # "started"
Reopen(a) == /\ MayReopen(a) /\ ~(rival /\ On("reopen_resource"))
             /\ op' = "intended" /\ gen' = gen + 1 /\ Wrote(a, [Idle EXCEPT !.at = "held", !.gen = gen + 1])
             /\ bad' = bad \cup If(rival, "IQ04r") /\ UNCHANGED <<att, calls, rival>>
ReopenRefused(a) == MayReopen(a) /\ rival /\ On("reopen_resource") /\ Read(a, Idle) /\ Same
Complete(a) == Is(a, "idle") /\ op = "submitted" /\ op' = "worker_completed" /\ Wrote(a, Idle) /\ UNCHANGED <<gen, att, calls, rival, bad>>
Known == On("one_call") /\ (\E n \in DOMAIN calls : On("another_if_unsent") => calls[n] # "unsent")
MayCall(a) == Is(a, "idle") /\ op \in {"submitted", "worker_completed"}
CallKnown(a) == MayCall(a) /\ Known /\ Read(a, Idle) /\ Same
Call(a) == /\ MayCall(a) /\ ~Known /\ Len(calls) < MaxCalls /\ calls' = Append(calls, "begun")
           /\ Wrote(a, [Idle EXCEPT !.at = "caller", !.mine = Len(calls) + 1]) /\ UNCHANGED <<op, gen, att, rival, bad>>
Refuse(a) == Is(a, "held") /\ Read(a, [who[a] EXCEPT !.at = "closing"]) /\ Same
MayBegin(a) == /\ op = "intended" /\ (On("begin_attempt") => ~Active) /\ (On("begin_generation") => ~Old(a)) /\ (On("begin_resource") => ~rival)
Begin(a) == /\ Is(a, "held") /\ MayBegin(a) /\ att' = Append(att, "started")
            /\ Wrote(a, [who[a] EXCEPT !.at = "started", !.mine = Len(att) + 1])
            /\ bad' = bad \cup If(Old(a), "IQ03b") \cup If(rival, "IQ04r") /\ UNCHANGED <<op, gen, calls, rival>>
BeginRefused(a) == Is(a, "held") /\ ~MayBegin(a) /\ Read(a, [who[a] EXCEPT !.at = "closing"]) /\ Same
MayRelease(a) == op = "intended" /\ (On("release_attempt") => ~Active) /\ (On("release_generation") => ~Old(a))
Release(a) == /\ Is(a, "closing") /\ MayRelease(a) /\ op' = "not_committed" /\ Wrote(a, Idle)
              /\ bad' = bad \cup If(Old(a), "IQ03c") /\ UNCHANGED <<gen, att, calls, rival>>
ReleaseRefused(a) == Is(a, "closing") /\ ~MayRelease(a) /\ Read(a, Idle) /\ Same
Finish(a, o) == /\ Is(a, "started") /\ op = "intended" /\ att' = [att EXCEPT ![who[a].mine] = o] /\ Wrote(a, Idle)
                /\ op' = IF o = "uncertain" /\ ~On("receipt") THEN "submitted" ELSE o
                /\ bad' = bad \cup If(Old(a), "IQ03o") /\ UNCHANGED <<gen, calls, rival>>
Decisions == {<<"settle", "not_committed", "not_committed">>, <<"give_up", "abandoned", "uncertain">>, <<"recover", "submitted", "submitted">>}
MayDecide(a) == op = "uncertain" /\ (On("revision") => who[a].fresh) /\ (On("last_attempt") => who[a].mine = Len(att))
Decide(a, d) == /\ Is(a, "reader") /\ MayDecide(a) /\ op' = d[2] /\ att' = [att EXCEPT ![who[a].mine] = d[3]] /\ Wrote(a, Idle)
                /\ bad' = bad \cup If(~who[a].fresh, "IQ05") \cup If(who[a].mine # Len(att), "IQ01") /\ UNCHANGED <<gen, calls, rival>>
DecideRefused(a, d) == Is(a, "reader") /\ ~MayDecide(a) /\ Read(a, Idle) /\ Same
Told(a, o) == Is(a, "caller") /\ calls' = [calls EXCEPT ![who[a].mine] = o] /\ Wrote(a, Idle) /\ UNCHANGED <<op, gen, att, rival, bad>>
RivalEnds == rival /\ rival' = FALSE /\ UNCHANGED <<op, gen, att, calls, who, bad>>
RivalTakes == ~rival /\ rival' = TRUE /\ UNCHANGED <<op, gen, att, calls, who, bad>>   \* reserved if it is free, adopted if not
RivalRefused == ~rival /\ op \in Holds /\ UNCHANGED vars
Did(a, e) == did' = <<a, e>>
Next == \/ \E a \in Actors :
           \/ Reserve(a) /\ Did(a, "reserve")
           \/ ReserveRefused(a) /\ Did(a, "reserve_refused")
           \/ Take(a) /\ Did(a, "take")
           \/ Close(a) /\ Did(a, "close")
           \/ Reads(a) /\ Did(a, "read")
           \/ Observe(a) /\ Did(a, "observe")
           \/ Reopen(a) /\ Did(a, "reopen")
           \/ ReopenRefused(a) /\ Did(a, "reopen_refused")
           \/ Complete(a) /\ Did(a, "complete")
           \/ CallKnown(a) /\ Did(a, "call_known")
           \/ Call(a) /\ Did(a, "call")
           \/ Refuse(a) /\ Did(a, "refuse")
           \/ Begin(a) /\ Did(a, "begin")
           \/ BeginRefused(a) /\ Did(a, "begin_refused")
           \/ Release(a) /\ Did(a, "release")
           \/ ReleaseRefused(a) /\ Did(a, "release_refused")
           \/ \E o \in {"submitted", "not_committed", "uncertain"} : Finish(a, o) /\ Did(a, o)
           \/ \E d \in Decisions : \/ Decide(a, d) /\ Did(a, d[1])
                                   \/ DecideRefused(a, d) /\ Did(a, d[1] \o "_refused")
           \/ \E o \in {"answered", "doubt", "unsent"} : Told(a, o) /\ Did(a, "call_" \o o)
        \/ RivalEnds /\ Did("R", "end")
        \/ RivalTakes /\ Did("R", IF op \in Holds THEN "adopt" ELSE "reserve")
        \/ RivalRefused /\ Did("R", "reserve_refused")
Spec == Init /\ [][Next]_<<vars, did>>
(* A state is the same whatever led to it. With this VIEW nothing that is checked may read `did`. *)
View == vars
(* Under ACTION_CONSTRAINT: it tells each transition, and keeps none out. *)
Edge == PrintT(ToString(<<"EDGE", op, gen, att, calls, rival, who, bad, did', op', gen', att', calls', rival', who', bad'>>))
Fair == Spec /\ \A a \in Actors : WF_vars(Refuse(a) \/ Begin(a) \/ BeginRefused(a))
IQ01 == "IQ01" \notin bad
IQ02 == Cardinality({n \in DOMAIN att : att[n] \in Begun \cup {"submitted"}}) <= 1
IQ03_Begins == "IQ03b" \notin bad
IQ03_Releases == "IQ03c" \notin bad
IQ03_Outcome == "IQ03o" \notin bad
IQ04_Taken == "IQ04r" \notin bad
IQ04_Closed == op = "not_committed" => \A n \in DOMAIN att : att[n] \notin Begun
IQ05 == "IQ05" \notin bad
IQ07 == op \in {"submitted", "worker_completed"} => \E n \in DOMAIN att : att[n] = "submitted"
IQ08 == Cardinality({n \in DOMAIN calls : calls[n] # "unsent"}) <= 1
(* `observe` is always possible, so TLC never sees a deadlock here: what is asked is that nobody can do anything else. *)
Moves(a) == \/ Reserve(a) \/ Take(a) \/ Close(a) \/ Reads(a) \/ Reopen(a) \/ Complete(a) \/ Call(a) \/ Refuse(a) \/ Begin(a)
            \/ BeginRefused(a) \/ Release(a) \/ ReleaseRefused(a) \/ (\E o \in {"submitted", "not_committed", "uncertain"} : Finish(a, o))
            \/ (\E d \in Decisions : Decide(a, d) \/ DecideRefused(a, d)) \/ (\E o \in {"answered", "doubt", "unsent"} : Told(a, o))
Rest == \/ op = "worker_completed" \/ op = "abandoned" \/ (op = "none" /\ rival)
        \/ (op = "not_committed" /\ (rival \/ gen = MaxGeneration))
OnlyKnownRests == (\A a \in Actors : ~ENABLED Moves(a)) => Rest

(* Each has to be broken: what is admissible does happen. *)
Never_LastReceipt == ~(gen = MaxGeneration /\ op = "submitted")
Never_LastBegins == ~(gen = MaxGeneration /\ att # <<>> /\ att[Len(att)] = "started")
Never_AnotherCall == calls # <<"unsent", "answered">>
Never_Recovers == did[2] # "recover"
(* Only under Fair: whoever was checked is answered, maybe with a refusal. Not that the work ends. *)
IsAnswered == \A a \in Actors : (who[a].at = "held") ~> (who[a].at # "held")
=============================================================================
