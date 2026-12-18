;;; Module sawe.contracts, version 1: what witnesses, and what was known of them before, come to.
;;;
;;; TRUE, FALSE and nil (not known) are the three values. Every conclusion has the support of
;;; what it follows from and goes with it, so neither the order of the facts nor that of the
;;; rules decides anything. Nothing here knows what an effect is, or where a witness came from.

(deffunction both (?a ?b)
  (if (or (eq ?a FALSE) (eq ?b FALSE)) then FALSE else (if (or (eq ?a nil) (eq ?b nil)) then nil else TRUE)))

;;; --- What is given --------------------------------------------------------------------

; One effect of the contract. ``asks``: how surely it has to come from the operation.
; ``complete``: nothing else could be there; ``reason``: why not, or what was looked for.
(deftemplate requirement (slot id (type STRING)) (slot asks (type INTEGER)) (slot complete (type SYMBOL) (allowed-symbols TRUE FALSE))
  (slot reason (type STRING SYMBOL) (default nil)))

; The expression: ``parent`` is -1 in the root, and ``requirement`` is nil but in an effect.
(deftemplate node (slot id (type INTEGER)) (slot operator (type STRING)) (slot parent (type INTEGER)) (slot place (type INTEGER))
  (slot requirement (type STRING SYMBOL)))

; ``when``: "now", or "before" as the last evaluation told of it.
(deftemplate witness (slot when (type STRING)) (slot requirement (type STRING)) (slot ref (type STRING))
  (slot realization (type SYMBOL) (allowed-symbols TRUE FALSE nil)) (slot reference (type SYMBOL) (allowed-symbols TRUE FALSE nil))
  (slot differs (type STRING)) (slot strength (type INTEGER)) (slot applicability (type STRING))
  (slot elsewhere (type STRING SYMBOL)) (slot proven (type SYMBOL) (allowed-symbols TRUE FALSE)))
(deftemplate why (slot requirement (type STRING)) (slot ref (type STRING)) (slot text (type STRING)))
(deftemplate conflict (slot when (type STRING)) (slot requirement (type STRING)) (slot ref (type STRING)) (slot by (type STRING)))
(deftemplate basis (slot when (type STRING)) (slot requirement (type STRING)) (slot ref (type STRING)) (slot of (type STRING)))

; How surely something comes from the operation, from the weakest.
(deftemplate strength (slot is (type INTEGER)) (slot name (type STRING)))

; Something against a premise of a witness, known "before", told by the witness of "now" or "found" against the one of before.
(deftemplate objection (slot id (type INTEGER)) (slot when (type STRING)) (slot requirement (type STRING)) (slot ref (type STRING))
  (slot why (type STRING)) (slot conclusive (type SYMBOL) (allowed-symbols TRUE FALSE)) (multislot by (type STRING)))

;;; --- What was shown before ------------------------------------------------------------

; A witness satisfies its effect only with all it has to be. ``linked``: what one made by
; another operation is not, however surely this one seems to have made it.
(deffunction linked (?asks ?strength ?elsewhere)
  (if (and (neq ?elsewhere nil) (> ?asks 0)) then FALSE else (if (>= ?strength ?asks) then TRUE else nil)))

(deftemplate proven-before (slot requirement) (slot ref))
(defrule it-had-been-proven
  (logical (witness (when "before") (requirement ?r) (ref ?w) (proven TRUE)))
  => (assert (proven-before (requirement ?r) (ref ?w))))
(defrule it-showed-everything
  (logical (witness (when "before") (requirement ?r) (ref ?w) (realization TRUE) (reference TRUE) (strength ?s) (elsewhere ?e))
           (requirement (id ?r) (asks ?asks&:(eq (linked ?asks ?s ?e) TRUE))))
  => (assert (proven-before (requirement ?r) (ref ?w))))

; A refutation stays for good, and a doubt until the same witness is shown again with what raised it in sight.
(deftemplate holds (slot objection))
(defrule a-refutation-stays
  (logical (objection (id ?o) (when "before") (conclusive TRUE)))
  => (assert (holds (objection ?o))))
(defrule a-doubt-stays-until-it-is-shown-again
  (logical (objection (id ?o) (when "before") (conclusive FALSE) (requirement ?r) (ref ?w))
           (not (witness (when "now") (requirement ?r) (ref ?w) (realization TRUE))))
  => (assert (holds (objection ?o))))
(defrule a-doubt-stays-until-what-raised-it-is-in-sight
  (logical (objection (id ?o) (when "before") (conclusive FALSE) (requirement ?r) (ref ?w) (by $? ?one $?))
           (not (basis (when "now") (requirement ?r) (ref ?w) (of ?one))))
  => (assert (holds (objection ?o))))
(defrule what-was-proven-can-be-objected-to
  (logical (objection (id ?o) (when "found") (requirement ?r) (ref ?w)) (proven-before (requirement ?r) (ref ?w)))
  => (assert (holds (objection ?o))))

(deftemplate objected (slot requirement) (slot ref))
(defrule something-is-against-it
  (logical (holds (objection ?o)) (objection (id ?o) (requirement ?r) (ref ?w)))
  => (assert (objected (requirement ?r) (ref ?w))))

; What is remembered: the rest of what was told before neither showed the effect nor says anything against it.
(deftemplate remembered (slot requirement) (slot ref))
(defrule proven-is-remembered
  (logical (proven-before (requirement ?r) (ref ?w)))
  => (assert (remembered (requirement ?r) (ref ?w))))
(defrule objected-is-remembered
  (logical (objected (requirement ?r) (ref ?w)))
  => (assert (remembered (requirement ?r) (ref ?w))))
(defrule disputed-is-remembered
  (logical (conflict (when "before") (requirement ?r) (ref ?w)))
  => (assert (remembered (requirement ?r) (ref ?w))))

;;; --- The witness that counts -----------------------------------------------------------
;;; ``view``: "now" is what this look alone shows; "all" adds what is remembered. Not seeing something
;;; again, or seeing it edited, does not undo what it showed; a conflict, or what is against it, does.

(deftemplate view (slot name))
(deffacts views (view (name "now")) (view (name "all")))
; ``value``: whether it satisfies its effect.
(deftemplate rated (slot view) (slot requirement) (slot ref) (slot value))

; ``from``: which of the two it is told by. ``weighed``: what is against it decides if it was realized.
(deftemplate counts (slot view) (slot requirement) (slot ref) (slot from) (slot weighed) (slot proven))
(defrule what-is-seen-now
  (logical (witness (when "now") (requirement ?r) (ref ?w)))
  => (assert (counts (view "now") (requirement ?r) (ref ?w) (from "now") (weighed FALSE) (proven FALSE))))
(defrule nothing-is-remembered-of-it
  (logical (witness (when "now") (requirement ?r) (ref ?w)) (not (remembered (requirement ?r) (ref ?w))))
  => (assert (counts (view "all") (requirement ?r) (ref ?w) (from "now") (weighed FALSE) (proven FALSE))))
(defrule it-was-never-proven
  (logical (witness (when "now") (requirement ?r) (ref ?w)) (remembered (requirement ?r) (ref ?w))
           (not (proven-before (requirement ?r) (ref ?w))))
  => (assert (counts (view "all") (requirement ?r) (ref ?w) (from "now") (weighed TRUE) (proven FALSE))))
(deftemplate decides-again (slot requirement) (slot ref))
(defrule shown-again
  (logical (rated (view "now") (requirement ?r) (ref ?w) (value TRUE)) (proven-before (requirement ?r) (ref ?w)))
  => (assert (decides-again (requirement ?r) (ref ?w))))
(defrule now-in-conflict
  (logical (conflict (requirement ?r) (ref ?w)) (witness (when "now") (requirement ?r) (ref ?w)) (proven-before (requirement ?r) (ref ?w)))
  => (assert (decides-again (requirement ?r) (ref ?w))))
(defrule now-somebody-else-s
  (logical (witness (when "now") (requirement ?r) (ref ?w) (elsewhere ~nil)) (proven-before (requirement ?r) (ref ?w)))
  => (assert (decides-again (requirement ?r) (ref ?w))))
(defrule the-one-of-now-decides
  (logical (decides-again (requirement ?r) (ref ?w)))
  => (assert (counts (view "all") (requirement ?r) (ref ?w) (from "now") (weighed TRUE) (proven TRUE))))
(defrule the-one-of-before-decides
  (logical (proven-before (requirement ?r) (ref ?w)) (not (decides-again (requirement ?r) (ref ?w))))
  => (assert (counts (view "all") (requirement ?r) (ref ?w) (from "before") (weighed TRUE) (proven TRUE))))
(defrule it-was-never-proven-and-is-not-seen
  (logical (remembered (requirement ?r) (ref ?w)) (not (proven-before (requirement ?r) (ref ?w)))
           (not (witness (when "now") (requirement ?r) (ref ?w))))
  => (assert (counts (view "all") (requirement ?r) (ref ?w) (from "before") (weighed TRUE) (proven FALSE))))

; It is of the past, unless something is against it and what it is now can still be told.
(deftemplate applies (slot view) (slot requirement) (slot ref) (slot to))
(defrule it-applies-as-seen-now
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (from "now")) (witness (when "now") (requirement ?r) (ref ?w) (applicability ?a)))
  => (assert (applies (view ?v) (requirement ?r) (ref ?w) (to ?a))))
(defrule it-is-objected-to-and-still-seen
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (from "before")) (objected (requirement ?r) (ref ?w))
           (witness (when "now") (requirement ?r) (ref ?w) (applicability ?a)))
  => (assert (applies (view ?v) (requirement ?r) (ref ?w) (to ?a))))
(defrule it-is-of-the-past
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (from "before"))
           (not (and (objected (requirement ?r) (ref ?w)) (witness (when "now") (requirement ?r) (ref ?w)))))
  => (assert (applies (view ?v) (requirement ?r) (ref ?w) (to "historical"))))

; Who else has proof of it. That it is not seen again says nothing of who else has it.
(deftemplate disputed (slot view) (slot requirement) (slot ref) (slot by))
(defrule disputed-now
  (logical (counts (view ?v) (requirement ?r) (ref ?w)) (conflict (when "now") (requirement ?r) (ref ?w) (by ?o)))
  => (assert (disputed (view ?v) (requirement ?r) (ref ?w) (by ?o))))
(defrule disputed-before
  (logical (counts (view "all") (requirement ?r) (ref ?w)) (conflict (when "before") (requirement ?r) (ref ?w) (by ?o)))
  => (assert (disputed (view "all") (requirement ?r) (ref ?w) (by ?o))))

; What is against it. Once proven, what the witness of now says against itself is only that it sees less.
(deftemplate against (slot view) (slot requirement) (slot ref) (slot objection) (slot conclusive))
(defrule the-witness-of-now-says-so
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (from "now") (proven FALSE))
           (objection (id ?o) (when "now") (requirement ?r) (ref ?w) (conclusive ?c)))
  => (assert (against (view ?v) (requirement ?r) (ref ?w) (objection ?o) (conclusive ?c))))
(defrule it-still-holds
  (logical (counts (view "all") (requirement ?r) (ref ?w)) (holds (objection ?o))
           (objection (id ?o) (requirement ?r) (ref ?w) (conclusive ?c)))
  => (assert (against (view "all") (requirement ?r) (ref ?w) (objection ?o) (conclusive ?c))))
; What refutes it leaves nothing to doubt.
(deftemplate stands (slot view) (slot requirement) (slot ref) (slot objection))
(defrule a-refutation-stands
  (logical (against (view ?v) (requirement ?r) (ref ?w) (objection ?o) (conclusive TRUE)))
  => (assert (stands (view ?v) (requirement ?r) (ref ?w) (objection ?o))))
(defrule a-doubt-stands-if-nothing-refutes-it
  (logical (against (view ?v) (requirement ?r) (ref ?w) (objection ?o) (conclusive FALSE))
           (counts (view ?v) (requirement ?r) (ref ?w) (weighed ?weighed))
           (not (and (test (eq ?weighed TRUE)) (against (view ?v) (requirement ?r) (ref ?w) (conclusive TRUE)))))
  => (assert (stands (view ?v) (requirement ?r) (ref ?w) (objection ?o))))

; One whose premise was refuted shows the effect no more, and one in doubt may not.
(deftemplate realized (slot view) (slot requirement) (slot ref) (slot value))
(defrule realized-as-told
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (from ?when) (weighed ?weighed))
           (witness (when ?when) (requirement ?r) (ref ?w) (realization ?value))
           (not (and (test (eq ?weighed TRUE)) (against (view ?v) (requirement ?r) (ref ?w)))))
  => (assert (realized (view ?v) (requirement ?r) (ref ?w) (value ?value))))
(defrule realized-is-refuted
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (weighed TRUE))
           (exists (against (view ?v) (requirement ?r) (ref ?w) (conclusive TRUE))))
  => (assert (realized (view ?v) (requirement ?r) (ref ?w) (value FALSE))))
(defrule realized-is-in-doubt
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (from ?when) (weighed TRUE))
           (witness (when ?when) (requirement ?r) (ref ?w) (realization ?value))
           (exists (against (view ?v) (requirement ?r) (ref ?w)))
           (not (against (view ?v) (requirement ?r) (ref ?w) (conclusive TRUE))))
  => (assert (realized (view ?v) (requirement ?r) (ref ?w) (value (if (eq ?value FALSE) then FALSE else nil)))))

;;; --- One effect, one witness at a time ---------------------------------------------------

; ``shows``: without what contradicts it. What one lacks is never taken from another.
(deftemplate shows (slot view) (slot requirement) (slot ref) (slot value))
(defrule what-it-shows
  (logical (counts (view ?v) (requirement ?r) (ref ?w) (from ?when)) (realized (view ?v) (requirement ?r) (ref ?w) (value ?done))
           (witness (when ?when) (requirement ?r) (ref ?w) (reference ?about) (strength ?s) (elsewhere ?e)) (requirement (id ?r) (asks ?asks)))
  => (assert (shows (view ?v) (requirement ?r) (ref ?w) (value (both (both ?done ?about) (linked ?asks ?s ?e))))))
(defrule rated-by-what-it-shows
  (logical (shows (view ?v) (requirement ?r) (ref ?w) (value ?value))
           (not (and (test (eq ?value TRUE)) (disputed (view ?v) (requirement ?r) (ref ?w)))))
  => (assert (rated (view ?v) (requirement ?r) (ref ?w) (value ?value))))
(defrule rated-as-disputed
  (logical (shows (view ?v) (requirement ?r) (ref ?w) (value TRUE)) (exists (disputed (view ?v) (requirement ?r) (ref ?w))))
  => (assert (rated (view ?v) (requirement ?r) (ref ?w) (value nil))))

(deftemplate satisfied (slot view) (slot requirement) (slot value))
(defrule satisfied-by-a-witness
  (logical (requirement (id ?r)) (view (name ?v)) (exists (rated (view ?v) (requirement ?r) (value TRUE))))
  => (assert (satisfied (view ?v) (requirement ?r) (value TRUE))))
(defrule not-known-by-a-witness
  (logical (requirement (id ?r)) (view (name ?v)) (exists (rated (view ?v) (requirement ?r) (value nil)))
           (not (rated (view ?v) (requirement ?r) (value TRUE))))
  => (assert (satisfied (view ?v) (requirement ?r) (value nil))))
(defrule not-known-for-all-that-was-seen
  (logical (requirement (id ?r) (complete FALSE)) (view (name ?v)) (not (rated (view ?v) (requirement ?r) (value TRUE))))
  => (assert (satisfied (view ?v) (requirement ?r) (value nil))))
(defrule denied-by-a-complete-look
  (logical (requirement (id ?r) (complete TRUE)) (view (name ?v)) (not (rated (view ?v) (requirement ?r) (value ~FALSE))))
  => (assert (satisfied (view ?v) (requirement ?r) (value FALSE))))

; Nothing this operation may have done was found, and nothing else could be there.
; An effect that was done, but not as asked, is not satisfied and is not absent.
(deftemplate absent (slot requirement))
(defrule it-is-absent
  (logical (requirement (id ?r) (complete TRUE))
           (not (and (counts (view "all") (requirement ?r) (ref ?w) (from ?when)) (witness (when ?when) (requirement ?r) (ref ?w) (elsewhere nil)))))
  => (assert (absent (requirement ?r))))

;;; --- The witness that shows most, and why that is not enough --------------------------------

(deffunction rank (?value) (switch ?value (case TRUE then 2) (case nil then 1) (case FALSE then 0)))
(deftemplate score (slot view) (slot requirement) (slot ref) (slot points))
(defrule how-much-it-shows
  (logical (rated (view ?v) (requirement ?r) (ref ?w) (value ?value)) (realized (view ?v) (requirement ?r) (ref ?w) (value ?done))
           (counts (view ?v) (requirement ?r) (ref ?w) (from ?when) (proven ?proven)) (applies (view ?v) (requirement ?r) (ref ?w) (to ?a))
           (witness (when ?when) (requirement ?r) (ref ?w) (reference ?about) (strength ?s)))
  => (assert (score (view ?v) (requirement ?r) (ref ?w) (points
       (+ (* 144 (rank ?value)) (* 48 (rank ?about)) (* 16 (rank ?done)) (* 4 ?s)
          (if (eq ?proven TRUE) then 2 else 0) (if (eq ?a "current") then 1 else 0))))))
(deftemplate best (slot view) (slot requirement) (slot ref))
(defrule the-one-that-shows-most
  (logical (score (view ?v) (requirement ?r) (ref ?w) (points ?p))
           (not (score (view ?v) (requirement ?r) (points ?more&:(> ?more ?p))))
           (not (score (view ?v) (requirement ?r) (points ?p) (ref ?before&:(< (str-compare ?before ?w) 0)))))
  => (assert (best (view ?v) (requirement ?r) (ref ?w))))

; ``turn``: the order they are told in.
(deftemplate reason (slot view) (slot requirement) (slot ref) (slot turn) (slot text))
(deftemplate lacks (slot view) (slot requirement) (slot ref) (slot value))
(defrule it-lacks-something
  (logical (rated (view ?v) (requirement ?r) (ref ?w) (value ?value&~TRUE)))
  => (assert (lacks (view ?v) (requirement ?r) (ref ?w) (value ?value))))
(defrule the-domain-says-why
  (logical (lacks (view ?v) (requirement ?r) (ref ?w)) (counts (view ?v) (requirement ?r) (ref ?w) (from "now"))
           (why (requirement ?r) (ref ?w) (text ?text)))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 0) (text ?text))))
(defrule what-is-against-it-says-why
  (logical (lacks (view ?v) (requirement ?r) (ref ?w)) (stands (view ?v) (requirement ?r) (ref ?w) (objection ?o)) (objection (id ?o) (why ?text)))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 0) (text ?text))))
(defrule because-it-is-disputed
  (logical (lacks (view ?v) (requirement ?r) (ref ?w)) (exists (disputed (view ?v) (requirement ?r) (ref ?w))))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 1) (text "conflicting_evidence"))))
(defrule because-nobody-knows-if-it-was-done
  (logical (lacks (view ?v) (requirement ?r) (ref ?w)) (realized (view ?v) (requirement ?r) (ref ?w) (value nil))
           (not (reason (view ?v) (requirement ?r) (ref ?w) (turn 0 | 1))))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 2) (text "realization_not_known"))))
(defrule because-it-is-about-something-else
  (logical (lacks (view ?v) (requirement ?r) (ref ?w)) (counts (view ?v) (requirement ?r) (ref ?w) (from ?when))
           (witness (when ?when) (requirement ?r) (ref ?w) (reference FALSE) (differs ?d)))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 3)
               (text (if (eq ?d "") then "another_reference" else (str-cat "another_reference:" ?d))))))
(defrule because-nobody-knows-what-it-is-about
  (logical (lacks (view ?v) (requirement ?r) (ref ?w) (value nil)) (counts (view ?v) (requirement ?r) (ref ?w) (from ?when))
           (witness (when ?when) (requirement ?r) (ref ?w) (reference nil)))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 3) (text "reference_not_known"))))
(defrule because-somebody-else-made-it
  (logical (lacks (view ?v) (requirement ?r) (ref ?w)) (counts (view ?v) (requirement ?r) (ref ?w) (from ?when))
           (witness (when ?when) (requirement ?r) (ref ?w) (elsewhere ~nil)))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 4) (text "made_by_another_operation"))))
(defrule because-nothing-links-it-surely-enough
  (logical (lacks (view ?v) (requirement ?r) (ref ?w) (value nil)) (counts (view ?v) (requirement ?r) (ref ?w) (from ?when))
           (requirement (id ?r) (asks ?asks)) (strength (is ?s) (name ?name))
           (witness (when ?when) (requirement ?r) (ref ?w) (elsewhere nil) (strength ?s&:(< ?s ?asks))))
  => (assert (reason (view ?v) (requirement ?r) (ref ?w) (turn 4) (text (str-cat "attribution_" ?name)))))

; Why the effect is not satisfied, when that is not in any witness (``ref`` is "").
(defrule because-nothing-was-found
  (logical (requirement (id ?r) (complete ?c) (reason ?why)) (view (name ?v)) (not (best (view ?v) (requirement ?r))))
  => (assert (reason (view ?v) (requirement ?r) (ref "") (turn 5)
               (text (if (neq ?why nil) then ?why else (if (eq ?c TRUE) then "nothing_found" else "not_fully_observed"))))))
(defrule because-there-may-be-another-one
  (logical (requirement (id ?r) (reason ?why)) (satisfied (view ?v) (requirement ?r) (value nil))
           (best (view ?v) (requirement ?r) (ref ?w)) (rated (view ?v) (requirement ?r) (ref ?w) (value FALSE)))
  => (assert (reason (view ?v) (requirement ?r) (ref "") (turn 5) (text (if (neq ?why nil) then ?why else "not_fully_observed")))))

; What was shown before is what holds, and this look by itself tells less.
(deftemplate sees-less (slot requirement))
(defrule this-look-sees-less
  (logical (satisfied (view "now") (requirement ?r) (value ~TRUE)) (best (view "all") (requirement ?r) (ref ?w))
           (counts (view "all") (requirement ?r) (ref ?w) (from "before")) (not (against (view "all") (requirement ?r) (ref ?w))))
  => (assert (sees-less (requirement ?r))))

;;; --- The expression ---------------------------------------------------------------------

(deftemplate value (slot node) (slot is))
(defrule the-value-of-an-effect
  (logical (node (id ?n) (requirement ?r&~nil)) (satisfied (view "all") (requirement ?r) (value ?value)))
  => (assert (value (node ?n) (is ?value))))
(defrule all-of-them
  (logical (node (id ?n) (operator "all_of")) (exists (node (parent ?n))) (forall (node (id ?c) (parent ?n)) (value (node ?c) (is TRUE))))
  => (assert (value (node ?n) (is TRUE))))
(defrule not-all-of-them
  (logical (node (id ?n) (operator "all_of")) (exists (node (id ?c) (parent ?n)) (value (node ?c) (is FALSE))))
  => (assert (value (node ?n) (is FALSE))))
(defrule any-of-them
  (logical (node (id ?n) (operator "any_of")) (exists (node (id ?c) (parent ?n)) (value (node ?c) (is TRUE))))
  => (assert (value (node ?n) (is TRUE))))
(defrule none-of-them
  (logical (node (id ?n) (operator "any_of")) (exists (node (parent ?n))) (forall (node (id ?c) (parent ?n)) (value (node ?c) (is FALSE))))
  => (assert (value (node ?n) (is FALSE))))
(defrule nobody-knows-if-all
  (logical (node (id ?n) (operator "all_of")) (forall (node (id ?c) (parent ?n)) (value (node ?c)))
           (exists (node (id ?c) (parent ?n)) (value (node ?c) (is nil)))
           (not (and (node (id ?c) (parent ?n)) (value (node ?c) (is FALSE)))))
  => (assert (value (node ?n) (is nil))))
(defrule nobody-knows-if-any
  (logical (node (id ?n) (operator "any_of")) (forall (node (id ?c) (parent ?n)) (value (node ?c)))
           (exists (node (id ?c) (parent ?n)) (value (node ?c) (is nil)))
           (not (and (node (id ?c) (parent ?n)) (value (node ?c) (is TRUE)))))
  => (assert (value (node ?n) (is nil))))

; ``because``: the nodes that make the expression true, or that keep it from being true.
(deftemplate because (slot node) (slot requirement) (slot value))
(defrule the-expression-itself
  (logical (node (id ?n) (parent -1) (requirement ?r)) (value (node ?n) (is ?value)))
  => (assert (because (node ?n) (requirement ?r) (value (if (eq ?value TRUE) then TRUE else FALSE)))))
(defrule all-its-parts-make-it-true
  (logical (because (node ?n) (value TRUE)) (node (id ?n) (operator "all_of")) (node (id ?c) (parent ?n) (requirement ?r)))
  => (assert (because (node ?c) (requirement ?r) (value TRUE))))
(defrule the-first-true-alternative-makes-it-true
  (logical (because (node ?n) (value TRUE)) (node (id ?n) (operator "any_of")) (node (id ?c) (parent ?n) (place ?p) (requirement ?r))
           (value (node ?c) (is TRUE)) (not (and (node (id ?o) (parent ?n) (place ?q&:(< ?q ?p))) (value (node ?o) (is TRUE)))))
  => (assert (because (node ?c) (requirement ?r) (value TRUE))))
(defrule its-parts-that-are-not-true-impede-it
  (logical (because (node ?n) (value FALSE)) (node (id ?c) (parent ?n) (requirement ?r)) (value (node ?c) (is ~TRUE)))
  => (assert (because (node ?c) (requirement ?r) (value FALSE))))
