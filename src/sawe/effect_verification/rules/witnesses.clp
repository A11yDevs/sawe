;;; Module sawe.witnesses, version 1: the words a domain says in what each thing it looked at shows.
;;;
;;; A domain adds the facts it has and the rules that take them to these conclusions. What it does
;;; not say is not known: a candidate nothing was said of shows nothing, is about nothing, comes from
;;; nobody in particular, and there may always be another one.

; Something that may show an effect. ``strength``: how surely it comes from this operation.
(deftemplate candidate (slot requirement) (slot ref) (slot strength (default "none")))
; One thing the effect asks of it, and ``why`` it is not so (or what there is to say of it).
(deftemplate condition (slot requirement) (slot ref) (slot value) (slot why (default nil)))
; Whether it is about the state the contract asks for, and what is known to differ.
(deftemplate about (slot requirement) (slot ref) (slot value))
(deftemplate differs (slot requirement) (slot ref) (slot what))
; That state next to the one of now: "current", "historical" or "unknown".
(deftemplate applies (slot requirement) (slot ref) (slot to))
; Another operation with proof of having made it: ``claimed`` if this one has it too, and so nobody can tell.
(deftemplate contender (slot requirement) (slot ref) (slot by) (slot claimed))
; Evidence that a premise of a witness does not hold, or may not. ``when``: of one that is seen "now", or was "before".
(deftemplate objection (slot when) (slot requirement) (slot ref) (slot why) (slot conclusive) (multislot by))
; There is nothing else to see, and what was looked for; without this fact, there may be.
(deftemplate looked (slot requirement) (slot complete) (slot reason))

(deftemplate realization (slot requirement) (slot ref) (slot value))
(defrule done-with-all-it-asks
  (logical (candidate (requirement ?r) (ref ?w)) (exists (condition (requirement ?r) (ref ?w) (value TRUE)))
           (not (condition (requirement ?r) (ref ?w) (value ~TRUE))))
  => (assert (realization (requirement ?r) (ref ?w) (value TRUE))))
(defrule not-done-as-it-asks
  (logical (candidate (requirement ?r) (ref ?w)) (exists (condition (requirement ?r) (ref ?w) (value FALSE))))
  => (assert (realization (requirement ?r) (ref ?w) (value FALSE))))

; The same revisions; nil when the ones that are known cannot tell.
(deffunction same (?a ?b)
  (if (or (eq ?a nil) (eq ?b nil)) then nil else (if (eq ?a ?b) then TRUE else FALSE)))
(deffunction both (?a ?b)
  (if (or (eq ?a FALSE) (eq ?b FALSE)) then FALSE else (if (or (eq ?a nil) (eq ?b nil)) then nil else TRUE)))
