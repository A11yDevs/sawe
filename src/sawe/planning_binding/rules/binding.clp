;;; Module sawe.binding, version 1 (S-2b): what one planning action is bound to. Table V of the S-2b
;;; specification, row by row, and table Q (observability) beside it: each conclusion names its row.
;;;
;;; Every slot is a fact Python computed before, from what the host composed in code: nothing is read, asked,
;;; instantiated or run here. Rows are mutually exclusive by construction (precedence is written into the
;;; patterns, not left to salience), so exactly one V row and one Q row conclude per action.
;;; Bound is neither an authorization nor a decision; observable never changes the status.

(deftemplate action (slot name (type STRING)) (slot capability (type STRING)) (slot installed (type STRING))
  (slot implementation (type STRING)) (slot contract (type STRING)) (slot verifier (type STRING))
  (slot observer (type STRING)))
(deftemplate binding (slot action (type STRING)) (slot row (type STRING)) (slot status (type STRING)))
(deftemplate observability (slot action (type STRING)) (slot row (type STRING)) (slot observable (type STRING)))

;;; Table V.
(defrule V01 (logical (action (name ?a) (capability "none")))
  => (assert (binding (action ?a) (row "V01") (status "no_direct_capability"))))
(defrule V02 (logical (action (name ?a) (capability "undeclared")))
  => (assert (binding (action ?a) (row "V02") (status "capability_undeclared"))))
(defrule V03 (logical (action (name ?a) (capability "declared") (installed "absent")))
  => (assert (binding (action ?a) (row "V03") (status "capability_not_installed"))))
(defrule V04 (logical (action (name ?a) (capability "declared") (installed "other_adapter")))
  => (assert (binding (action ?a) (row "V04") (status "adapter_mismatch"))))
(defrule V05 (logical (action (name ?a) (capability "declared") (installed "exact") (implementation "unversioned")))
  => (assert (binding (action ?a) (row "V05") (status "implementation_unversioned"))))
(defrule V06 (logical (action (name ?a) (capability "declared") (installed "exact") (implementation "versioned")
                              (contract "named") (verifier "absent")))
  => (assert (binding (action ?a) (row "V06") (status "contract_verifier_missing"))))
(defrule V07 (logical (action (name ?a) (capability "declared") (installed "exact") (implementation "versioned")
                              (contract "named") (verifier "unsupported")))
  => (assert (binding (action ?a) (row "V07") (status "contract_not_supported"))))
(defrule V08 (logical (action (name ?a) (capability "declared") (installed "exact") (implementation "versioned")
                              (contract "named") (verifier "supported")))
  => (assert (binding (action ?a) (row "V08") (status "bound"))))
(defrule V09 (logical (action (name ?a) (capability "declared") (installed "exact") (implementation "versioned")
                              (contract "none")))
  => (assert (binding (action ?a) (row "V09") (status "bound"))))

;;; Table Q.
(defrule Q01 (logical (action (name ?a) (capability "none")))
  => (assert (observability (action ?a) (row "Q01") (observable "none"))))
(defrule Q02 (logical (action (name ?a) (capability "undeclared" | "declared") (observer "installed")))
  => (assert (observability (action ?a) (row "Q02") (observable "true"))))
(defrule Q03 (logical (action (name ?a) (capability "undeclared" | "declared") (observer "absent")))
  => (assert (observability (action ?a) (row "Q03") (observable "false"))))
