------------------------------ MODULE Kernel ------------------------------
(* SEP-0003, Q2-B. One operation of the kernel, two actors and one rival for its resource: generation, attempts, revision,
   resource, calls and the recovery of a receipt. Written from IQ-01 to IQ-08 of the SEP, and not from the journal. One
   action is one transaction, or one reading: that it is so in the code is what `test_kernel_orders` looks at.
   Left out: a third actor, a second effect or execution, a process that dies in a transaction, a defect of SQLite, the
   authorization, capacity and executor, `failed`, an operation abandoned after its worker ended, and a dispatch that is
   already of another operation. *)
EXTENDS Naturals, Sequences, FiniteSets, TLC
CONSTANTS Actors, MaxGeneration, MaxCalls,
          Out,                     \* the guards that are taken out, by name
          Undeclared               \* the rests that are taken out of those that are declared, by name
Guards == {"begin_generation", "begin_attempt", "begin_resource", "release_generation", "release_attempt", "reopen_attempt",
           "reopen_resource", "reserve_resource", "revision", "last_attempt", "receipt", "one_call", "another_if_unsent"}
Rests == {"completed", "abandoned", "taken", "exhausted"}
(* A name that is no guard takes nothing out, and nobody does nothing: TLC would approve both. *)
ASSUME Out \subseteq Guards /\ Undeclared \subseteq Rests /\ Actors # {}
VARIABLES op, gen, att, calls,     \* what the journal keeps
          rival,                   \* whether another operation holds the resource
          who,                     \* what each actor knows: where it is, its generation, its attempt or call, and whether
                                   \* nothing was recorded since it read
          bad,                     \* what a step did that must not be done, for the properties of a step
          did                      \* <<actor, event, why it was refused>>: a label. No guard, invariant, rest or property
                                   \* of progress reads it; a witness may, and is then asked without VIEW
vars == <<op, gen, att, calls, rival, who, bad>>
On(g) == g \notin Out
Begun == {"started", "uncertain"}
Holds == {"intended", "submitted", "uncertain"}
Idle == [at |-> "idle", gen |-> 0, mine |-> 0, fresh |-> FALSE]
Active == att # <<>> /\ att[Len(att)] \in Begun
If(c, x) == IF c THEN {x} ELSE {}
Init == op = "none" /\ gen = 0 /\ att = <<>> /\ calls = <<>> /\ rival = FALSE /\ who = [a \in Actors |-> Idle] /\ bad = {}
        /\ did = <<"", "", "">>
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
WhyNotBegin(a) == IF On("begin_generation") /\ Old(a) THEN "generation" ELSE IF op # "intended" THEN "state"
                  ELSE IF On("begin_attempt") /\ Active THEN "attempt" ELSE "resource"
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
WhyNotDecide(a) == IF On("revision") /\ ~who[a].fresh THEN "revision" ELSE IF op # "uncertain" THEN "state" ELSE "attempt"
Decide(a, d) == /\ Is(a, "reader") /\ MayDecide(a) /\ op' = d[2] /\ att' = [att EXCEPT ![who[a].mine] = d[3]] /\ Wrote(a, Idle)
                /\ bad' = bad \cup If(~who[a].fresh, "IQ05") \cup If(who[a].mine # Len(att), "IQ01") /\ UNCHANGED <<gen, calls, rival>>
DecideRefused(a, d) == Is(a, "reader") /\ ~MayDecide(a) /\ Read(a, Idle) /\ Same
Told(a, o) == Is(a, "caller") /\ calls' = [calls EXCEPT ![who[a].mine] = o] /\ Wrote(a, Idle) /\ UNCHANGED <<op, gen, att, rival, bad>>
RivalEnds == rival /\ rival' = FALSE /\ UNCHANGED <<op, gen, att, calls, who, bad>>
RivalTakes == ~rival /\ rival' = TRUE /\ UNCHANGED <<op, gen, att, calls, who, bad>>   \* reserved if it is free, adopted if not
RivalRefused == ~rival /\ op \in Holds /\ UNCHANGED vars
Did(a, e) == did' = <<a, e, "">>
No(a, e, why) == did' = <<a, e, why>>
Next == \/ \E a \in Actors :
           \/ Reserve(a) /\ Did(a, "reserve")
           \/ ReserveRefused(a) /\ No(a, "reserve_refused", "resource")
           \/ Take(a) /\ Did(a, "take")
           \/ Close(a) /\ Did(a, "close")
           \/ Reads(a) /\ Did(a, "read")
           \/ Observe(a) /\ Did(a, "observe")
           \/ Reopen(a) /\ Did(a, "reopen")
           \/ ReopenRefused(a) /\ No(a, "reopen_refused", "resource")
           \/ Complete(a) /\ Did(a, "complete")
           \/ CallKnown(a) /\ No(a, "call_known", "known")
           \/ Call(a) /\ Did(a, "call")
           \/ Refuse(a) /\ Did(a, "refuse")
           \/ Begin(a) /\ Did(a, "begin")
           \/ BeginRefused(a) /\ No(a, "begin_refused", WhyNotBegin(a))
           \/ Release(a) /\ Did(a, "release")
           \/ ReleaseRefused(a) /\ No(a, "release_refused", "not said")
           \/ \E o \in {"submitted", "not_committed", "uncertain"} : Finish(a, o) /\ Did(a, o)
           \/ \E d \in Decisions : \/ Decide(a, d) /\ Did(a, d[1])
                                   \/ DecideRefused(a, d) /\ No(a, d[1] \o "_refused", WhyNotDecide(a))
           \/ \E o \in {"answered", "doubt", "unsent"} : Told(a, o) /\ Did(a, "call_" \o o)
        \/ RivalEnds /\ Did("R", "end")
        \/ RivalTakes /\ Did("R", IF op \in Holds THEN "adopt" ELSE "reserve")
        \/ RivalRefused /\ No("R", "reserve_refused", "resource")
Spec == Init /\ [][Next]_<<vars, did>>
(* A state is the same whatever led to it. With this VIEW nothing that is checked may read `did`. *)
View == vars
(* Under ACTION_CONSTRAINT: it tells each transition, and keeps none out. The three are texts, so that each is read once. *)
Edge == PrintT(ToString(<<"EDGE", ToString(vars), ToString(did'), ToString(vars')>>))

(* The properties. TypeOK is wide on purpose: it only says that a value is of its sort, so that FALSE is not 0. *)
Attempts == {"started", "submitted", "not_committed", "uncertain"}
TypeOK == /\ op \in {"none", "intended", "worker_completed", "abandoned"} \cup (Attempts \ {"started"})
          /\ gen \in 0..MaxGeneration /\ rival \in BOOLEAN
          /\ att \in Seq(Attempts) /\ calls \in Seq({"begun", "answered", "doubt", "unsent"})
          /\ who \in [Actors -> [at : {"idle", "held", "closing", "started", "reader", "caller"}, gen : 0..MaxGeneration,
                                 mine : 0..(Len(att) + Len(calls)), fresh : BOOLEAN]]
          /\ bad \subseteq {"IQ01", "IQ03b", "IQ03c", "IQ03o", "IQ04r", "IQ05"}
IQ01_LastAttempt == "IQ01" \notin bad                  \* a decision is of the last attempt
IQ02_NoSecondEffect ==                                 \* no second effect while one may have happened
  Cardinality({n \in DOMAIN att : att[n] \in Begun \cup {"submitted"}}) <= 1
IQ03_Begins == "IQ03b" \notin bad                      \* an attempt is of the generation it was checked for
IQ03_Releases == "IQ03c" \notin bad                    \* a reservation is closed only by whoever has its generation
IQ03_Outcome == "IQ03o" \notin bad                     \* an outcome is recorded in the generation of its attempt
IQ04_Taken == "IQ04r" \notin bad                       \* what another one holds is not taken
IQ04_Closed ==                                         \* what may have begun is not closed
  op = "not_committed" => \A n \in DOMAIN att : att[n] \notin Begun
IQ05_Fresh == "IQ05" \notin bad                        \* nothing was recorded between the reading and the decision
IQ07_Receipt ==                                        \* no success without a receipt
  op \in {"submitted", "worker_completed"} => \E n \in DOMAIN att : att[n] = "submitted"
IQ08_OneCall ==                                        \* one call that may have been sent
  Cardinality({n \in DOMAIN calls : calls[n] # "unsent"}) <= 1

(* The rests. `observe` is always possible, so TLC never sees a deadlock here: what is asked is that, when no actor can do
   more than observe or be refused what leaves everything as it was, the state is one of those that are declared. *)
Moves(a) == \/ Reserve(a) \/ Take(a) \/ Close(a) \/ Reads(a) \/ Reopen(a) \/ Complete(a) \/ Call(a) \/ Refuse(a) \/ Begin(a)
            \/ BeginRefused(a) \/ Release(a) \/ ReleaseRefused(a) \/ (\E o \in {"submitted", "not_committed", "uncertain"} : Finish(a, o))
            \/ (\E d \in Decisions : Decide(a, d) \/ DecideRefused(a, d)) \/ (\E o \in {"answered", "doubt", "unsent"} : Told(a, o))
Rest(name) == name \notin Undeclared /\ CASE name = "completed" -> op = "worker_completed"
                                          [] name = "abandoned" -> op = "abandoned"
                                          [] name = "taken" -> rival /\ op \in {"none", "not_committed"}
                                          [] name = "exhausted" -> op = "not_committed" /\ gen = MaxGeneration
OnlyKnownRests == (\A a \in Actors : ~ENABLED Moves(a)) => \E name \in Rests : Rest(name)

(* The witnesses: each has to be broken, for what is admissible does happen. *)
Never_LastBegins == ~(gen = MaxGeneration /\ att # <<>> /\ att[Len(att)] = "started")
Never_LastReceipt == ~(gen = MaxGeneration /\ op = "submitted")
Never_AnotherCall == calls # <<"unsent", "answered">>
Never_Recovers == did[2] # "recover"                   \* it reads the label: only without VIEW
Never_Known == did[2] # "call_known"                   \* so does this one, and nothing but the label tells it

(* Progress, only under Fair: whoever was checked is answered, maybe with a refusal. Not that the work ends, and nothing of
   an operation that is uncertain, which may stay so for ever. *)
Fair == Spec /\ \A a \in Actors : WF_vars(Refuse(a) \/ Begin(a) \/ BeginRefused(a))
IsAnswered == \A a \in Actors : (who[a].at = "held") ~> (who[a].at # "held")
=============================================================================
