;;; Module sawe.reconciliation, version 1 (S-1b2): what the end of an execution, observed from outside the
;;; journal, lets the journal record of one operation. Tables S (source) and O (operation) of the S-1b2
;;; specification, row by row: each conclusion names the row it comes from.
;;;
;;; Only the end of the worker is ever concluded (worker_completed), never the outcome of the effect: that is
;;; for the verdict of the effect (F03). A host may ask another state through ``host-settles``; this module
;;; admits only ``failed`` there, and only where it would have concluded worker_completed.
;;; Everything here is a fact computed by Python before: identity, completeness and currency of each reading,
;;; and whether the operation changed in the journal while it was observed. Nothing is read or written here.

(deftemplate operation (slot id (type STRING)) (slot state (type STRING)) (slot identity (type STRING))
  (slot revision-changed (type STRING)) (slot observer (type STRING)))
(deftemplate reading (slot operation (type STRING)) (slot source (type STRING)) (slot identity (type STRING))
  (slot complete (type STRING)) (slot current (type STRING)) (slot worker (type STRING)))
; Extension point of a host module: the state it asks instead of worker_completed, and its own row.
(deftemplate host-settles (slot operation (type STRING)) (slot state (type STRING)) (slot row (type STRING)))

(deftemplate source-verdict (slot operation (type STRING)) (slot source (type STRING)) (slot row (type STRING))
  (slot verdict (type STRING)) (slot code (type STRING SYMBOL)) (slot worker (type STRING SYMBOL)))
(deftemplate outcome (slot operation (type STRING)) (slot row (type STRING)) (slot kind (type STRING))
  (slot code (type STRING SYMBOL)))
(deftemplate settle (slot operation (type STRING)) (slot row (type STRING)) (slot state (type STRING)))
(deftemplate end-observed (slot operation (type STRING)))

;;; Table S: one reading of one source.
(defrule S01 (logical (reading (operation ?o) (source ?s) (identity "conflict")))
  => (assert (source-verdict (operation ?o) (source ?s) (row "S01") (verdict "reason") (code "execution_identity_conflict"))))
(defrule S02 (logical (reading (operation ?o) (source ?s) (identity "unknown")))
  => (assert (source-verdict (operation ?o) (source ?s) (row "S02") (verdict "reason") (code "execution_identity_unknown"))))
(defrule S03 (logical (reading (operation ?o) (source ?s) (identity "match") (complete "false") (current "unknown")))
  => (assert (source-verdict (operation ?o) (source ?s) (row "S03") (verdict "reason") (code "execution_incomplete"))))
(defrule S04 (logical (reading (operation ?o) (source ?s) (identity "match") (complete "false") (current "true" | "false")))
  => (assert (source-verdict (operation ?o) (source ?s) (row "S04") (verdict "impossible"))))
(defrule S05 (logical (reading (operation ?o) (source ?s) (identity "match") (complete "true") (current "unknown")))
  => (assert (source-verdict (operation ?o) (source ?s) (row "S05") (verdict "reason") (code "freshness_unknown"))))
(defrule S06 (logical (reading (operation ?o) (source ?s) (identity "match") (complete "true") (current "false")))
  => (assert (source-verdict (operation ?o) (source ?s) (row "S06") (verdict "reason") (code "source_stale"))))
(defrule S07 (logical (reading (operation ?o) (source ?s) (identity "match") (complete "true") (current "true") (worker ?w)))
  => (assert (source-verdict (operation ?o) (source ?s) (row "S07") (verdict "attributed") (worker ?w))))

;;; Table O: the operation. ``?ok``: active, identified, unchanged and read; below it, what the readings say.
(defrule O01 (logical (operation (id ?o) (state "terminal")))
  => (assert (outcome (operation ?o) (row "O01") (kind "not_active"))))
(defrule O02 (logical (operation (id ?o) (state "intended")))
  => (assert (outcome (operation ?o) (row "O02") (kind "identity_unknown") (code "execution_identity_unknown"))))
(defrule O03 (logical (operation (id ?o) (state "worker_completed")))
  => (assert (outcome (operation ?o) (row "O03") (kind "already_ended"))))
(defrule O04 (logical (operation (id ?o) (state "submitted" | "uncertain") (identity "none")))
  => (assert (outcome (operation ?o) (row "O04") (kind "identity_unknown") (code "execution_identity_unknown"))))
(defrule O05 (logical (operation (id ?o) (state "submitted" | "uncertain") (identity "attempt_receipt" | "registered")
                                 (revision-changed "true")))
  => (assert (outcome (operation ?o) (row "O05") (kind "journal_changed") (code "journal_changed"))))
(defrule O06 (logical (operation (id ?o) (state "submitted" | "uncertain") (identity "attempt_receipt" | "registered")
                                 (revision-changed "false") (observer "unobserved")))
  => (assert (outcome (operation ?o) (row "O06") (kind "abstain") (code "execution_unobserved"))))
(defrule O07 (logical (operation (id ?o) (state "submitted" | "uncertain") (identity "attempt_receipt" | "registered")
                                 (revision-changed "false") (observer "invalid")))
  => (assert (outcome (operation ?o) (row "O07") (kind "abstain") (code "invalid_reading"))))

(deftemplate read (slot operation (type STRING)))
(defrule it-was-read (logical (operation (id ?o) (state "submitted" | "uncertain") (identity "attempt_receipt" | "registered")
                                         (revision-changed "false") (observer "readings")))
  => (assert (read (operation ?o))))

; A reading that cannot be (S04) leaves nothing to conclude of its operation.
(defrule impossible-reading (logical (read (operation ?o)) (source-verdict (operation ?o) (verdict "impossible")))
  => (assert (outcome (operation ?o) (row "S04") (kind "impossible"))))
(defrule O08 (logical (read (operation ?o)) (not (source-verdict (operation ?o) (verdict "impossible")))
                      (exists (source-verdict (operation ?o) (verdict "reason"))))
  => (assert (outcome (operation ?o) (row "O08") (kind "abstain") (code "source_reasons"))))

(deftemplate clean (slot operation (type STRING)))
(defrule no-reason (logical (read (operation ?o)) (not (source-verdict (operation ?o) (verdict "reason" | "impossible"))))
  => (assert (clean (operation ?o))))
(defrule O09 (logical (clean (operation ?o)) (not (source-verdict (operation ?o) (verdict "attributed"))))
  => (assert (outcome (operation ?o) (row "O09") (kind "impossible"))))
(defrule O10 (logical (clean (operation ?o)) (exists (source-verdict (operation ?o) (verdict "attributed") (worker ?a))
                                                     (source-verdict (operation ?o) (verdict "attributed") (worker ~?a))))
  => (assert (outcome (operation ?o) (row "O10") (kind "abstain") (code "executions_disagree"))))

(deftemplate said (slot operation (type STRING)) (slot worker (type STRING)))
(defrule all-say-one-thing (logical (clean (operation ?o)) (source-verdict (operation ?o) (verdict "attributed") (worker ?w))
                                    (not (source-verdict (operation ?o) (verdict "attributed") (worker ~?w))))
  => (assert (said (operation ?o) (worker ?w))))
(defrule O11 (logical (said (operation ?o) (worker "queued" | "running")))
  => (assert (outcome (operation ?o) (row "O11") (kind "wait") (code "execution_running"))))
(defrule O12 (logical (said (operation ?o) (worker "unknown")))
  => (assert (outcome (operation ?o) (row "O12") (kind "abstain") (code "execution_unknown"))))
(defrule ended (logical (said (operation ?o) (worker "ended")))
  => (assert (end-observed (operation ?o))))
(defrule O13 (logical (end-observed (operation ?o)) (not (host-settles (operation ?o))))
  => (assert (outcome (operation ?o) (row "O13") (kind "end_observed")) (settle (operation ?o) (row "O13") (state "worker_completed"))))
(defrule O14 (logical (end-observed (operation ?o)) (host-settles (operation ?o) (state "failed") (row ?h)))
  => (assert (outcome (operation ?o) (row "O14") (kind "end_observed") (code ?h)) (settle (operation ?o) (row "O14") (state "failed"))))
; Anything else a host asks is not admitted: nothing is settled.
(defrule host-asks-what-is-not-admitted (logical (end-observed (operation ?o)) (host-settles (operation ?o) (state ~"failed")))
  => (assert (outcome (operation ?o) (row "O14") (kind "impossible") (code "host_state_not_admitted"))))
