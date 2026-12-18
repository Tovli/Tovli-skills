---------------------------- MODULE Refund ----------------------------
EXTENDS Naturals
CONSTANT Workers
VARIABLES ready, paid
vars == <<ready, paid>>

Init == /\ ready = Workers
        /\ paid = 0

\* Each worker can retry the same logical payment. The provider
\* atomically deduplicates requests with the same payment key.
Submit(w) == /\ w \in ready
             /\ ready' = ready \ {w}
             /\ paid' = IF paid = 0 THEN paid + 1 ELSE paid
Next == \/ \E w \in Workers : Submit(w)
        \/ /\ ready = {}
           /\ UNCHANGED vars

Spec == Init /\ [][Next]_vars /\ WF_vars(Next)
\* INV-001
AtMostOnce == paid <= 1
\* LIVE-001
EventuallyPaid == <>(paid = 1)
======================================================================
