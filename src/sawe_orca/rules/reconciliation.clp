;;; Module sawe_orca.reconciliation, version 1 (S-1b2, D-R3): the legacy rule of the Orca host, table H.
;;; An operation dispatched without a purpose (not followed) whose worker ended failed or cancelled is settled
;;; failed, as sawe reconcile always did; every other one ends as the core concludes. Loaded after
;;; sawe.reconciliation, whose ``end-observed`` and ``host-settles`` it uses.

(deftemplate orca-end (slot operation (type STRING)) (slot followed (type STRING)) (slot claim (type STRING)))

(defrule H03 (logical (end-observed (operation ?o)) (orca-end (operation ?o) (followed "false") (claim "failed" | "cancelled")))
  => (assert (host-settles (operation ?o) (state "failed") (row "H03"))))
