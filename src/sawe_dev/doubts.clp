;;; Module sawe_dev.doubts, version 1: which finding a publication was about, once something else is read.
;;;
;;; A report names its findings by the ids of those it refers to. One that was already there and nobody
;;; had read may show that the same id was of another finding. That is a doubt, never a refutation.

; A doubt that was recorded of a publication, whatever it was part of.
(deftemplate kept (slot ref (type STRING)) (slot report (type STRING)) (slot here (allowed-symbols TRUE FALSE)) (slot finding (type STRING))
  (multislot by (type STRING)))

; The id that is in a key.
(deftemplate named (slot finding (type STRING)) (slot local (type STRING)))

(deftemplate doubt (slot ref) (slot finding) (multislot by))

; It is over when that same version is read again as saying so, with what raised the doubt in sight.
(defrule it-cannot-be-read-again
  (logical (kept (ref ?v) (here FALSE) (finding ?f) (by $?by)))
  => (assert (doubt (ref ?v) (finding ?f) (by ?by))))
(defrule it-does-not-say-so
  (logical (kept (ref ?v) (report ?id) (finding ?f) (by $?by)) (not (says (report ?id) (finding ?f))))
  => (assert (doubt (ref ?v) (finding ?f) (by ?by))))
(defrule what-raised-it-is-not-in-sight
  (logical (kept (ref ?v) (finding ?f) (by $?before ?name $?after)) (not (report (read TRUE) (validated TRUE) (names $? ?name $?))))
  => (assert (doubt (ref ?v) (finding ?f) (by ?before ?name ?after))))

; What was not read then, and may have been there.
(deftemplate new (slot requirement) (slot ref) (slot of) (slot n))
(defrule it-may-have-been-there
  (logical (part (requirement ?r) (ref ?w) (of ?v) (at ?at)) (exists (basis (requirement ?r) (ref ?w) (of ?v)))
           (report (n ?n) (read TRUE) (validated TRUE) (at ?then&:(neq (earlier ?then ?at) FALSE)))
           (not (and (basis (requirement ?r) (ref ?w) (of ?v) (mark "") (name ?name)) (report (n ?n) (names $? ?name $?)))))
  => (assert (new (requirement ?r) (ref ?w) (of ?v) (n ?n))))

(deftemplate lost (slot requirement) (slot ref) (slot of) (slot finding))
(defrule the-same-version-says-another-finding
  (logical (part (requirement ?r) (ref ?w) (of ?v) (report ?id) (here TRUE) (findings $? ?f $?)) (not (says (report ?id) (finding ?f))))
  => (assert (lost (requirement ?r) (ref ?w) (of ?v) (finding ?f))))
(defrule that-version-cannot-be-read
  (logical (part (requirement ?r) (ref ?w) (of ?v) (here FALSE) (findings $? ?f $?)))
  => (assert (lost (requirement ?r) (ref ?w) (of ?v) (finding ?f))))

; It is asked again only with all it was read from: seeing less is no doubt.
(deftemplate readable (slot requirement) (slot ref) (slot of))
(defrule all-it-was-read-from-is-there
  (logical (part (requirement ?r) (ref ?w) (of ?v) (report ?id) (here TRUE)) (tells (report ?id))
           (not (basis (requirement ?r) (ref ?w) (of ?v) (mark ">?") (cited FALSE)))
           (not (and (basis (requirement ?r) (ref ?w) (of ?v) (mark ">") (cited FALSE) (name ?name))
                     (not (report (read TRUE) (validated TRUE) (names $? ?name $?))))))
  => (assert (readable (requirement ?r) (ref ?w) (of ?v))))
(defrule it-follows-what-is-new
  (logical (readable (requirement ?r) (ref ?w) (of ?v)) (part (requirement ?r) (ref ?w) (of ?v) (report ?id))
           (lost (requirement ?r) (ref ?w) (of ?v) (finding ?f)) (new (requirement ?r) (ref ?w) (of ?v) (n ?n))
           (report (n ?n) (id ?other) (names $?names)) (lineage (report ?id) (other ?other)))
  => (assert (doubt (ref ?v) (finding ?f) (by ?names))))
(defrule what-is-new-broke-the-succession  ; it no longer follows what it did
  (logical (readable (requirement ?r) (ref ?w) (of ?v)) (part (requirement ?r) (ref ?w) (of ?v) (report ?id))
           (lost (requirement ?r) (ref ?w) (of ?v) (finding ?f)) (new (requirement ?r) (ref ?w) (of ?v) (n ?n))
           (report (n ?n) (names $?names))
           (exists (basis (requirement ?r) (ref ?w) (of ?v) (mark ">") (cited FALSE) (name ?name))
                   (not (and (lineage (report ?id) (other ?other)) (report (id ?other) (read TRUE) (validated TRUE) (names $? ?name $?))))))
  => (assert (doubt (ref ?v) (finding ?f) (by ?names))))
(defrule it-cited-what-states-another-one-by-that-id
  (logical (part (requirement ?r) (ref ?w) (of ?v)) (not (readable (requirement ?r) (ref ?w) (of ?v)))
           (lost (requirement ?r) (ref ?w) (of ?v) (finding ?f)) (new (requirement ?r) (ref ?w) (of ?v) (n ?n))
           (report (n ?n) (id ?other) (names $?names) (numbers $? ?number $?))
           (basis (requirement ?r) (ref ?w) (of ?v) (cited TRUE) (number ?number))
           (named (finding ?f) (local ?local)) (statement (report ?other) (finding ?g&~?f) (local ?local)))
  => (assert (doubt (ref ?v) (finding ?f) (by ?names))))
