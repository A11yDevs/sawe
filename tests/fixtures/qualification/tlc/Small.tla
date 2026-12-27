------------------------------- MODULE Small -------------------------------
(* A counter that gets to Top and stays there: what the runner of TLC is tried with (SEP-0003, Q2B-15). *)
EXTENDS Naturals
CONSTANTS From, Top
ASSUME Top > 0
VARIABLES n, seen
vars == <<n, seen>>
Init == n \in From /\ seen = {}
Up == n < Top /\ n' = n + 1 /\ seen' = seen \cup {n}
Spec == Init /\ [][Up \/ UNCHANGED vars]_vars
Stops == Init /\ [][Up]_vars
Fair == Spec /\ WF_vars(Up)
Down == n = Top /\ n' = 0 /\ seen' = {}
Loop == Init /\ [][Up \/ Down]_vars /\ WF_vars(Up \/ Down)
Small == n <= Top
Below == n < Top
NotZero == n # 0
GetsThere == <>(n = Top)
Rests == <>[](n = Top)
Returns == [](n = Top => <>(n = 0))
Back == []<>(n = 0)     \* it is violated, and each of the next two hides it from TLC
Hide == 0
Cut == n' < Top
=============================================================================
