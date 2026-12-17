;;; Module documents.effects, version 2: what an export of a document has to be.
;;;
;;;   written   this execution wrote the artifact, and it is whole
;;;   faithful  the same, and it says what the structure of that revision says
;;;
;;; Version 1 took for its own whatever was at the path of the artifact when the execution ended.
;;;
;;; The conclusions are in the words of sawe.witnesses. Nothing here is published anywhere.

(deftemplate wanted (slot requirement (type STRING)) (slot effect (type STRING)) (slot artifact (type STRING)))
; The revisions of the document when it was asked ("start"), and "now".
(deftemplate revisions (slot when (type STRING)) (slot source (type STRING SYMBOL)) (slot structure (type STRING SYMBOL)))
; ``there``: nil if it could not be read, or looked for. ``source`` and ``structure``: what it says it was made from.
(deftemplate artifact (slot name (type STRING)) (slot there (allowed-symbols TRUE FALSE nil)) (slot revision (type STRING SYMBOL))
  (slot producer (type STRING SYMBOL)) (slot source (type STRING SYMBOL)) (slot structure (type STRING SYMBOL))
  (slot intact (allowed-symbols TRUE FALSE nil)))
; What the structure there is now says, next to what the artifact says.
(deftemplate text (slot artifact (type STRING)) (slot equal (allowed-symbols TRUE FALSE nil)))
; What the executor logged: which execution it was, and the receipt of what it wrote: which artifact, as whom, and its bytes.
(deftemplate execution (slot id (type STRING SYMBOL)))
(deftemplate receipt (slot artifact (type STRING SYMBOL)) (slot producer (type STRING SYMBOL)) (slot revision (type STRING SYMBOL)))

(defrule the-library-was-read
  (logical (wanted (requirement ?r) (artifact ?a)) (artifact (name ?a) (there TRUE)))
  => (assert (looked (requirement ?r) (complete TRUE) (reason nil))))
(defrule it-is-not-there
  (logical (wanted (requirement ?r) (artifact ?a)) (artifact (name ?a) (there FALSE)))
  => (assert (looked (requirement ?r) (complete TRUE) (reason (str-cat ?a "_missing")))))
(defrule it-could-not-be-read
  (logical (wanted (requirement ?r) (artifact ?a)) (artifact (name ?a) (there nil)))
  => (assert (looked (requirement ?r) (complete FALSE) (reason (str-cat ?a "_unreadable")))))

; Who made it is shown by the receipt of the write. What is read now has to be that very content, and to say the same of who made it.
(defrule the-receipt-is-of-this-very-content
  (logical (wanted (requirement ?r) (artifact ?a)) (artifact (name ?a) (there TRUE) (revision ?w&~nil) (producer ?id&~nil)) (execution (id ?id))
           (receipt (artifact ?a) (producer ?id) (revision ?w)))
  => (assert (candidate (requirement ?r) (ref (str-cat ?a ":" ?w)) (strength "confirmed"))))
(defrule it-only-says-it-is-of-this-execution
  (logical (wanted (requirement ?r) (artifact ?a)) (artifact (name ?a) (there TRUE) (revision ?w&~nil) (producer ?id&~nil)) (execution (id ?id))
           (not (receipt (artifact ?a) (producer ?id) (revision ?w))))
  => (assert (candidate (requirement ?r) (ref (str-cat ?a ":" ?w)) (strength "associated"))))
(defrule nothing-links-it-to-this-execution
  (logical (wanted (requirement ?r) (artifact ?a)) (artifact (name ?a) (there TRUE) (revision ?w&~nil) (producer ?id))
           (not (execution (id ?id&~nil))))
  => (assert (candidate (requirement ?r) (ref (str-cat ?a ":" ?w)))))

(defrule it-is-whole
  (logical (wanted (requirement ?r) (artifact ?a)) (artifact (name ?a) (there TRUE) (revision ?w&~nil) (intact ?intact)))
  => (assert (condition (requirement ?r) (ref (str-cat ?a ":" ?w)) (value ?intact) (why (if (eq ?intact TRUE) then nil else "hash_mismatch")))))
(defrule it-says-what-the-structure-says
  (logical (wanted (requirement ?r) (effect "faithful") (artifact ?a)) (artifact (name ?a) (there TRUE) (revision ?w&~nil) (intact TRUE))
           (text (artifact ?a) (equal ?equal)))
  => (assert (condition (requirement ?r) (ref (str-cat ?a ":" ?w)) (value ?equal)
       (why (if (eq ?equal TRUE) then nil else (if (eq ?equal FALSE) then "another_text" else "structure_not_available"))))))
(defrule it-is-of-the-revision-that-was-asked
  (logical (wanted (requirement ?r) (artifact ?a)) (revisions (when "start") (source ?source) (structure ?structure))
           (artifact (name ?a) (there TRUE) (revision ?w&~nil) (source ?s) (structure ?t)))
  => (assert (about (requirement ?r) (ref (str-cat ?a ":" ?w)) (value (both (same ?s ?source) (same ?t ?structure))))))
(defrule it-is-of-the-revision-there-is-now
  (logical (wanted (requirement ?r) (artifact ?a)) (revisions (when "now") (source ?source) (structure ?structure))
           (artifact (name ?a) (there TRUE) (revision ?w&~nil) (source ?s) (structure ?t)))
  => (bind ?same (both (same ?s ?source) (same ?t ?structure)))
     (assert (applies (requirement ?r) (ref (str-cat ?a ":" ?w))
       (to (if (eq ?same TRUE) then "current" else (if (eq ?same FALSE) then "historical" else "unknown"))))))
