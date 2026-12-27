------------------------------ MODULE Domain ------------------------------
(* SEP-0003, Q2B-05. A domain that adds an event of its own, which repeats an attempt that is uncertain. What the kernel
   guarantees is asked of it all the same (IQ-10, MQ-13), and Kernel.tla does not change. *)
EXTENDS Kernel
Retry == /\ op = "uncertain" /\ op' = "intended" /\ att' = Append(att, "started")
         /\ who' = [a \in Actors |-> [who[a] EXCEPT !.fresh = FALSE]]
         /\ UNCHANGED <<gen, calls, rival, bad>> /\ Did("D", "retry")
DomainSpec == Init /\ [][Next \/ Retry]_<<vars, did>>
=============================================================================
