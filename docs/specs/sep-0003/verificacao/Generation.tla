----------------------------- MODULE Generation -----------------------------
(* SEP-0003, Q0. Who may begin, close and reopen an operation: IQ-02, IQ-03 and IQ-04, for CQ-01 to CQ-05, CQ-07 and
   CQ-21. Written from the invariants of the SEP, not from the journal. One action is one transaction, or one reading.
   Left out: the revision, the call of a publication, the busy resource, and a process that dies in a transaction. *)
EXTENDS Naturals, Sequences

CONSTANTS Actors, MaxGeneration,
          BeginGeneration, ReleaseGeneration, ReleaseAttempt   \* the guards: FALSE takes one out

VARIABLES op, generation, attempts,   \* what the journal keeps
          at, held, mine,             \* of each actor: where it is, the generation it was checked for, its attempt
          began, closed               \* <<generation held, generation there was>> of each start and each closing

vars == <<op, generation, attempts, at, held, mine, began, closed>>

Begun == {"started", "uncertain"}
Ended == {"submitted", "not_committed", "uncertain"}
Last == IF attempts = <<>> THEN "none" ELSE attempts[Len(attempts)]
Active == Last \in Begun

TypeOK == /\ op \in {"none", "intended"} \cup Ended
          /\ generation \in 0..MaxGeneration
          /\ attempts \in Seq({"started"} \cup Ended)
          /\ at \in [Actors -> {"idle", "held", "closing", "started"}]
          /\ held \in [Actors -> 0..MaxGeneration]
          /\ mine \in [Actors -> 0..Len(attempts)]
          /\ began \subseteq (1..MaxGeneration) \X (1..MaxGeneration)
          /\ closed \subseteq (1..MaxGeneration) \X (1..MaxGeneration)

Init == /\ op = "none" /\ generation = 0 /\ attempts = <<>>
        /\ at = [a \in Actors |-> "idle"] /\ held = [a \in Actors |-> 0] /\ mine = [a \in Actors |-> 0]
        /\ began = {} /\ closed = {}

Goes(a, where, had) == at' = [at EXCEPT ![a] = where] /\ held' = [held EXCEPT ![a] = had]
Leaves(a) == Goes(a, "idle", 0) /\ mine' = [mine EXCEPT ![a] = 0]

Reserve(a) == /\ at[a] = "idle" /\ op = "none"
              /\ op' = "intended" /\ generation' = 1 /\ Goes(a, "held", 1)
              /\ UNCHANGED <<attempts, mine, began, closed>>
Take(a) == /\ at[a] = "idle" /\ op = "intended"      \* it finds the reservation of somebody else
           /\ Goes(a, "held", generation)
           /\ UNCHANGED <<op, generation, attempts, mine, began, closed>>
Close(a) == /\ at[a] = "idle" /\ op = "intended" /\ ~Active
            /\ op' = "not_committed"
            /\ UNCHANGED <<generation, attempts, at, held, mine, began, closed>>
Settle(a) == /\ at[a] = "idle" /\ op = "uncertain"   \* a human proves that it did not start
             /\ op' = "not_committed" /\ attempts' = [attempts EXCEPT ![Len(attempts)] = "not_committed"]
             /\ UNCHANGED <<generation, at, held, mine, began, closed>>
Reopen(a) == /\ at[a] = "idle" /\ op = "not_committed" /\ generation < MaxGeneration
             /\ \A n \in 1..Len(attempts) : attempts[n] # "started"
             /\ op' = "intended" /\ generation' = generation + 1 /\ Goes(a, "held", generation + 1)
             /\ UNCHANGED <<attempts, mine, began, closed>>
Refuse(a) == /\ at[a] = "held" /\ Goes(a, "closing", held[a])   \* what it checked does not hold
             /\ UNCHANGED <<op, generation, attempts, mine, began, closed>>

MayBegin(a) == op = "intended" /\ ~Active /\ (BeginGeneration => held[a] = generation)
Begin(a) == /\ at[a] = "held" /\ MayBegin(a)
            /\ attempts' = Append(attempts, "started") /\ Goes(a, "started", held[a])
            /\ mine' = [mine EXCEPT ![a] = Len(attempts) + 1] /\ began' = began \cup {<<held[a], generation>>}
            /\ UNCHANGED <<op, generation, closed>>
BeginRefused(a) == /\ at[a] = "held" /\ ~MayBegin(a) /\ Goes(a, "closing", held[a])
                   /\ UNCHANGED <<op, generation, attempts, mine, began, closed>>

MayRelease(a) == /\ op = "intended"
                 /\ ReleaseAttempt => ~Active
                 /\ ReleaseGeneration => held[a] = generation
Release(a) == /\ at[a] = "closing" /\ MayRelease(a)
              /\ op' = "not_committed" /\ closed' = closed \cup {<<held[a], generation>>} /\ Leaves(a)
              /\ UNCHANGED <<generation, attempts, began>>
ReleaseRefused(a) == /\ at[a] = "closing" /\ ~MayRelease(a) /\ Leaves(a)
                     /\ UNCHANGED <<op, generation, attempts, began, closed>>
Finish(a, outcome) == /\ at[a] = "started" /\ op = "intended"
                      /\ op' = outcome /\ attempts' = [attempts EXCEPT ![mine[a]] = outcome] /\ Leaves(a)
                      /\ UNCHANGED <<generation, began, closed>>

(* The only rests: a receipt, or no generation left. Any other state without a next one is a deadlock, and is told. *)
Rest == /\ \A a \in Actors : at[a] = "idle"
        /\ op = "submitted" \/ (op = "not_committed" /\ generation = MaxGeneration)
        /\ UNCHANGED vars

Next == \/ \E a \in Actors : \/ Reserve(a) \/ Take(a) \/ Close(a) \/ Settle(a) \/ Reopen(a) \/ Refuse(a)
                             \/ Begin(a) \/ BeginRefused(a) \/ Release(a) \/ ReleaseRefused(a)
                             \/ \E outcome \in Ended : Finish(a, outcome)
        \/ Rest

Spec == Init /\ [][Next]_vars
Answers(a) == Refuse(a) \/ Begin(a) \/ BeginRefused(a)
FairSpec == Spec /\ \A a \in Actors : WF_vars(Answers(a))   \* a process that was checked does go on

IQ02_NoSecondEffect ==
  \A m, n \in 1..Len(attempts) : (attempts[m] \in Begun \cup {"submitted"} /\ attempts[n] \in Begun \cup {"submitted"}) => m = n
IQ03_BeginsInItsGeneration == \A pair \in began : pair[1] = pair[2]
IQ03_ClosesItsGeneration == \A pair \in closed : pair[1] = pair[2]
IQ04_WhatBeganIsNotClosed == op = "not_committed" => \A n \in 1..Len(attempts) : attempts[n] \notin Begun

(* Not properties to hold: each has to be broken, which shows that what is admissible does happen. *)
Never_TheCurrentOneBegins == began = {}
Never_ItBeginsAfterAReopening == \A pair \in began : pair[1] < 2
Never_AReceipt == op # "submitted"

(* One property of progress, only under FairSpec: whoever was checked is answered. Nothing is said of who waits for a
   human or for evidence: an uncertain operation may stay so for ever. *)
IsAnswered == \A a \in Actors : (at[a] = "held") ~> (at[a] # "held")
=============================================================================
