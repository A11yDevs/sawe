;;; Module sawe_dev.attribution, version 1: how surely the one call of an operation made a review that was read.
;;;
;;;   consistent  nothing links them but the type and the date of the review
;;;   associated  the receipt names it, and something of it does not agree
;;;   confirmed   the receipt names it, and all of it agrees
;;;
;;; Contracts bound before this module had this same table in sawe_dev.effects; they keep it.
;;; Where the review is (``located``) is found before, for every call alike: here it is a fact.
;;; Each review is one candidate, judged by what is its own. The conclusions are in the words of sawe.witnesses.

; One review that may be the one asked for. ``report``: the one it has, as it was read.
(deftemplate review (slot requirement (type STRING)) (slot ref (type STRING)) (slot kind (type STRING SYMBOL))
  (slot number (type INTEGER SYMBOL)) (slot node (type STRING SYMBOL)) (slot commit (type STRING SYMBOL))
  (slot version (type STRING SYMBOL)) (slot report (type STRING SYMBOL)))
; What the publisher answered to the one call, if it answered; ``conflict``: what of the answer does not agree.
(deftemplate receipt (slot requirement (type STRING)) (slot kind (type STRING SYMBOL)) (slot number (type INTEGER SYMBOL))
  (slot publisher (type STRING SYMBOL)) (slot commit (type STRING SYMBOL)) (multislot conflict (type STRING)))
; What was asked of the call, as it was reserved.
(deftemplate intent (slot requirement (type STRING)) (slot publisher (type STRING SYMBOL)) (slot head (type STRING SYMBOL))
  (slot base (type STRING SYMBOL)) (slot version (type STRING SYMBOL)) (slot report (type STRING SYMBOL)))
; The revisions the contract is bound to.
(deftemplate bound (slot requirement (type STRING)) (slot head (type STRING SYMBOL)) (slot base (type STRING SYMBOL)))
; The review the answer names, among those read: its node, or why it is not known which one it is.
(deftemplate located (slot requirement (type STRING)) (slot node (type STRING SYMBOL)) (slot problem (type STRING SYMBOL)))

; The receipt names this very review, by its type and its number.
(deftemplate linked (slot requirement (type STRING)) (slot ref (type STRING)))
; What of a linked review does not agree with its call.
(deftemplate disagrees (slot requirement (type STRING)) (slot ref (type STRING)) (slot why (type STRING)))

(defrule the-receipt-names-it
  (logical (receipt (requirement ?r) (kind ?k) (number ?n&~nil)) (review (requirement ?r) (ref ?w) (kind ?k) (number ?n)))
  => (assert (linked (requirement ?r) (ref ?w))))

(defrule only-its-type-and-date-link-it
  (logical (review (requirement ?r) (ref ?w)) (not (linked (requirement ?r) (ref ?w))))
  => (assert (candidate (requirement ?r) (ref ?w) (strength "consistent"))))
(defrule it-is-named-and-something-does-not-agree
  (logical (linked (requirement ?r) (ref ?w)) (exists (disagrees (requirement ?r) (ref ?w))))
  => (assert (candidate (requirement ?r) (ref ?w) (strength "associated"))))
(defrule it-is-named-and-all-agrees
  (logical (linked (requirement ?r) (ref ?w)) (not (disagrees (requirement ?r) (ref ?w))))
  => (assert (candidate (requirement ?r) (ref ?w) (strength "confirmed"))))

(defrule where-the-call-published-is-not-known
  (logical (linked (requirement ?r) (ref ?w)) (located (requirement ?r) (problem ?why&~nil)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why ?why))))
(defrule the-review-found-is-another-node
  (logical (linked (requirement ?r) (ref ?w)) (located (requirement ?r) (node ?found&~nil))
           (review (requirement ?r) (ref ?w) (node ?node&~nil&~?found)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "another_node"))))
(defrule another-publisher-answered
  (logical (linked (requirement ?r) (ref ?w)) (receipt (requirement ?r) (publisher ?said))
           (intent (requirement ?r) (publisher ?asked&~?said)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "another_publisher"))))
(defrule it-was-asked-of-other-revisions
  (logical (linked (requirement ?r) (ref ?w)) (intent (requirement ?r) (head ?h) (base ?b)) (bound (requirement ?r) (head ?bh) (base ?bb))
           (test (or (neq ?h ?bh) (neq ?b ?bb))))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "another_snapshot"))))
; A commit that is not told says nothing; one that is told has to be the HEAD that was asked for.
(defrule the-receipt-is-of-another-commit
  (logical (linked (requirement ?r) (ref ?w)) (intent (requirement ?r) (head ?h)) (receipt (requirement ?r) (commit ?c&~nil&~?h)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "another_commit"))))
(defrule the-review-is-of-another-commit
  (logical (linked (requirement ?r) (ref ?w)) (intent (requirement ?r) (head ?h)) (review (requirement ?r) (ref ?w) (commit ?c&~nil&~?h)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "another_commit"))))
(defrule it-says-another-text
  (logical (linked (requirement ?r) (ref ?w)) (intent (requirement ?r) (version ?asked)) (review (requirement ?r) (ref ?w) (version ?v&~?asked)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "another_text"))))
(defrule it-has-another-report
  (logical (linked (requirement ?r) (ref ?w)) (intent (requirement ?r) (report ?asked)) (review (requirement ?r) (ref ?w) (report ?id&~?asked)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "another_report"))))
(defrule the-receipt-contradicts-itself
  (logical (linked (requirement ?r) (ref ?w)) (receipt (requirement ?r) (conflict ? $?)))
  => (assert (disagrees (requirement ?r) (ref ?w) (why "receipt_in_conflict"))))
