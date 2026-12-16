;;; Module sawe_dev.effects, version 1: what each effect of software development asks of what was seen.
;;;
;;;   head_advanced      a revision this operation delivered, past the one it started from
;;;   report_published   a report of the type and about the revision that were asked
;;;   findings_answered  the same, and it answers every finding asked. An answer is not a resolution
;;;   findings_assessed  the same, and it assesses every one, having considered all there was. Leaving
;;;                      a finding open is assessing it
;;;
;;; The conclusions are in the words of sawe.witnesses.

;;; --- What is given, besides the reports ------------------------------------------------

; ``reference``: "start" is the snapshot the operation was registered with, "produced" a revision it delivered
; and "own" either of them. ``previous``: what has to be true of the earlier assessments of the same role.
(deftemplate wanted (slot requirement (type STRING)) (slot effect (type STRING)) (slot type (type STRING SYMBOL))
  (slot reference (type STRING SYMBOL)) (slot previous (type STRING SYMBOL)))
(deftemplate start (slot head (type STRING SYMBOL)) (slot base (type STRING SYMBOL)) (slot source (type STRING SYMBOL)))
(deftemplate now (slot head (type STRING SYMBOL)) (slot base (type STRING SYMBOL)))
; A publication of this role since the dispatch, in the version it has. ``link``: how surely it comes from it, if
; anything says so; ``claimed``: a command of this dispatch published it.
(deftemplate version (slot ref (type STRING)) (slot n (type INTEGER)) (slot head (type STRING SYMBOL)) (slot base (type STRING SYMBOL))
  (slot link (type STRING SYMBOL)) (slot claimed (allowed-symbols TRUE FALSE)))
; Other operations with proof of having published a report.
(deftemplate published-by (slot report (type STRING)) (slot operation (type STRING)))
; What this operation delivered; only a part of the name of some; and whether every push of it was seen.
(deftemplate revision (slot head (type STRING)) (slot created (allowed-symbols TRUE FALSE)))
(deftemplate unidentified (slot head (type STRING)))
(deftemplate pushes (slot whole (allowed-symbols TRUE FALSE)))
; A place where publications of this work are, and that was not read: what is not seen may be there.
(deftemplate unlisted (slot place (type STRING)))
; See the module sawe_dev.doubts.
(deftemplate doubt (slot ref (type STRING)) (slot finding (type STRING)) (multislot by (type STRING)))

(deffunction counted (?text ?lacking) (str-cat ?text ":" ?lacking "_of_" (length$ (find-all-facts ((?a asked)) TRUE))))

;;; --- What there was to see ---------------------------------------------------------------

(defrule nothing-to-read
  (logical (work (published FALSE)) (wanted (requirement ?r)))
  => (assert (looked (requirement ?r) (complete FALSE) (reason "nothing_published_yet"))))
(defrule the-head-is-not-known
  (logical (work (published TRUE)) (wanted (requirement ?r) (effect "head_advanced")) (now (head nil)))
  => (assert (looked (requirement ?r) (complete FALSE) (reason "head_not_read"))))
(defrule only-all-its-pushes-tell-that-it-did-not-advance  ; it may have been advanced and moved back
  (logical (work (published TRUE)) (wanted (requirement ?r) (effect "head_advanced")) (now (head ~nil)) (pushes (whole ?whole)))
  => (assert (looked (requirement ?r) (complete ?whole) (reason (if (eq ?whole TRUE) then "head_not_advanced" else "pushes_not_all_seen")))))

; A publication that could not be accepted may be of these types, unless it says it is of another one that is known.
(deftemplate may-be (slot n) (slot type))
(defrule it-says-it-is (logical (report (n ?n) (read FALSE) (type ?type&~nil))) => (assert (may-be (n ?n) (type ?type))))
(defrule it-may-be-any
  (logical (report (n ?n) (read FALSE) (type ?type)) (not (known (type ?type))) (known (type ?any)))
  => (assert (may-be (n ?n) (type ?any))))
(deftemplate hidden (slot requirement))
(defrule what-was-asked-may-be-unreadable
  (logical (work (since ?since)) (wanted (requirement ?r) (type ?type&~nil)) (may-be (n ?n) (type ?type))
           (report (n ?n) (at ?at&:(or (eq ?at nil) (>= ?at ?since)))))
  => (assert (hidden (requirement ?r))))
(defrule some-could-not-be-read
  (logical (work (published TRUE)) (wanted (requirement ?r)) (exists (hidden (requirement ?r))))
  => (assert (looked (requirement ?r) (complete FALSE) (reason "unreadable_publication"))))
(defrule some-may-not-have-been-told-of
  (logical (work (published TRUE)) (wanted (requirement ?r) (type ~nil)) (exists (unlisted)) (not (hidden (requirement ?r))))
  => (assert (looked (requirement ?r) (complete FALSE) (reason "publications_not_all_read"))))
(defrule all-could-be-read
  (logical (work (published TRUE)) (wanted (requirement ?r) (type ~nil)) (not (hidden (requirement ?r))) (not (unlisted)))
  => (assert (looked (requirement ?r) (complete TRUE) (reason "no_publication_of_this_role"))))

;;; --- A revision ----------------------------------------------------------------------------

; Whether it is past the one it started from. One this operation created is, even if it was
; registered later than that; one it only moved the branch to may be where it had started.
(deftemplate delivered (slot head) (slot value))
(defrule it-created-it-or-there-was-none
  (logical (start (source ?from)) (revision (head ?h) (created ?c&:(or (eq ?c TRUE) (eq ?from "no_pull_request")))))
  => (assert (delivered (head ?h) (value TRUE))))
(defrule it-moved-the-branch-to-it
  (logical (start (head ?s) (source ~"no_pull_request")) (revision (head ?h) (created FALSE)))
  => (assert (delivered (head ?h) (value (if (eq ?s nil) then nil else (if (eq ?h ?s) then FALSE else TRUE))))))

(defrule a-delivered-revision
  (logical (wanted (requirement ?r) (effect "head_advanced")) (delivered (head ?h) (value ?value)))
  => (bind ?w (str-cat "revision:" ?h))
     (assert (candidate (requirement ?r) (ref ?w) (strength "confirmed"))
             (condition (requirement ?r) (ref ?w) (value ?value)
               (why (if (eq ?value TRUE) then nil else (if (eq ?value nil) then "start_not_known" else "head_not_advanced"))))
             (about (requirement ?r) (ref ?w) (value (if (eq ?value nil) then nil else TRUE)))))
(defrule a-revision-nobody-can-name
  (logical (wanted (requirement ?r) (effect "head_advanced")) (unidentified (head ?h)))
  => (bind ?w (str-cat "revision:" ?h))
     (assert (candidate (requirement ?r) (ref ?w) (strength "associated"))
             (condition (requirement ?r) (ref ?w) (value nil) (why "revision_not_identified"))))
(defrule somebody-advanced-it  ; and nothing says who: it may have been this operation
  (logical (wanted (requirement ?r) (effect "head_advanced")) (now (head ?h&~nil)) (start (head ?s&~?h) (source ?from))
           (not (revision (head ?h))))
  => (bind ?w (str-cat "revision:" ?h))
     (bind ?known (if (or (neq ?s nil) (eq ?from "no_pull_request")) then TRUE else nil))
     (assert (candidate (requirement ?r) (ref ?w))
             (condition (requirement ?r) (ref ?w) (value ?known) (why (if (eq ?known TRUE) then "advanced_by_somebody" else "start_not_known")))
             (about (requirement ?r) (ref ?w) (value ?known))))
(defrule a-revision-applies-while-it-is-the-head
  (logical (now (head ?now&~nil)) (wanted (requirement ?r) (effect "head_advanced")) (candidate (requirement ?r) (ref ?w)))
  => (assert (applies (requirement ?r) (ref ?w) (to (if (eq ?w (str-cat "revision:" ?now)) then "current" else "historical")))))

;;; --- A publication ----------------------------------------------------------------------------

(defrule a-publication
  (logical (wanted (requirement ?r) (type ~nil)) (version (ref ?v) (n ?n) (link ?link)) (report (n ?n) (at ?at)))
  => (assert (candidate (requirement ?r) (ref ?v) (strength (if (neq ?link nil) then ?link else (if (eq ?at nil) then "none" else "consistent"))))))
(defrule of-the-type-it-is
  (logical (wanted (requirement ?r) (type ?type&~nil)) (version (ref ?v) (n ?n)) (report (n ?n) (type ?is)))
  => (assert (condition (requirement ?r) (ref ?v) (value (if (eq ?is ?type) then TRUE else FALSE))
       (why (if (eq ?is ?type) then nil else (str-cat "another_type:" ?is))))))
(defrule nobody-validated-it
  (logical (wanted (requirement ?r) (type ~nil)) (version (ref ?v) (n ?n)) (report (n ?n) (validated FALSE)))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "not_validated"))))
(defrule nobody-knows-when-it-was-published
  (logical (wanted (requirement ?r) (type ~nil)) (version (ref ?v) (n ?n)) (report (n ?n) (at nil)))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "publication_date_not_known"))))
(defrule a-developer-says-what-was-delivered
  (logical (wanted (requirement ?r) (type ~nil)) (version (ref ?v) (n ?n)) (report (n ?n) (role "developer") (state ~"PUBLISHED")))
  => (assert (condition (requirement ?r) (ref ?v) (value FALSE) (why "delivery_not_published"))))

(defrule it-applies-to-what-it-is-about
  (logical (wanted (requirement ?r) (type ~nil)) (version (ref ?v) (head ?h) (base ?b)) (now (head ?nh) (base ?nb)))
  => (bind ?same (both (same ?h ?nh) (same ?b ?nb)))
     (assert (applies (requirement ?r) (ref ?v) (to (if (eq ?same TRUE) then "current" else (if (eq ?same FALSE) then "historical" else "unknown"))))))
(defrule about-the-start
  (logical (wanted (requirement ?r) (reference "start")) (version (ref ?v) (head ?h) (base ?b)) (start (head ?sh) (base ?sb)))
  => (assert (about (requirement ?r) (ref ?v) (value (both (same ?h ?sh) (same ?b ?sb))))))
(defrule about-another-head
  (logical (wanted (requirement ?r) (reference "start")) (version (ref ?v) (head ?h)) (start (head ?s&:(eq (same ?h ?s) FALSE))))
  => (assert (differs (requirement ?r) (ref ?v) (what "head"))))
(defrule about-another-base
  (logical (wanted (requirement ?r) (reference "start")) (version (ref ?v) (base ?b)) (start (base ?s&:(eq (same ?b ?s) FALSE))))
  => (assert (differs (requirement ?r) (ref ?v) (what "base"))))
(defrule about-what-it-produced
  (logical (wanted (requirement ?r) (reference "produced" | "own")) (version (ref ?v) (head ?h)) (delivered (head ?h) (value TRUE)))
  => (assert (about (requirement ?r) (ref ?v) (value TRUE))))
(defrule about-where-it-pushed-or-started  ; a correction may only dispute, which asks for no commit
  (logical (wanted (requirement ?r) (reference "own")) (version (ref ?v) (head ?h&~nil))
           (or (revision (head ?h)) (start (head ?h))))
  => (assert (about (requirement ?r) (ref ?v) (value TRUE))))
(defrule about-the-start-and-not-what-it-produced
  (logical (wanted (requirement ?r) (reference "produced")) (version (ref ?v) (head ?h&~nil)) (start (head ?h))
           (not (delivered (head ?h) (value TRUE))))
  => (assert (about (requirement ?r) (ref ?v) (value FALSE)) (differs (requirement ?r) (ref ?v) (what "head"))))

(defrule somebody-else-has-proof-of-it
  (logical (wanted (requirement ?r) (type ~nil)) (version (ref ?v) (n ?n) (claimed ?claimed)) (report (n ?n) (id ?id))
           (published-by (report ?id) (operation ?other)))
  => (assert (contender (requirement ?r) (ref ?v) (by ?other) (claimed ?claimed))))

;;; --- The findings it answers or assesses ---------------------------------------------------------

; A report of the type that was asked, which somebody validated: what it says counts.
(deftemplate counts (slot requirement) (slot effect) (slot ref) (slot report))
(defrule what-it-says-counts
  (logical (wanted (requirement ?r) (effect ?effect) (type ?type&~nil)) (version (ref ?v) (n ?n)) (report (n ?n) (id ?id) (type ?type) (validated TRUE)))
  => (assert (counts (requirement ?r) (effect ?effect) (ref ?v) (report ?id))))
(defrule nobody-knows-what-it-answers
  (logical (counts (requirement ?r) (effect "findings_answered") (ref ?v) (report ?id)) (not (and (asked) (correction (report ?id)))))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "answers_not_known"))))
(defrule nobody-knows-what-it-assesses
  (logical (counts (requirement ?r) (effect "findings_assessed") (ref ?v) (report ?id)) (not (assessment (report ?id))))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "assessment_not_known"))))
(defrule not-all-it-assesses-could-be-read
  (logical (counts (requirement ?r) (effect "findings_assessed") (ref ?v) (report ?id)) (assessment (report ?id) (complete FALSE)))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "assessment_not_complete"))))

; How many were asked and it does not answer, or assess. It only looks at what was given, which never changes.
(deffunction unanswered (?report)
  (length$ (find-all-facts ((?a asked)) (not (any-factp ((?s answers)) (and (eq ?s:report ?report) (eq ?s:finding ?a:finding)))))))
(deffunction unassessed (?report)
  (length$ (find-all-facts ((?a asked))
    (not (any-factp ((?s statement)) (and (eq ?s:report ?report) (eq ?s:finding ?a:finding) (eq ?s:assessed TRUE)))))))
(deftemplate partial (slot requirement) (slot ref) (slot report) (slot why))
(defrule it-does-not-answer-them-all
  (logical (counts (requirement ?r) (effect "findings_answered") (ref ?v) (report ?id)) (correction (report ?id))
           (exists (asked (finding ?f)) (not (answers (report ?id) (finding ?f)))))
  => (assert (partial (requirement ?r) (ref ?v) (report ?id) (why (counted "findings_not_answered" (unanswered ?id))))))
(defrule it-does-not-assess-them-all
  (logical (counts (requirement ?r) (effect "findings_assessed") (ref ?v) (report ?id)) (assessment (report ?id))
           (exists (asked (finding ?f)) (not (statement (report ?id) (finding ?f) (assessed TRUE)))))
  => (assert (partial (requirement ?r) (ref ?v) (report ?id) (why (counted "findings_not_assessed" (unassessed ?id))))))
(defrule what-it-lacks-it-does-not-say
  (logical (partial (requirement ?r) (ref ?v) (report ?id) (why ?why)) (not (unresolved (report ?id))))
  => (assert (condition (requirement ?r) (ref ?v) (value FALSE) (why ?why))))
(defrule what-it-lacks-may-be-in-what-was-not-traced
  (logical (partial (requirement ?r) (ref ?v) (report ?id) (why ?why)) (exists (unresolved (report ?id))))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why ?why))))

;;; --- Having considered all there was, and whether there was an earlier assessment ---------------------
;;; The same is asked of an assessment that is seen now, and of one that was proven before, from what was in sight then: a
;;; later edit of that, or not being able to read it now, says nothing of that moment.

; ``reads``: the assessment itself is there to be asked.
(deftemplate judged (slot when) (slot requirement) (slot ref) (slot report) (slot role) (slot at) (slot previous) (slot reads))
(defrule an-assessment-of-now
  (logical (counts (requirement ?r) (effect "findings_assessed") (ref ?v) (report ?id)) (assessment (report ?id))
           (wanted (requirement ?r) (previous ?previous)) (version (ref ?v) (n ?n)) (report (n ?n) (role ?role) (at ?at)))
  => (assert (judged (when "now") (requirement ?r) (ref ?v) (report ?id) (role ?role) (at ?at) (previous ?previous) (reads TRUE))))
(defrule one-from-before-that-can-be-read
  (logical (told (requirement ?r) (ref ?v) (report ?id) (role ?role) (at ?at)) (wanted (requirement ?r) (effect "findings_assessed") (previous ?previous))
           (version (ref ?v) (n ?n)) (report (n ?n) (validated TRUE)) (assessment (report ?id)))
  => (assert (judged (when "before") (requirement ?r) (ref ?v) (report ?id) (role ?role) (at ?at) (previous ?previous) (reads TRUE))))
(defrule one-from-before-that-cannot
  (logical (told (requirement ?r) (ref ?v) (report ?id) (role ?role) (at ?at)) (wanted (requirement ?r) (effect "findings_assessed") (previous ?previous))
           (not (and (version (ref ?v) (n ?n)) (report (n ?n) (validated TRUE)) (assessment (report ?id)))))
  => (assert (judged (when "before") (requirement ?r) (ref ?v) (report ?id) (role ?role) (at ?at) (previous ?previous) (reads FALSE))))

; Another publication that may have been there and, of one from before, was not in sight. ``sure``: it was there.
(deftemplate there (slot when) (slot requirement) (slot ref) (slot n) (slot sure))
(defrule it-was-there-now
  (logical (judged (when "now") (requirement ?r) (ref ?v) (report ?id) (at ?at)) (report (n ?n) (id ~?id) (at ?then&:(neq (earlier ?then ?at) FALSE))))
  => (assert (there (when "now") (requirement ?r) (ref ?v) (n ?n) (sure (eq (earlier ?then ?at) TRUE)))))
(defrule it-was-there-and-not-in-sight
  (logical (judged (when "before") (requirement ?r) (ref ?v) (report ?id) (at ?at)) (report (n ?n) (id ~?id) (at ?then&:(neq (earlier ?then ?at) FALSE)))
           (not (and (basis (requirement ?r) (ref ?v) (name ?name)) (report (n ?n) (names $? ?name $?)))))
  => (assert (there (when "before") (requirement ?r) (ref ?v) (n ?n) (sure (eq (earlier ?then ?at) TRUE)))))

; What it cites and nobody found may be what it seems not to have considered.
(deftemplate untraced (slot when) (slot requirement) (slot ref))
(defrule it-cites-something-unresolved
  (logical (judged (when ?when) (requirement ?r) (ref ?v) (report ?id) (reads TRUE)) (exists (unresolved (report ?id))))
  => (assert (untraced (when ?when) (requirement ?r) (ref ?v))))
(defrule it-cited-something-that-was-not-found
  (logical (judged (when ?when) (requirement ?r) (ref ?v) (reads FALSE)) (exists (basis (requirement ?r) (ref ?v) (mark "?") (cited TRUE))))
  => (assert (untraced (when ?when) (requirement ?r) (ref ?v))))

; What speaks against a premise: ``of`` is "considered" or "previous".
(deftemplate speaks (slot when) (slot requirement) (slot ref) (slot of) (slot sure) (slot n))
(deftemplate due (slot when) (slot requirement) (slot ref) (slot n) (slot sure))
(defrule a-correction-it-does-not-consider  ; one of these findings, which was already there
  (logical (there (when ?when) (requirement ?r) (ref ?v) (n ?n) (sure ?sure)) (judged (when ?when) (requirement ?r) (ref ?v) (report ?id) (reads ?reads))
           (report (n ?n) (read TRUE) (id ?other)) (exists (asked (finding ?f)) (answers (report ?other) (finding ?f)))
           (not (and (test (eq ?reads TRUE)) (considers (report ?id) (other ?other)))))
  => (assert (due (when ?when) (requirement ?r) (ref ?v) (n ?n) (sure ?sure))
             (speaks (when ?when) (requirement ?r) (ref ?v) (of "considered") (sure FALSE) (n ?n))))
(defrule and-it-should-have
  (logical (due (when ?when) (requirement ?r) (ref ?v) (n ?n) (sure TRUE)) (not (untraced (when ?when) (requirement ?r) (ref ?v))))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "considered") (sure TRUE) (n ?n))))
(defrule a-correction-nobody-could-tie-to-a-finding
  (logical (gap (id ?g) (reason "correction_finding_not_linked") (report ?other&~nil)) (report (n ?n) (read TRUE) (id ?other))
           (there (when ?when) (requirement ?r) (ref ?v) (n ?n)) (judged (when ?when) (requirement ?r) (ref ?v) (report ?id) (reads ?reads))
           (not (and (test (eq ?reads TRUE)) (acknowledged (gap ?g) (by ?id)))))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "considered") (sure FALSE) (n ?n))))
(defrule a-correction-nobody-could-read
  (logical (there (when ?when) (requirement ?r) (ref ?v) (n ?n)) (judged (when ?when) (requirement ?r) (ref ?v) (report ?id) (reads ?reads))
           (may-be (n ?n) (type "correction-report")) (report (n ?n) (url ?url))
           (not (and (test (eq ?reads TRUE)) (gap (id ?g) (source ?url)) (acknowledged (gap ?g) (by ?id)))))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "considered") (sure FALSE) (n ?n))))
(defrule a-correction-nobody-validated
  (logical (report (n ?n) (read TRUE) (validated FALSE) (type "correction-report")) (there (when ?when) (requirement ?r) (ref ?v) (n ?n)))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "considered") (sure FALSE) (n ?n))))

(deftemplate initial (slot when) (slot requirement) (slot ref) (slot report) (slot role) (slot reads))
(defrule the-initial-one-has-none-before
  (logical (judged (when ?when) (requirement ?r) (ref ?v) (report ?id) (role ?role) (previous "absent") (reads ?reads)))
  => (assert (initial (when ?when) (requirement ?r) (ref ?v) (report ?id) (role ?role) (reads ?reads))))
(defrule another-one-of-the-same-role
  (logical (initial (when ?when) (requirement ?r) (ref ?v) (role ?role)) (there (when ?when) (requirement ?r) (ref ?v) (n ?n) (sure ?sure))
           (report (n ?n) (read TRUE) (role ?role) (id ?other)) (assessment (report ?other)))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "previous") (sure ?sure) (n ?n))))
(defrule it-says-itself-that-it-replaces-one
  (logical (initial (when ?when) (requirement ?r) (ref ?v) (report ?id) (role ?role) (reads TRUE)) (supersedes (report ?id) (other ?other))
           (report (n ?n) (read TRUE) (role ?role) (id ?other)) (assessment (report ?other)))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "previous") (sure TRUE) (n ?n))))
(defrule another-one-nobody-could-read
  (logical (initial (when ?when) (requirement ?r) (ref ?v)) (there (when ?when) (requirement ?r) (ref ?v) (n ?n))
           (may-be (n ?n) (type "architectural-review" | "architectural-reassessment")))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "previous") (sure FALSE) (n ?n))))
(defrule another-one-nobody-validated
  (logical (initial (when ?when) (requirement ?r) (ref ?v)) (there (when ?when) (requirement ?r) (ref ?v) (n ?n))
           (report (n ?n) (read TRUE) (validated FALSE) (type "architectural-review" | "architectural-reassessment")))
  => (assert (speaks (when ?when) (requirement ?r) (ref ?v) (of "previous") (sure FALSE) (n ?n))))

(defrule a-premise-does-not-hold
  (logical (speaks (when ?when) (requirement ?r) (ref ?v) (of ?of) (sure TRUE) (n ?n)) (report (n ?n) (names $?names)))
  => (assert (objection (when ?when) (requirement ?r) (ref ?v) (conclusive TRUE) (by ?names)
       (why (if (eq ?of "previous") then "previous_assessment_exists" else "correction_not_considered")))))
(defrule a-premise-may-not-hold
  (logical (speaks (when ?when) (requirement ?r) (ref ?v) (of ?of) (sure FALSE) (n ?n)) (report (n ?n) (names $?names))
           (not (speaks (when ?when) (requirement ?r) (ref ?v) (of ?of) (sure TRUE))))
  => (assert (objection (when ?when) (requirement ?r) (ref ?v) (conclusive FALSE) (by ?names)
       (why (if (eq ?of "previous") then "previous_assessment_not_known" else "correction_not_considered")))))
(defrule what-is-against-it-is-a-condition
  (logical (objection (when "now") (requirement ?r) (ref ?v) (why ?why) (conclusive ?conclusive)))
  => (assert (condition (requirement ?r) (ref ?v) (value (if (eq ?conclusive TRUE) then FALSE else nil)) (why ?why))))

; That there is none before it, or that it considered all there was, is only known of what was read.
(defrule there-may-be-others-nobody-told-of
  (logical (judged (when "now") (requirement ?r) (ref ?v)) (exists (unlisted)))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "publications_not_all_read"))))

; A reassessment replaces one of the same role that was already there.
(deftemplate replaced (slot requirement) (slot ref) (slot value))
(defrule it-replaces-one
  (logical (judged (when "now") (requirement ?r) (ref ?v) (report ?id) (role ?role) (at ?at) (previous "superseded"))
           (supersedes (report ?id) (other ?other&~?id)) (assessment (report ?other)) (report (read TRUE) (id ?other) (role ?role) (at ?then)))
  => (assert (replaced (requirement ?r) (ref ?v) (value (earlier ?then ?at)))))
(defrule it-may-replace-one-nobody-traced
  (logical (judged (when "now") (requirement ?r) (ref ?v) (previous "superseded")) (untraced (when "now") (requirement ?r) (ref ?v)))
  => (assert (replaced (requirement ?r) (ref ?v) (value nil))))
(defrule it-may-replace-one-nobody-told-of
  (logical (judged (when "now") (requirement ?r) (ref ?v) (previous "superseded")) (exists (unlisted)))
  => (assert (replaced (requirement ?r) (ref ?v) (value nil))))
(defrule it-may-replace-one-nobody-could-read
  (logical (judged (when "now") (requirement ?r) (ref ?v) (at ?at) (previous "superseded"))
           (may-be (n ?n) (type "architectural-review" | "architectural-reassessment")) (report (n ?n) (at ?then&:(neq (earlier ?then ?at) FALSE))))
  => (assert (replaced (requirement ?r) (ref ?v) (value nil))))
(defrule it-may-replace-one-nobody-validated
  (logical (judged (when "now") (requirement ?r) (ref ?v) (at ?at) (previous "superseded"))
           (report (read TRUE) (validated FALSE) (type "architectural-review" | "architectural-reassessment") (at ?then&:(neq (earlier ?then ?at) FALSE))))
  => (assert (replaced (requirement ?r) (ref ?v) (value nil))))
(defrule nobody-knows-if-it-replaces-one
  (logical (judged (when "now") (requirement ?r) (ref ?v)) (exists (replaced (requirement ?r) (ref ?v) (value nil)))
           (not (replaced (requirement ?r) (ref ?v) (value TRUE))))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "previous_assessment_not_superseded"))))
(defrule it-replaces-none
  (logical (judged (when "now") (requirement ?r) (ref ?v) (previous "superseded")) (not (replaced (requirement ?r) (ref ?v) (value ~FALSE))))
  => (assert (condition (requirement ?r) (ref ?v) (value FALSE) (why "previous_assessment_not_superseded"))))
(defrule it-was-asked-of-no-finding  ; nothing tells that it was these findings it had to look at
  (logical (initial (when "now") (requirement ?r) (ref ?v)) (not (asked)))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "no_findings_asked"))))
(defrule the-one-it-says-it-replaces-was-not-found
  (logical (initial (when "now") (requirement ?r) (ref ?v) (report ?id)) (exists (cited (report ?id) (relation "supersedes"))))
  => (assert (condition (requirement ?r) (ref ?v) (value nil) (why "previous_assessment_not_known"))))

;;; --- Answers in more than one publication ----------------------------------------------------------------
;;; What relates them is that each is an answer of this operation, so together they are worth what links the weakest one
;;; to it, and nothing that is somebody else's enters.

(deftemplate level (slot is) (slot strength))
(deffacts levels (level (is 1) (strength "consistent")) (level (is 2) (strength "associated")) (level (is 3) (strength "confirmed")))
(deftemplate gives (slot requirement) (slot ref) (slot level) (slot finding))
(defrule an-answer-that-lacks-only-others
  (logical (counts (requirement ?r) (effect "findings_answered") (ref ?v) (report ?id)) (asked (finding ?f)) (answers (report ?id) (finding ?f))
           (not (doubt (ref ?v) (finding ?f))) (not (contender (requirement ?r) (ref ?v))) (not (about (requirement ?r) (ref ?v) (value FALSE)))
           (not (condition (requirement ?r) (ref ?v) (value ~TRUE) (why ?why&:(neq 1 (str-index "findings_not_answered" ?why)))))
           (candidate (requirement ?r) (ref ?v) (strength ?strength)) (level (is ?level) (strength ?strength)))
  => (assert (gives (requirement ?r) (ref ?v) (level ?level) (finding ?f))))
(deftemplate covered (slot requirement) (slot level))
(defrule together-they-answer-them-all
  (logical (wanted (requirement ?r) (effect "findings_answered")) (level (is ?level)) (exists (asked))
           (forall (asked (finding ?f)) (gives (requirement ?r) (finding ?f) (level ?l&:(>= ?l ?level)))))
  => (assert (covered (requirement ?r) (level ?level))))
(deftemplate joined (slot requirement) (slot ref) (slot strength))
(defrule each-one-that-gives-something
  (logical (covered (requirement ?r) (level ?level)) (level (is ?level) (strength ?strength)) (not (covered (requirement ?r) (level ?more&:(> ?more ?level))))
           (candidate (requirement ?r) (ref ?v)) (exists (gives (requirement ?r) (ref ?v) (level ?l&:(>= ?l ?level))))
           ; one of them may be enough
           (not (and (gives (requirement ?r) (ref ?one) (level ?l&:(>= ?l ?level)))
                     (forall (asked (finding ?f)) (gives (requirement ?r) (ref ?one) (finding ?f))))))
  => (assert (joined (requirement ?r) (ref ?v) (strength ?strength))))
; Of all of them, by the name of none.
(deftemplate joint (slot requirement) (slot of) (slot is))
(defrule together-about-what-each-one-is
  (logical (joined (requirement ?r)) (not (and (joined (requirement ?r) (ref ?v)) (not (about (requirement ?r) (ref ?v) (value TRUE))))))
  => (assert (joint (requirement ?r) (of "about") (is TRUE))))
(defrule together-they-apply-as-each-one
  (logical (joined (requirement ?r) (ref ?v)) (applies (requirement ?r) (ref ?v) (to ?to))
           (not (and (joined (requirement ?r) (ref ?other)) (applies (requirement ?r) (ref ?other) (to ~?to)))))
  => (assert (joint (requirement ?r) (of "applies") (is ?to))))
(defrule together-they-are-of-the-past-if-one-is
  (logical (joined (requirement ?r) (ref ?v)) (applies (requirement ?r) (ref ?v) (to "historical"))
           (joined (requirement ?r) (ref ?other)) (applies (requirement ?r) (ref ?other) (to ~"historical")))
  => (assert (joint (requirement ?r) (of "applies") (is "historical"))))

;;; --- What is now known against something that was proven -----------------------------------------------------
;;; Only a publication that was not in sight then, and may have been there, can be. The premises come first.

; Other operations with proof of this evidence, or of a part of it that the others do not make up for. Without a
; claim of its own there is nothing to contest: it is just somebody else's.
(deftemplate sustains (slot requirement) (slot ref) (slot of) (slot finding))
(defrule it-sustains-what-is-not-in-doubt
  (logical (part (requirement ?r) (ref ?w) (of ?v) (whole FALSE) (findings $? ?f $?)) (not (doubt (ref ?v) (finding ?f))))
  => (assert (sustains (requirement ?r) (ref ?w) (of ?v) (finding ?f))))
(deftemplate contested (slot requirement) (slot ref) (slot by))
(defrule all-of-it-is-contested
  (logical (part (requirement ?r) (ref ?w) (report ?id) (claimed TRUE) (findings)) (published-by (report ?id) (operation ?other)))
  => (assert (contested (requirement ?r) (ref ?w) (by ?other))))
(defrule a-part-nothing-makes-up-for-is-contested
  (logical (part (requirement ?r) (ref ?w) (report ?id) (claimed TRUE) (findings $? ?f $?)) (published-by (report ?id) (operation ?other))
           (not (and (sustains (requirement ?r) (ref ?w) (of ?v) (finding ?f)) (part (requirement ?r) (ref ?w) (of ?v) (report ?own) (claimed TRUE))
                     (not (published-by (report ?own))))))
  => (assert (contested (requirement ?r) (ref ?w) (by ?other))))

; ``of`` and ``finding``: the part, and what of it.
(deftemplate touched (slot requirement) (slot ref) (slot of) (slot finding) (slot why) (multislot by))
(deffunction unsustained (?r ?w)
  (length$ (find-all-facts ((?a asked)) (not (any-factp ((?p part)) (and (eq ?p:requirement ?r) (eq ?p:ref ?w)
    (or (eq ?p:whole TRUE) (member$ ?a:finding ?p:findings))
    (not (any-factp ((?d doubt)) (and (eq ?d:ref ?p:of) (eq ?d:finding ?a:finding))))))))))
(defrule nobody-knows-any-more-that-it-says-so
  (logical (told (requirement ?r) (ref ?w)) (wanted (requirement ?r) (effect ?effect)) (not (objection (when "before") (requirement ?r) (ref ?w)))
           (part (requirement ?r) (ref ?w) (of ?v)) (doubt (ref ?v) (finding ?f) (by $?by)) (asked (finding ?f))
           (not (sustains (requirement ?r) (ref ?w) (finding ?f))))
  => (assert (touched (requirement ?r) (ref ?w) (of ?v) (finding ?f) (by ?by)
       (why (counted (if (eq ?effect "findings_answered") then "findings_not_answered" else "findings_not_assessed") (unsustained ?r ?w))))))
; The same publication, with all it was judged from still there, is not seen to say the same: something new changed it.
(deftemplate changed (slot requirement) (slot ref) (slot why) (multislot by))
(defrule something-new-changed-it
  (logical (told (requirement ?r) (ref ?w) (at ?at)) (not (objection (when "before") (requirement ?r) (ref ?w))) (not (touched (requirement ?r) (ref ?w)))
           (candidate (requirement ?r) (ref ?w)) (condition (requirement ?r) (ref ?w) (value ~TRUE) (why ?why))
           (test (neq 1 (str-index "findings_not_assessed" ?why)))
           (not (and (basis (requirement ?r) (ref ?w) (mark "") (name ?name)) (not (report (read TRUE) (validated TRUE) (names $? ?name $?)))))
           (report (n ?n) (read TRUE) (validated TRUE) (names $?names) (at ?then&:(neq (earlier ?then ?at) FALSE)))
           (not (and (basis (requirement ?r) (ref ?w) (mark "") (name ?name)) (report (n ?n) (names $? ?name $?)))))
  => (assert (changed (requirement ?r) (ref ?w) (why ?why) (by ?names))))
