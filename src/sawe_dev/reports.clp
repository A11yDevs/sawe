;;; Module sawe_dev.reports, version 1: what the published reports of one pull request say, and when they were there.
;;;
;;; It is the vocabulary of the other modules of this package. Every text arrives normalized: which
;;; finding a report is about, what it refers to and what could not be traced were already read.

; The operation: ``since`` when it may have published, and the findings it was asked about.
(deftemplate work (slot published (allowed-symbols TRUE FALSE)) (slot since (type INTEGER)))
(deftemplate asked (slot finding (type STRING)))
; ``known``: types of report that the domain knows. One that could not be read may be of any other.
(deftemplate known (slot type (type STRING)))

; A publication. ``read``: it could be accepted as a report. ``names``: what identifies it, whatever its content comes to say.
; ``numbers``: what those names have in common with a reference to it. ``at``: when it was first published.
(deftemplate report (slot n (type INTEGER)) (slot id (type STRING SYMBOL)) (slot read (allowed-symbols TRUE FALSE))
  (slot validated (allowed-symbols TRUE FALSE)) (slot role (type STRING SYMBOL)) (slot type (type STRING SYMBOL))
  (slot state (type STRING SYMBOL)) (slot at (type FLOAT SYMBOL)) (slot url (type STRING SYMBOL))
  (multislot names (type STRING)) (multislot numbers (type STRING)))

(deftemplate correction (slot report (type STRING)))
(deftemplate answers (slot report (type STRING)) (slot finding (type STRING)))
(deftemplate assessment (slot report (type STRING)) (slot complete (allowed-symbols TRUE FALSE)))
; ``local``: the id by which it was stated. ``assessed``: it says in which state the finding is.
(deftemplate statement (slot report (type STRING)) (slot finding (type STRING)) (slot local (type STRING)) (slot assessed (allowed-symbols TRUE FALSE)))
(deftemplate supersedes (slot report (type STRING)) (slot other (type STRING)))
(deftemplate considers (slot report (type STRING)) (slot other (type STRING)))
(deftemplate lineage (slot report (type STRING)) (slot other (type STRING)))
; Something it cites and nobody found, or that could not be used. ``report``: the one it is in, if it is in one.
(deftemplate cited (slot report (type STRING)) (slot status (type STRING SYMBOL)) (slot relation (type STRING SYMBOL)))
(deftemplate gap (slot id (type INTEGER)) (slot reason (type STRING)) (slot source (type STRING SYMBOL)) (slot report (type STRING SYMBOL)))
(deftemplate acknowledged (slot gap (type INTEGER)) (slot by (type STRING)))

; What was in sight when something was proven. ``mark``: "" for what was read, "?" for what was not, ">" for what
; it was read from. ``cited``: it was only known by a reference to it.
(deftemplate basis (slot requirement (type STRING)) (slot ref (type STRING)) (slot of (type STRING)) (slot mark (type STRING))
  (slot name (type STRING)) (slot number (type STRING)) (slot cited (allowed-symbols TRUE FALSE)))
; What was told before of something proven, and of each publication it was made of.
; ``whole``: it was of one, which showed all that was asked. ``here``: that same version can still be read.
(deftemplate told (slot requirement (type STRING)) (slot ref (type STRING)) (slot report (type STRING SYMBOL)) (slot role (type STRING SYMBOL))
  (slot at (type FLOAT SYMBOL)))
(deftemplate part (slot requirement (type STRING)) (slot ref (type STRING)) (slot of (type STRING)) (slot report (type STRING SYMBOL))
  (slot at (type FLOAT SYMBOL)) (slot claimed (allowed-symbols TRUE FALSE)) (slot whole (allowed-symbols TRUE FALSE))
  (slot here (allowed-symbols TRUE FALSE)) (multislot findings (type STRING)))

; Published before that moment; nil if the dates, which come in seconds, cannot tell.
(deffunction earlier (?one ?other)
  (if (or (eq ?one nil) (eq ?other nil)) then nil else (if (= ?one ?other) then nil else (if (< ?one ?other) then TRUE else FALSE))))

; Something this report refers to could not be traced, so what it lacks may be there.
(deftemplate unresolved (slot report))
(defrule it-cites-what-nobody-knows
  (logical (cited (report ?id) (status "unknown")))
  => (assert (unresolved (report ?id))))
(defrule it-refers-to-what-was-not-understood  ; a report of another role that it says to replace is understood, and wrong
  (logical (gap (report ?id&~nil) (reason ~"supersedes_other_role")))
  => (assert (unresolved (report ?id))))

; The findings a report answers or assesses, as they are known now.
(deftemplate tells (slot report))
(deftemplate says (slot report) (slot finding))
(defrule a-correction-tells (logical (correction (report ?id))) => (assert (tells (report ?id))))
(defrule an-assessment-tells (logical (assessment (report ?id))) => (assert (tells (report ?id))))
(defrule it-says-what-it-answers (logical (answers (report ?id) (finding ?f))) => (assert (says (report ?id) (finding ?f))))
(defrule it-says-what-it-assesses
  (logical (statement (report ?id) (finding ?f) (assessed TRUE)) (not (correction (report ?id))))
  => (assert (says (report ?id) (finding ?f))))
