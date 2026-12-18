;;; Module sawe_dev.realization, version 1: what a review that may be the one asked for shows, and of which state.
;;;
;;;   realization    TRUE if it shows the report as it is asked for; nil, with each reason, if it may not
;;;   reference      whether the report is about the revisions of the contract: TRUE, FALSE or nil
;;;   applicability  those revisions next to the ones of the PR now: current, historical or unknown
;;;
;;; Loaded after sawe_dev.attribution, in the same run: the candidates are its own, and so are ``bound``.
;;; Contracts bound before this module had the same table in sawe_dev.effects; they keep it.
;;; Which reviews are candidates, and what a list that was not read whole allows, is decided before.

; What was read of one candidate. ``since``: TRUE if it was published after the execution started, nil if its date
; is not known. ``verified``: whether its report passed the normative validation. ``edited``: TRUE, FALSE or nil.
; ``inadmissible``: why the reading refused it, if it did. ``head``, ``base``: what its report says it is about.
(deftemplate published (slot requirement (type STRING)) (slot ref (type STRING)) (slot since (type SYMBOL))
  (slot verified (type SYMBOL)) (slot edited (type SYMBOL)) (slot inadmissible (type STRING SYMBOL))
  (slot head (type STRING SYMBOL)) (slot base (type STRING SYMBOL)))
; The revisions of the PR as they are now, nil where they are not known.
(deftemplate revisions (slot requirement (type STRING)) (slot head (type STRING SYMBOL)) (slot base (type STRING SYMBOL)))

; Realization: each thing it asks of a candidate is a condition, TRUE or nil with its reason.
(defrule its-date-is-known
  (logical (published (requirement ?r) (ref ?w) (since TRUE)))
  => (assert (condition (requirement ?r) (ref ?w) (value TRUE))))
(defrule its-date-is-not-known
  (logical (published (requirement ?r) (ref ?w) (since nil)))
  => (assert (condition (requirement ?r) (ref ?w) (value nil) (why "date_not_known"))))
(defrule it-was-verified
  (logical (published (requirement ?r) (ref ?w) (verified TRUE)))
  => (assert (condition (requirement ?r) (ref ?w) (value TRUE))))
(defrule it-was-not-verified
  (logical (published (requirement ?r) (ref ?w) (verified FALSE)))
  => (assert (condition (requirement ?r) (ref ?w) (value nil) (why "not_normatively_verified"))))
(defrule it-was-not-edited
  (logical (published (requirement ?r) (ref ?w) (edited FALSE)))
  => (assert (condition (requirement ?r) (ref ?w) (value TRUE))))
(defrule it-was-edited
  (logical (published (requirement ?r) (ref ?w) (edited TRUE)))
  => (assert (condition (requirement ?r) (ref ?w) (value nil) (why "edited"))))
(defrule its-edition-is-not-known
  (logical (published (requirement ?r) (ref ?w) (edited nil)))
  => (assert (condition (requirement ?r) (ref ?w) (value nil) (why "edition_not_known"))))
(defrule it-was-admitted
  (logical (published (requirement ?r) (ref ?w) (inadmissible nil)))
  => (assert (condition (requirement ?r) (ref ?w) (value TRUE))))
(defrule it-was-refused
  (logical (published (requirement ?r) (ref ?w) (inadmissible ?why&~nil)))
  => (assert (condition (requirement ?r) (ref ?w) (value nil) (why ?why))))
; TRUE is told by sawe.witnesses when all of them are; what may not be so leaves it not known, and says so.
(defrule it-may-not-show-it
  (logical (candidate (requirement ?r) (ref ?w)) (condition (requirement ?r) (ref ?w) (value nil)))
  => (assert (realization (requirement ?r) (ref ?w) (value nil))))

; Reference: the revisions its report is about, next to those of the contract.
(defrule what-it-is-about
  (logical (published (requirement ?r) (ref ?w) (head ?h) (base ?x)) (bound (requirement ?r) (head ?bh) (base ?bx)))
  => (assert (about (requirement ?r) (ref ?w) (value (both (same ?h ?bh) (same ?x ?bx))))))
(defrule its-head-is-another
  (logical (published (requirement ?r) (ref ?w) (head ?h&~nil)) (bound (requirement ?r) (head ?bh&~?h)))
  => (assert (differs (requirement ?r) (ref ?w) (what "head"))))
(defrule its-base-is-another
  (logical (published (requirement ?r) (ref ?w) (base ?x&~nil)) (bound (requirement ?r) (base ?bx&~?x)))
  => (assert (differs (requirement ?r) (ref ?w) (what "base"))))

; Applicability: the revisions of the contract next to those of now.
(deffunction state-of (?same)
  (if (eq ?same TRUE) then "current" else (if (eq ?same FALSE) then "historical" else "unknown")))
(defrule of-which-state
  (logical (published (requirement ?r) (ref ?w)) (bound (requirement ?r) (head ?bh) (base ?bx))
           (revisions (requirement ?r) (head ?nh) (base ?nx)))
  => (assert (applies (requirement ?r) (ref ?w) (to (state-of (both (same ?bh ?nh) (same ?bx ?nx)))))))
