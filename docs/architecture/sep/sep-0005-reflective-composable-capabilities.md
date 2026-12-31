# SEP-0005 — Reflective, typed and composable capability architecture

**Status:** Accepted as direction, in part. The maintainer ratified D-SEP5-01, 03, 07, 08, 11 and 15 on 2026-12-28, in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160), and D-SEP5-16 to 19, of the amendment, on 2026-12-29, in the merge of [#168](https://github.com/A11yDevs/sawe/pull/168). On the same day, the merge of [#173](https://github.com/A11yDevs/sawe/pull/173) closed slice C0: it ratified D-SEP5-02, 06 and 13, the part of D-SEP5-04 on single calls and errors, and D-C0-5 to 13 (§13.1). On authorizing slice C2, still on 2026-12-29, the maintainer ratified D-SEP5-05 and the value pipes of D-SEP5-04, and deferred its batch (§13.2). The other three decisions of §13 stay proposed. The maintainer also made this SEP the main architectural initiative of release 1.3.0 ([#170](https://github.com/A11yDevs/sawe/issues/170)). C1 was authorized on the same day, and is done: release [0.1.0](https://github.com/A11yDevs/ctk/releases/tag/v0.1.0) of the CTK, with its proof in SAWE in [#175](https://github.com/A11yDevs/sawe/pull/175). C2 is done too: release [0.2.0](https://github.com/A11yDevs/ctk/releases/tag/v0.2.0), with its proof in SAWE in [#177](https://github.com/A11yDevs/sawe/pull/177). The first part of C3a was authorized on 2026-12-30, with reservations; its specification was ratified on the same day, with the merge of [#178](https://github.com/A11yDevs/sawe/pull/178), and it is done, with its pilot in [#183](https://github.com/A11yDevs/sawe/pull/183) (§13.3). C3g was authorized on the same day, and its specification was also ratified on 2026-12-30, in the merge of [#184](https://github.com/A11yDevs/sawe/pull/184), with D-SEP5-14; it is done, in [#185](https://github.com/A11yDevs/sawe/pull/185) (§13.4). The other slices wait for evidence and for the maintainer's express authorization. None is a requirement of release 1.2.0.\
**Date:** 2026-12-28; amendment of 2026-12-29, with the Capability Toolkit (CTK), the ergonomics of CLI and SDK, and providers; second amendment of the same day, with the decisions of C0 (§13.1); third amendment, with the ones that open C2 (§13.2); fourth amendment, of 2026-12-30, with the ones that open the first part of C3a (§13.3); fifth amendment, of the same day, with the cut of 1.4.0 (§13.5).\
**Type:** Architecture and interoperability.\
**Horizon:** Incremental adoption after the relevant SEP-0004 foundations are qualified; the target is release 1.3.0, with the cut of D-SEP5-11, as D-C0-11 and D-C0-13 changed it (§11), published on 2026-12-30 ([v1.3.0](https://github.com/A11yDevs/sawe/releases/tag/v1.3.0)). This proposal does not block the existing operational pilots.\
**Language:** English canonical text; Brazilian Portuguese companion: `sep-0005-reflective-composable-capabilities.pt-br.md`.\
**Related:** [SEP-0001](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md), [SEP-0002](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md), [SEP-0003](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0003-qualificacao-simbolica.md), [SEP-0004](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0004-transicoes-declarativas.md).

## 1. Abstract

SAWE (Symbolic Agentic Workflow Engine) should expose its public functionality through a uniform, versioned, self-describing capability interface shared by humans, language-model agents, symbolic planners and conventional software. A capability is a semantic operation with explicit contracts, admissibility conditions and effects, not merely a programming-language function or a shell command.

This SEP proposes a capability registry, reflection, typed JSON invocation, a composable command-line interface (CLI), a bounded declarative composition model and transport adapters, particularly MCP. A registered composition may itself become a capability. Existing symbolic engines remain authoritative within their own responsibilities. Planning, permission, human authorization, execution, observation and proof remain separate.

The generic part of this (registry, reflection, validation, invocation, composition and the projections for each interface) is the **Capability Toolkit (CTK)**: a domain-independent toolkit for building, extending and operating interoperable capability toolboxes through reflective, typed and composable computational capabilities. SAWE is the first consumer to qualify, and the Acessilia Toolbox a potential second one. The CTK is a library. It is not a workflow engine, and it authorizes nothing. Release [0.1.0](https://github.com/A11yDevs/ctk/releases/tag/v0.1.0) has the registry, the reflection, the invocation and the first CLI and SDK, and [0.2.0](https://github.com/A11yDevs/ctk/releases/tag/v0.2.0) adds the composition of queries.

The long-term direction is an implementation-independent protocol that could also serve the Acessilia Toolbox and other systems. No new universal language, distributed workflow engine or automatic authority escalation is required.

## 2. Context and rationale

### 2.1 SAWE today: a strong kernel with a heterogeneous interaction surface

SAWE already has valuable foundations: a library-first domain-independent kernel, a durable operation journal, versioned effect contracts, CLIPS inference, OPA/Rego policies, PDDL planning in shadow mode and an explicitly confirmed and authorized guided step. The software-development domain and a local document example demonstrate separation from a specific host. The project has already rejected the idea that a plan, an installed adapter or a selected profile constitutes permission [S1–S5].

The 1.0.0 public surface stabilizes CLI commands, JSON fields, exit codes and Python composition boundaries. The README uses command-specific forms such as `sawe context TARGET --profile NAME --compact`, `sawe operation show ID`, `sawe plan` and `sawe step`. The current `Runtime` protocol in `sawe.composition` explicitly contains `options(command, parser)`, `parameters(command, args)` and named runtime methods; it already advertises executable capabilities by adapter/name. The CLI uses an argument parser and command handlers which resolve profiles, bind parameters and project results. Thus capability registration exists, but the public interface is still partly organized around command syntax and Python-level host composition [S1, S2, S6].

SEP-0002 establishes that configuration selects registered components, extensions supply implementations, and action → capability → purpose belongs to the domain. SEP-0003 establishes independent symbolic qualification, including TLC as the official transition-model checker on a designated CI lane; its JSONC/JSON Schema experiment concerns qualification, not a general runtime registry. Z3 was not adopted there. SEP-0004 introduces a bounded declarative EFSM for state admissibility and contextual role mediation, not a new authorization mechanism or public machine format. These decisions are foundations rather than candidates for replacement [S3–S5].

The architectural issue is **surface fragmentation**, not a failure of the existing kernel:

- A caller needs to learn individual command grammars, flags, output projections, host-specific offerings and possibly manual documentation to determine what is available.
- New operations may require parser changes, argument translation, documentation and additional adapters, even when their underlying semantic contract already exists.
- A command name or exit code does not, by itself, express the operation's input/output types, effect class, evidence requirements or relationship to the planner.
- Text-based permission patterns cannot reliably express the whole contextual authorization decision. The historical F03 work on attribution, incomplete observations and ambiguous receipts illustrates why command text and process completion are insufficient evidence.
- Independently maintained CLI, SDK, MCP, planning and policy descriptions can diverge. A typed catalog is a way to make correspondences testable, not a reason to collapse their different semantics.
- As symbolic engines and domains grow, bespoke Python glue and grammar increase the cost of extension. This risk should be measured, not assumed to be present in every current command.

The design is based on the main-branch documentation and source excerpts inspected for this draft, together with the project's historical F03 materials. The upstream SEP index lists SEP-0003 as completed and SEP-0004 as accepted. The README distinguishes published v1.1.0 from the 1.2.0rc1 candidate. This is not a full audit or an assertion that every accepted feature is operationally deployed. Before implementation, freeze and inventory the actual baseline, including supported hosts, commands, schemas, policies, adapters, capabilities and installed versions.

### 2.2 Discovery as an agent-native requirement

Humans can read manuals and learn CLI conventions. Agents must often discover unfamiliar tools at inference time, select the right operation, construct a well-typed request, interpret errors and decide what to do next. Requiring an agent to preload a growing manual or infer semantics from `--help` is brittle and can consume context unnecessarily.

Toolformer, ToolLLM and LLMCompiler illustrate the contemporary problems of tool selection, argument construction, retrieval and multi-tool execution [R9–R11]. MCP already standardizes important parts of discovery and invocation [R4]. The demand is therefore not for another proprietary tool list. It is for a small, machine-readable **behavioral contract** that can be discovered on demand, understood by agents and humans, validated by software, composed, and mediated by the same authority across interfaces.

A new agent should be able to bootstrap from a minimal instruction: discover capabilities visible to its context, describe a selected version, validate a payload, invoke it when permitted, and examine a structured response. Reflection should support progressive disclosure, compact summaries, examples and explicit limitations; it should not reveal secrets or become a source of authorization.

### 2.3 Goals and non-goals

Goals:

- One semantic identifier and contract for a capability across CLI, Python/SDK, MCP and future remote adapters.
- One CLI, `sawe`, for humans and agents. Authority comes from a context that the host verifies, never from the name of the executable.
- Machine-readable reflection and human help generated from the same registry.
- One interface, machine-first and human-friendly: the same contract and the same authority, with presentations that whoever calls asks for.
- A thin, functional and reflective SDK, in which a composition built in a program is the same declarative data as one written by hand.
- A generic toolkit, the CTK, apart from domain and host, that a new toolbox extends with providers and without changing its core.
- Strict structured inputs, outputs and errors, versioning and explicit effect classification.
- Functional-first design: explicit inputs, immutable values, no hidden mutable working state, controlled side effects and reusable composition.
- Statically checkable composition where feasible, runtime validation always, and integration with existing symbolic planning and qualification.
- Incremental compatibility, independent domain extension and testable cross-project interoperability.

Non-goals: replacing Python, the journal, PDDL, CLIPS, Rego or the EFSM; promising exactly-once remote effects; developing a shell language, general-purpose evaluator, arbitrary plugin loader, universal package manager, remote catalog with automatic installation, dependency-injection framework, distributed transaction coordinator or persistent methodology engine; mandating Docker, MCP, Java, Z3, an external planner or a network service in base installations; retroactively granting agents autonomy or claiming scientific novelty; publishing a standard or an RFC now.

### 2.4 Why a separate toolkit

A registry, a validator, a help generator and a composer have nothing of SAWE in them. Written inside it, they would be written again by the next toolbox, and two implementations of the same contract would come to differ in what matters most: the types, the outcomes and the refusals. Apart, with a boundary that the imports can be tested against, a new capability brings its contract and its implementation, and not a parser, a help text and one adapter per transport.

This is a hypothesis with a cost. A toolkit made for one consumer can abstract the wrong thing, and a second repository has versions, releases and compatibility of its own. For that reason C0 measures before anything is separated, the gain is counted per added capability and not as lines removed (RC-18), and there is a way back if the boundary does not hold (§10.1).

## 3. Concepts and semantic model

| Concept | Meaning in this SEP |
| --- | --- |
| Function | Computational mapping from inputs to a result; a pure function is deterministic and has no externally observable side effect for fixed input and implementation/configuration. |
| Capability | Named, versioned, framed semantic operation, with a contract for inputs, results, errors, effects and execution conditions. It may be implemented by a function, adapter, service or composition. |
| Capability toolbox | Logical instance of a configured catalog of capabilities and providers, tied to a host and its policies. It is not necessarily a process, a service or a container. |
| Capability Toolkit (CTK) | The proposed generic, reusable library with which toolboxes are built and operated, and the reference implementation of the protocol. It is not a toolbox. |
| Capability protocol | What two independent implementations need to agree on to interoperate (§5.4). It is experimental, and not an open standard. |
| Provider | Trusted package or module that gives definitions, types, bindings and implementations, and that a host registers explicitly. |
| Port | Structural contract by which the core asks for something it does not know how to do: resolve a context, mediate, execute. |
| Adapter | Trusted technical integration that implements a port or translates a transport. It is not the semantic identity of the capability. |
| Binding | Explicit and unambiguous resolution of an ID and version, with its types and semantics, to one trusted implementation in the context of a host. |
| Composition Root | The one place where a host builds the registry and connects providers, context, mediation and limits. It is a trust boundary. |
| Action | Domain/planner representation of a candidate change with bindings, preconditions and expected effects. An action may reference a capability; not every capability is a planning action. |
| Purpose | Domain-defined intended objective and effect contract of an operation/attempt. |
| Grant | Authority derived from a trusted principal or human approval and scoped to a specific permitted operation. Capability discovery or possession of a name is not a grant. |
| Composition | Validated dataflow/control structure connecting capability invocations. |
| Reflection | Inspection of registered, visible capability contracts and related metadata. |
| Principal | Who acts: a person, an instance of an agent or a service, with who attests it and with what assurance. |
| Assigned role | The responsibilities and limits given to a principal by trusted configuration. It is not what the principal says of itself. |
| Workflow profile | The present SAWE profile: domain, policy and runtime. Choosing one gives no authority. |
| Session and delegation | The link between principal, host and a period of work, with expiry or revocation where they apply. |
| Scope | The project, target, profile, directories and operations within which the principal may ask. |
| ExecutionContext | Immutable snapshot, for one invocation, of all of the above with its provenance and assurance. |
| CapabilityView | The part of the one catalog that a context may discover and ask for. |

For a pure capability the computational core can be modeled as:

    f : A -> Result<B, Error>

For an observation or mutation it is more accurate to write:

    invoke_c : (A, trusted_context, observed_state) -> Outcome<B, Error, Evidence>

Here `A` and `B` are versioned semantic types; an outcome may contain a failure, refusal, pending or uncertain effect. The invocation cannot be assumed total, pure or deterministic. External observations depend on state and freshness; a service may fail after an effect has begun. Evidence is not the return value alone. The execution context is supplied/verified by the host, not accepted as an assertion of authority from the caller.

The term *capability* here describes an available semantic operation. In object-capability security, a capability is often an unforgeable reference conferring authority [R15]. This SEP does not claim that a dotted string has that property; it requires explicit authorization and may later support suitably bound handles.

Example: `planning.compile@1` may wrap a pure function that compiles a frozen IR to PDDL. `dev.review.publish@1` may wrap an external adapter that publishes a review with a scoped authorization, an attempt, a receipt and subsequent reconciliation. A function may be private; only an intentionally registered capability is public. A pure implementation is preferred when the semantics permit it, but an effectful capability is not made pure by representing its inputs as JSON.

## 4. Boundaries and architecture

```text
 Humans / LLM agents / symbolic clients / applications
                  |
 CLI / MCP / SDK / optional remote transport
                  |
   ContextProvider of the host -> ExecutionContext
                  |
        common invocation + reflection port
                  |
    registry + type validation + resolution
                  |
    contextual mediation / policy / authorization
                  |
     executor: atomic or validated composition
                  |
         trusted ports and adapters
                  |
 CLIPS | PDDL | EFSM | OPA | journal | external systems
```

This is a logical decomposition, not a mandate for microservices. CLI/MCP are adapters, not separate authorities. A library call crossing the public execution boundary uses the same mediation. The trusted implementation of a leaf can call ordinary private functions; it must not route an externally visible effect around the established control plane.

| Owner | Responsibility |
| --- | --- |
| CTK (D-SEP5-18) | Generic registry, descriptor/contract validation, reflection, invocation service, bounded composition infrastructure, the projections for CLI and SDK, and the ports of context, mediation and execution. No semantics of SAWE, of a host, of an engine or of a domain. |
| `sawe` | Existing journal/safety invariants, and the mediation that it connects to those ports. If C0 does not support a separate repository, the generic part is for a time an isolated module here, under the same rule of imports (§4.2). No GitHub, Orca or document semantics. |
| Domain packages (e.g. `sawe_dev`) | Semantic types, public capability definitions, purposes, mappings to planning actions, domain evidence rules. |
| Integration packages (e.g. `sawe_orca`) | Trusted implementations/adapters, origin and identity of observations, host mediation, transport adapters and effect-specific receipts. |
| Host composition (Composition Root) | Explicit registration of trusted, installed providers; selected profile, observed identity, policy and authority context. |
| Qualification | Independent tables, models, tests, conformance fixtures; no authority to invoke effects. |

Follow the SEP-0002 distinction between installed packages, presets, profiles and grants. No user-provided descriptor may import Python modules, load arbitrary CLIPS/Rego code, name a shell executable or dynamically add authority. A profile selects and restricts; it may not override a capability's mandatory effect class or core guards.

### 4.1 One CLI and contextual mediation

Humans and agents use the same `sawe`. What each may see and do depends on the context that the host verified, and not on which executable was called. **This replaces D-SEP4-8 as to the mechanism of entry** (D-SEP5-15): the experimental `sawe-role` is removed, without alias, shim or fallback, once there is the isolation that RC-14 asks for. C0 saw that there is none today, so it stays for now (D-C0-11). All the rest of SEP-0004 stays: the class of an action is code and a role that coordinates never reaches a `sensitive` one (D-SEP4-7), the state machine, the policy, the observed identity apart from the declared role, and the authority of a person.

Conceptual contract, whose names are decided after C0:

```python
resolve_context(host_evidence, requested_selectors) -> ExecutionContext
capability_view(registry, context, policy_snapshot) -> CapabilityView
invoke(capability_id, input, context) -> CapabilityResult
```

Example of a context already resolved by the host. It is not a payload that SAWE accepts, nor a proof of identity:

```json
{
  "principal": "orca/session-42/agent-7",
  "principalKind": "agent",
  "role": "coordinator",
  "workflowProfile": "demo",
  "sessionId": "session-42",
  "scope": {"target": "EXAMPLE/REPO#1"},
  "authoritySource": "host-delegation",
  "assurance": "host_bound"
}
```

**Where the context comes from.** The host or integrator that starts a session assigns principal, role, workflow profile and scope from trusted configuration, and gives evidence of it. The ContextProvider checks origin, scope, expiry and the link to the session, and says the assurance it reached. The caller chooses neither the provider nor a more permissive one. A reference such as `SAWE_CONTEXT=ctx_42` would be transport and not a credential: if whoever calls can change it, it proves nothing.

**What does not prove identity:** a `--role` option, an environment variable, the user or process of the operating system, a terminal, the working directory, a field of the payload, or the absence of a context.

**What exists today.** `sawe-role` receives a declared role and compares with the profile the agent that the host observed, through the session that `OPENCODE_SESSION_ID` names. The code and the documentation already say that this is an observation and not a proof, because a process can name another session. No verified context of the kind described here exists in SAWE, and this SEP does not claim that Orca provides one.

**Without a sufficient context.** Absent, invalid, expired, contradictory or insufficiently assured context is never taken for a person. Only bootstrap and the neutral queries expressly allowed are answered; protected capabilities and mutations are refused. A person also has a context, established by the host, and it is not a universal grant.

**The limit of an invocation** is the intersection of what the host serves, the scope of the principal and its role, the mandatory classes and restrictions, and the limits of profile and delegation. State, policy, guards and grant are judged afterwards and never widen it. Discoverable, askable, admissible now and proven are four different things. A delegation cannot give more than the session it comes from has.

| Candidate capability (illustrative) | Coordinator | Maintainer | No trusted context |
| --- | --- | --- | --- |
| `reflect.list@1` | Filtered catalog | Catalog filtered by the policy | Allowed bootstrap |
| `reflect.whoami@1` | Its own context, sanitized | Its own context, sanitized | Says that the context is absent or unknown |
| `workflow.plan@1` | Query, within scope | Query, within scope | No |
| `workflow.track@1` | Local, by explicit request, with verified context, machine and policy | The same | No |
| `workflow.dispatch@1`, to execute | No | Only with a valid grant and the guards | No |

**One gate for every path.** The present CLI, the new one, the SDK, batches, reflection, compositions and a future MCP adapter reach the same mediation, and there is no second gate of policy. A legacy command without an equivalent must not be reachable by a delegated agent. The text rules of a host are a complementary defense: they do not see what comes by stdin, and `sawe *` is not to be opened to an agent while some path escapes the gate.

**What it does not protect.** SAWE mediates what passes through it. If agent and person share a user of the operating system and either can forge the evidence, there is no adversarial boundary, and cooperative tests do not make one. In that case the protected mutations stay closed in this path, RC-14 is not met, and `sawe-role` is not removed before what replaces it. C0 found this to be the case today: a running agent can be corroborated, and a person cannot be recognized. Isolation is therefore a condition of removing `sawe-role` and of C3b, and which one is still to be decided (D-C0-11, D-C0-13). In the new path, an unknown identity makes no record (D-C0-12). No daemon, identity service or key infrastructure is required by default.

### 4.2 The CTK and its hexagonal boundary

The architecture, ratified as direction (D-SEP5-19), is hexagonal and functional. It is a rule of dependencies, and not a hierarchy of classes or a framework that takes control of the host.

| Principle | What it asks for here |
| --- | --- |
| Ports and adapters | The core does not know CLI, MCP, HTTP, subprocess, engine, domain or host. What enters and what leaves passes through a port. |
| Dependency inversion | The core defines the ports. Adapters and providers depend on them, and the core never on an implementation. |
| Registry | Types, capabilities, providers and compositions are resolved explicitly, and what is ambiguous is refused. |
| Providers | A new domain is a new provider, and changes neither the core, the CLI nor the composer. |
| Composition Root | The host chooses the providers and connects implementations, context, mediation and limits, in one place. |
| Functional core, imperative shell | Resolution, validation and preflight are functions over immutable data. Effects stay in the trusted implementations, behind the mediation. |

Each arrow says who imports whom, and not who calls whom:

```text
 SAWE / Acessilia Toolbox / another host (Composition Root)
        |                         |
        v                         v
 providers and adapters     CLI / SDK / MCP adapters
        |                         |
        +------------+------------+
                     v
              CTK core + ports
                     |
                     v
         generic types and contracts
```

At runtime a call goes from the client to an input adapter, to the invocation service, to resolution and validation, to the mediation that the host connected, to the execution port and to the trusted implementation; the result is validated on the way back. That does not invert the imports.

- **What the core does not import:** a provider, SAWE, the Acessilia Toolbox, an engine, a host or a transport. Generic adapters (CLI, SDK, native execution) may come in the same distribution, as modules outside the core, and importing the package loads none of them by itself.
- **CLI and SDK are entries to one service.** The execution port is not offered to whoever calls: there is no shortcut from the SDK to an implementation.
- **The least form that works.** Typed functions, immutable values and structural contracts (in Python, `Protocol`) are enough. Inheritance, a service locator, automatic injection and abstractions without a second use are not asked for.
- **Without mediation, refusal.** If the host connected no mediation, or it does not answer, a protected capability is refused. The core has no more permissive mode of its own, and only the operations declared neutral (§4.1) go without a verified context.

| Matter | CTK | SAWE or another host |
| --- | --- | --- |
| Identity, types, contracts and reflection | Validates and projects them | Defines what each capability and type means, and registers the bindings |
| CLI, SDK and query composition | Generic, without domain logic | Chooses catalog and context, and does not repeat the semantics |
| Context, policy and authorization | Defines the ports and enforces the answer | Resolves identity, decides, and answers for the decision |
| Effect class | Enforces the class of the trusted binding | Defines it in code (D-SEP4-7) |
| `operation_key`, journal, grants, state machine, Rego, reconciliation, evidence, planning | Neither knows nor replaces them | The only authority |
| Engines and external systems | Neither imports nor names them | Providers, with their own dependencies |

**A library is not a sandbox.** An SDK inside the process of whoever calls can be bypassed by code that already runs in that process. The limits of §4.1 apply to it without change: where an agent is not trusted, the host needs a boundary outside that process, and keeps the credentials there.

## 5. Capability registry and contracts

### 5.1 Identity and version

Proposed identifier syntax (ASCII, case-sensitive): `namespace.subnamespace.name@N`, where each segment is `[a-z][a-z0-9_-]*`, there are at least two segments, and `N` is a positive integer without leading zeros. The protocol version is separate from the capability version. Examples: `reflect.list@1`, `planning.solve@1`, `dev.review.publish@2`.

Names describe semantics, not vendors. Exact versions are mandatory for programmatic invocation; no implicit "latest", alias or incompatible upgrade. A version cannot change its observable meaning, mandatory fields, effects or safety boundary incompatibly. Changes requiring new semantics get a new version; compatible implementation changes remain traceable by implementation/configuration digest. Existing SAWE IDs such as planning catalog/purpose IDs are not automatically CLI capabilities; inventory, explicit mapping and compatibility review must precede migration.

**The new ID is an address, not a new identity.** The public ID, the name of the capability inside its domain, the action of the policy and the purpose are different things. Current names such as `publish_review` follow `[a-z][a-z0-9_]*` and are not valid IDs here, because they have neither a namespace nor a version, nor the reverse. The name takes part in the `operation_key` of the journal and is matched exactly by a grant. Therefore:

- `operation_key`, journal records, grants and historical digests keep the present names, algorithms and serialization. Neither the public ID, the mode, the correlation nor the transport enters the key.
- In a given domain and host, each public version resolves to exactly one binding: the present capability, the normalizer of target and parameters, the purpose and the action of the policy. Reflection and pure functions have no operation, and do not invent one in the journal.
- The same work asked through any path finds the same record, including an `uncertain` one, and starts nothing again.
- `@2` is not by itself another operation or another grant. A version that changes semantics, effects or purpose needs a decision of its own on identity, risk of duplication and authorization. While equivalence is not proven, that version is not enabled for the effect.
- An operation already recorded is judged by the contract frozen in it. If a new contract cannot interpret it safely, the answer is a refusal and the existing reconciliation, never a new reservation.

The registry is constructed from explicitly trusted installed providers. It rejects ambiguous IDs, conflicts, unresolved references and cycles in registered compositions. Reflection lists only what is served and visible; listed does not mean executable now. The implementation identity includes the relevant effective configuration and rule/model versions. Existing SAWE digests must not be silently redefined. For new portable digests specify canonical serialization and its number/Unicode restrictions (RFC 8785 is a candidate) [R13]. A digest establishes identity, not trust or correctness.

### 5.2 Contracts and semantic types

Each public capability MUST declare:

- Exact ID, descriptor/protocol version, concise purpose and human-readable description, examples and deprecation/replacement metadata where relevant.
- IDs and digests of the input and successful output types, whose schemas belong to the type registry and resolve locally; the JSON Schema dialect; standardized errors and outcome states.
- Effect class, determinism/cache/retry semantics, resource bounds and dependencies.
- If applicable: preconditions, expected effects, authorization requirements, evidence/receipt contract and domain bindings; descriptive metadata does not itself enforce them.
- Trusted implementation binding (native, subprocess, remote adapter or composition) and identity. Private details need not be exposed.

Prefer a supported, explicitly documented subset of JSON Schema 2020-12 [R12]; closed object contracts by default, strict validation, deterministic handling of numbers and no automatic string/number/boolean coercion. Reject duplicate keys, non-JSON numbers and untrusted remote schema retrieval. The validator must enforce the selected profile at runtime for the new public interface; this does not redefine the qualification-only or EFSM validation decisions of SEP-0003/0004. The choice (D-SEP5-13) is a small native reader of a closed and versioned profile, without an additional third-party validator in the runtime of the generic infrastructure, be it the separate CTK or an isolated module (§10.1):

| Category | Keywords |
| --- | --- |
| Dialect and annotation | `$schema` (fixed at 2020-12), `title`, `description` |
| Types and values | `type` (a single one, or a list of two of which one is `null`), `enum`, `const` |
| Objects | `properties`, `required`, `additionalProperties` (boolean), `minProperties`, `maxProperties` |
| Arrays | `items` (a single schema), `minItems`, `maxItems` |
| Limits | `minLength`, `maxLength`, `minimum`, `maximum` |

Any other keyword refuses the registration, including `$ref`, the combinators, `pattern`, `format` and `default`. `false`, `0`, `null` and absent are different, and a boolean is not an integer. Size, depth and number of nodes are limited before interpretation, and a number outside the agreed range is refused, not rounded. The numbers written in a schema are integers, and a number without a fraction is read as the integer, so that a digest does not depend on how a language writes a fraction (D-C0-7). The values of a type `number` may have a fraction. `jsonschema` stays in development and CI, as an independent oracle. This is not full conformance with JSON Schema, and it is not a general validator: if real types ask for much more, an existing library and the native reader are compared before the profile grows. D-SEP4-4 stays for the state machine.

A type has one owner: its schema is registered once, under its ID, and a descriptor cites the ID, never a copy of the schema. The host computes the digest of the type, and the published, frozen form of the descriptor carries it; a digest that the consumer gives is not trusted. Two schemas for one ID, a digest that does not match and a missing reference refuse the registration. Structure alone is not meaning. A Git commit ID and document-content hash may both be strings but are not interchangeable. Use nominal, versioned type IDs in the registry and validate concrete values against their schemas. For v1 composition, accept identical declared type IDs and digests or an explicitly registered compatibility/migration adapter. Do not attempt full general JSON Schema subtype inference. Explicit projections/bindings are checked and validated at every consuming edge.

Illustrative type and descriptor (proposed, not a current SAWE API):

```json
{
  "id": "text.value@1",
  "schema": {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": false
  }
}
```

```json
{
  "id": "text.normalize@1",
  "descriptorVersion": 1,
  "description": "Return NFC-normalized text.",
  "inputType": "text.value@1",
  "outputType": "text.value@1",
  "effects": {"class": "query", "purity": "pure", "deterministic": true},
  "limits": {"maxInputBytes": 65536, "timeoutMs": 1000}
}
```

The deployed descriptor also carries the digests of its types and binds an implementation version/identity, the schema dialect, and the type registry identities. The Unicode normalization implementation/version belongs to the effective configuration. Detailed descriptor schemas and canonicalization vectors are deliverables, not purported existing standards.

### 5.3 Reflection

A minimal discoverable bootstrap is a stable, documented reflection entry point. Proposed standard metacapabilities:

| Capability | Contract purpose |
| --- | --- |
| `reflect.list@1` | Filter/paginate by namespace, type, effect class or availability; compact summaries and catalog identity. |
| `reflect.describe@1` | Exact version, type IDs with their schemas already resolved, constraints, effects, requirements and references. |
| `reflect.validate@1` | Validate a payload without executing or granting; typed diagnostics with paths. |
| `reflect.help@1` | Human-readable help derived from metadata; optional examples and usage. |
| `reflect.examples@1` | Contract-valid examples; no secrets or live credentials. |
| `reflect.dependencies@1` | Declared type/capability dependencies and provider availability, subject to visibility. |
| `reflect.permissions@1` | Explain policy prerequisites and whether additional authority is required; not a transferable permit. |
| `reflect.whoami@1` | The context that SAWE resolved for this call, sanitized: no secret, no reusable reference and no way to change it. |

The first four are the minimum; the others are suggestions, and dependencies, examples and permissions can initially be sections of `describe`. List, describe, validate and invoke use the same universe and the same visibility. Listing is bounded, reproducible for a catalog snapshot and visibility context; cursors are not authorization tokens. Distinguish unknown, unavailable, not visible and not currently admissible without leaking protected catalog entries. Documentation from external sources is data, not instructions. A current contextual check can explain refusal but may not guarantee future admission.

### 5.4 One source, several projections

A contract is written once, in the registry. The help and the parsing of the CLI, the reflection and the types of the SDK, the generated documentation and the mapping to MCP are projections of it, and none of them is edited by hand or keeps a schema of its own. Generated files, when there are any, say from which catalog they came, and CI finds the ones that differ. A descriptor, a help text or a schema describes a requirement of authority, and never satisfies it.

The core of interoperability is what does not depend on the transport:

| Part | What has to be the same in two implementations |
| --- | --- |
| Identity | ID and version of capability and of type; version of the contract; version of the protocol. They are separate and change separately |
| Types | Nominal ID, schema in the closed profile, digest. The same form under two IDs does not make them equal |
| Reflection | What is listed and described, with visibility by context |
| Invocation | Payload apart from the requested context and from the framing |
| Outcomes | The envelopes and the outcomes of §6.2, refusals and uncertainty included |
| Composition | The definition of §7.1, with its limits and its preflight |
| Boundary of authority | What comes from the caller, what comes from the host, and who decides |

Similar syntax or a file with a manifest does not show interoperability. What shows it is the same vectors giving the same types, outcomes, effects and bindings in both, and that is C6. There is no RFC, and nobody can claim conformance yet.

## 6. CLI and wire protocol

### 6.1 Invocation

One grammar with exact version and a single structured payload:

```text
sawe [<host-options>] [--profile NAME] [--mode observe|execute] [--confirm SHA256]
     <capability-name>@<version> [--value] [--format json|human] [<json-object>]
sawe [<host-options>] [--profile NAME] --jsonl
sawe [--help]

<host-options> = [--config-dir DIR] [--state-dir DIR] [--authorization FILE]
```

Here the placeholder before @ means the unversioned dotted name; `--value` is the restricted output mode defined below. The context, defined after the examples, is never part of the payload. A single invocation accepts one JSON object from an argument **or** stdin, never both; omitted argument reads exactly one object until EOF (interactive TTY without input gives usage, not an implicit mutation). JSON is the data format; JSONL is the framing of a stream of independent messages. JSONC is for trusted static definitions only, not the wire. No shell interpolation, executable selector or undeclared global operational options in a payload. Host/bootstrap configuration and authentication remain separate; the profile is selected outside the payload, never in it.

```bash
sawe reflect.list@1 '{"namespace":"planning"}'
sawe reflect.describe@1 '{"capability":"workflow.context@1"}'
sawe reflect.validate@1 '{"capability":"text.normalize@1","input":{"text":"hello"}}'
sawe text.normalize@1 < payload.json
sawe --jsonl < requests.jsonl
```

**Three things apart.**

| Structure | What it has | Who decides |
| --- | --- | --- |
| Requested context | Selector of the workflow profile, mode, confirmation, and the host options that are admitted | Whoever calls asks, and gains no authority by asking |
| ExecutionContext (§4.1) | Principal, role, assurance, session, scope, resolved profile and domain, directories, checked authorization, policy, revision and bindings | The ContextProvider of the host and the existing controls |
| Business payload | Only the typed data of the capability | Whoever calls gives it; the domain normalizes and validates |

- **Profile.** It selects domain, policy and runtime, and is neither a role nor authority. A capability that depends on a domain requires it. Without one, only bootstrap reflection and the operations declared neutral answer: profiles are not searched and none is assumed.
- **Mode.** `observe` is the default. `execute` states the intention of an effect and is not an authorization. A `local` capability also needs it, and does not thereby need the approval of a person where SEP-0004 does not ask for one. If it has no diagnosis that writes nothing, `observe` is refused. `execute` does not turn a query into a mutation.
- **Confirmation.** `--confirm` carries the digest of the exact proposal where the present flow requires it, and is refused where it does not apply. It never creates a grant.
- **Host options.** `--config-dir`, its alias `--config`, `--state-dir` and `--authorization` keep their meaning where the context admits them. For a delegated agent the host fixes directories, profile and grant: an option that differs from what was fixed is refused.
- **Payload.** A field such as `mode`, `role` or `authorization` in it configures nothing. Two sources of payload, a repeated selector and conflicting modes are refused, and the more permissive value is never chosen in silence.
- **Batch.** Deferred (§13.2): there is no `--jsonl` until concrete cases of use are identified. What this SEP says of it is a starting point for that decision. As proposed, `--jsonl` only takes `query`, in observe. Host, profile and principal are fixed for the stream; a record has only `protocol`, `id`, `capability` and `input`, and overrides none of them. Authority is checked again for each record.
- **Legacy.** `--live` and the other present options keep exactly their meaning in the present commands.

Proposed example of a guided step, neither implemented nor to be run. The first only observes. The second asks for the effect, and needs a valid grant and a person's confirmation of that same proposal:

```bash
sawe --profile demo --mode observe workflow.step@1 '{"target":"EXAMPLE/REPO#1","goal":"owed_reviews_reported"}'

sawe --profile demo --authorization grant.json --mode execute --confirm "$PROPOSAL_SHA256" \
  workflow.step@1 '{"target":"EXAMPLE/REPO#1","goal":"owed_reviews_reported"}'
```

SDK and other transports carry the same requested context apart from the input. A remote one uses the context of its server, not paths given by the client.

### 6.2 Machine framing and errors

**The batch described here is a future evolution, and no slice delivers it** (§13.2). The envelope and the outcomes are of every call.

The native batch profile uses UTF-8 JSON Lines: one object per line, no blank lines or BOM, bounded bytes/depth/records, one response per accepted request, explicit correlation ID and exact version, in-order sequential processing initially. A request ID correlates a call, not an idempotency token. Duplicate request IDs within a stream are rejected; across reconnects an effectful request must use the existing durable operation/attempt/call semantics, not rely on stream deduplication. Malformed framing produces a structured diagnostic where correlation is possible, otherwise a stream-level failure, with no execution of the malformed record. Default stops on a failed record; an opt-in continue policy is limited to non-mutating calls.

```jsonl
{"protocol":1,"id":"r1","capability":"reflect.list@1","input":{}}
{"protocol":1,"id":"r2","capability":"text.normalize@1","input":{"text":"hello"}}
{"protocol":1,"id":"r3","capability":"text.normalize@1","input":{}}
```

Example response (success refers to the call, not proof of external effects):

```json
{
  "protocol": 1,
  "id": "r2",
  "capability": "text.normalize@1",
  "status": "ok",
  "resultType": "text.value@1",
  "result": {"text": "hello"}
}
```

```json
{
  "protocol": 1,
  "id": "r3",
  "capability": "text.normalize@1",
  "status": "error",
  "error": {"code": "INVALID_INPUT", "path": "", "property": "text", "message": "Required property missing"}
}
```

`path` is a JSON Pointer [R14] to the innermost value that exists; for a missing property it is the object that lacks it (here the root, `""`), and `property` names what is missing. It is relative to the root of the validated value, here the input, with the escapes of RFC 6901. If there was no valid tree to point at, as when the text is not JSON, `path` is absent and the code says so.

The outcome of a call and the state of an operation are two layers. The outcomes, with the names that C0 kept:

| Outcome | Meaning | May feed the next step |
| --- | --- | --- |
| `ok` | The computation or query ended, with a valid value of the promised type | Yes, if the contract says that the value is consumable |
| `observed` | Observed or proposed, without effect; `allowed`, reasons and digests are kept | No, except by an explicit qualified projection |
| `denied` | Forbidden by the policy or for lack of a grant | No |
| `refused` | A guard or the admissibility of the request said no | No |
| `unknown` | What is needed to answer is not known: abstention, missing facts or a limit reached | No |
| `blocked` | A determined impediment to the goal or step | No |
| `pending` | Started or submitted, with the result still to come; never proof of an effect | No |
| `uncertain` | An effect may have begun | No; reconciliation, never an automatic retry |
| `error` | Syntax, validation, infrastructure or implementation failed. If something may have been sent, `uncertain` prevails | No |

Minimum correspondence with the present answers. C0 completes it for every command, and what is not mapped is not exported:

| Present answer | Outcome |
| --- | --- |
| `check`, and `dispatch` without `--live`: `observed` | `observed`; `allowed: true` authorizes nothing |
| `dispatch` or `step`: `denied` | `denied` |
| `step`: `refused`; a role refused by a determined guard | `refused` |
| State machine: `unknown`; a role refused with `STATE_UNKNOWN` | `unknown`, with the missing facts |
| `plan`: `abstain` or `search_limit` | `unknown` |
| `plan`: `invalid_model` | `error` |
| `plan`: `plan_found` | `ok`, as the answer of a query; it authorizes nothing |
| `plan` or `step`: `goal_satisfied` | `ok`, with a type that says there is no step |
| `plan`: `unsolvable_in_model` | `blocked`, in that limited model and not in the world |
| `step`: `proposed` | `observed`, with the proposal and its digest |
| `step`: `blocked` | `blocked`; `unknown` when the reason is lack of knowledge |
| `dispatch` or `step`: `submitted` | `pending`, with the operation and the receipt |
| Something possibly sent, whatever failed later | `uncertain`, with the attempt |
| `operation show`, `context` or `operation track` of an `uncertain` or `failed` operation | The outcome of the reading; the state of the operation is a field of its own |

The present reasons are kept in typed fields, without external text. The legacy commands keep their own `status` and exit codes.

An effectful result includes references to the durable operation, attempt, receipt and evidence when available; the existing operation state, effect realization, attribution and satisfaction remain separate. Stable diagnostic codes distinguish syntax/validation, version/type, unavailable provider, policy refusal, authorization missing, stale context, resource limits, implementation failure and ambiguous external effect.

Machine stdout contains only contract data; stderr carries redacted diagnostics. Single-call default returns the response envelope; a specific `--value` mode emits only a successful, validated result and nothing on failure (nonzero exit); restrict this raw mode to pure or observational capabilities. The exit codes of the new interface are 0 for `ok` and `observed`, 2 for `denied` and `refused`, 3 for `pending` and 1 for the rest; with `--value`, only an `ok` ends with 0. Legacy exit codes do not change.

The envelope is closed and has one form, whoever gave the outcome (D-C0-8): `result` only in `ok`; `error`, with one code, only in `error`; `reasons` in the others; `details`, of a declared type, in what is not `ok`; and `operation`, with owner, ID and the capability that observes it, in `pending`, and in `uncertain` when it is known. A cancellation is an `error` with its own code. The answer of a composition that did not end `ok` also has `step`, the way to the step that caused it, whenever a step did; an error of the composition as a whole has none.

JSONL exits nonzero on any request or stream failure; per-record envelopes are authoritative, not the process status. No batch invocation is implicitly atomic, and timeout/cancellation does not imply the absence of an effect.

### 6.3 For agents and for people

The CLI is made first for machines and is friendly to people: one semantic interface, different presentations, the same authority (D-SEP5-16). Each toolbox has one CLI, with its own name, and no capability writes a parser or a help text. There is no separate CLI for agents.

```bash
sawe --help
sawe reflect.help@1 '{"capability":"text.normalize@1"}'
sawe text.normalize@1 '{"text":"hello"}'
sawe text.normalize@1 --format human '{"text":"hello"}'
```

`--format json|human` enters with C1, before the JSON object. It changes only the presentation, and `--value` refuses it.

| Scope | What |
| --- | --- |
| Minimum, in C1 | `--help` and help by ID from the registry; contextual discovery; valid examples; a diagnosis that says what is wrong, where, and what was expected; JSON as the default output; one generic renderer for people, asked for explicitly |
| Desirable, if cheap and with a real case | Tables of results; completion of IDs, versions and options for Bash, Zsh and Fish. Their absence holds nothing back |
| Later | Flags generated from the part of a schema that leaves no ambiguity, interactive forms, a TUI and configuration of presentation |

- **Presentation changes no meaning.** Outcome, reasons, stable codes and exit code are those of the envelope. A refusal, an `unknown`, an `uncertain` and the need for a person's approval stay visible, and are legible without color.
- **Presentation gives no authority.** A terminal may at most influence how something looks. It does not say who calls, does not confirm, and does not choose profile, mode or class. The format is asked for, and not guessed from the terminal.
- **Machine output stays clean.** A human format together with `--value` or `--jsonl` is refused. Diagnostics go to stderr, redacted.
- **Help and completion see the CapabilityView.** They reveal no protected capability, not even by a different error, and completion executes nothing.
- **The JSON payload stays the source.** Any later convenience produces the same payload, without silent coercion. The present commands keep their output and exit codes (D-SEP5-08).

## 7. Functional composition

### 7.1 External pipelines and internal typed graphs

External Unix pipelines enable simple reuse; the bounded internal composer provides whole-graph validation and controlled execution. They are two mechanisms, and neither stands for the other (§13.2):

| | Composition by the shell, with `--value` | Typed composition by the CTK |
| --- | --- | --- |
| What passes on | A bare JSON value, without the name of its type | A value of a declared nominal type |
| Checking | Each command checks the form of what it reads, when it reads it | The whole sequence, by nominal types, before the first step |
| Unit | One call per command, each with its own context | One call, with one context and a mediation for each step |
| Limits | Those of each command | Of calls and of time, for the whole |
| Identity | None: it is text of a shell | Data with a digest, which can be reviewed and installed |

```bash
set -o pipefail
sawe planning.compile@1 --value < model.json |
  sawe planning.solve@1 --value |
  sawe planning.summarize@1 --value
```

This shell example assumes Bash and matching proposed contracts. Each consumes exactly one object and emits a successful value; error envelopes never masquerade as data. The raw value loses semantic type identity and provenance unless represented in its type. Pipeline stages may already start before an upstream error is known; `pipefail` only reports aggregate shell failures. Hence raw pipes are not a global type checker or authorization mechanism. A downstream stage must reject missing/invalid input. Raw-value pipes never carry a mutation and, in v1, neither does the internal composer.

```bash
sawe compose.check@1 < definition.json
sawe compose.run@1 < request.json
```

A minimal composition descriptor:

```json
{
  "compositionVersion": 1,
  "inputType": "planning.model@1",
  "outputType": "planning.summary@1",
  "steps": [
    {"id": "compile", "capability": "planning.compile@1", "from": "$input"},
    {"id": "solve", "capability": "planning.solve@1", "from": "compile"},
    {"id": "summarize", "capability": "planning.summarize@1", "from": "solve"}
  ],
  "output": "summarize",
  "limits": {"maxCalls": 3, "timeoutMs": 30000}
}
```

`compose.check` accepts a descriptor; `compose.run` accepts an object containing that descriptor under `composition` and the actual payload under `input` (the two files in the CLI examples therefore have different contents). This v1 sequence notation refers to a whole predecessor value. Later explicit field bindings use a restricted source-name plus JSON Pointer [R14]; no arbitrary expressions, eval or dynamic capability references.

The composer resolves and freezes the graph, validates IDs, compatible types, acyclicity, limits, dependencies and effect restrictions before any invocation. Any unknown compatibility is rejected. Check does not execute or authorize. At runtime each leaf validates inputs and outputs. Intermediate values are immutable snapshots; outputs and receipts are kept distinct. A refusal, an error or an `unknown` blocks dependent nodes. Independent partial outputs may be diagnostic but cannot be labeled a successful composition.

**In v1 a composition has no effects.** This holds for every public composition, registered or not, whether the definition or the call comes from the CLI, the SDK or a future MCP adapter: there is one declarative representation, one invocation service and one validation. `compose.check` and the registry refuse a graph with any leaf that records or mutates, directly or through a nested composition. The journal knows operations and attempts, not instances of a composition, so nothing could say what to do with the first leaf when the second ended `uncertain` and the graph is asked again. Composition with effects needs a decision of its own, with resumption, one mediation and one authorization per leaf, and the relation to the persistent workflow that SEP-0002 leaves for later. What this document says of effectful leaves in a graph is a condition on that decision. All of it is checked before the first leaf, including nested compositions and branches that seem unreachable, and a leaf without a verifiable class is refused. Repeating a composition is a new evaluation, and what it reads outside may have changed. One sensitive capability asked by itself is another matter: it is slice C3b.

### 7.2 Operators and closure under composition

| Operator | Semantics | Proposed scope |
| --- | --- | --- |
| sequence | Feed successful result to next compatible capability. | MVP |
| map | Apply a capability to each element with bounded cardinality; ordered result collection. | After sequence |
| parallel / join | Independent branches over frozen input; explicit merge of outputs. | Later; pure/qualified observations first |
| branch | Choose a branch on a declared typed condition; no branch on unknown unless explicitly handled without mutation. | Later |
| reduce | Fold a bounded collection with a pure registered combiner and explicit initial type/value. | Later |
| iterate | Repeat with a registered stop predicate, max iterations and time budget. | Future; no unbounded recursion |

Higher-order operators accept registered capability references, never code. Parallel branches require disjoint or explicitly coordinated resource effects; no implied commutativity or atomicity. No hidden retries, compensation or looping on ambiguity. A persistent methodology workflow with durable branching/replanning is a separate concern under SEP-0002.

A composition can be installed as a new capability with its own exact ID, type contracts and version. Example: `dev.review.readiness@1` encapsulates `dev.observe@1` → `dev.qualify@1` → `dev.review.evaluate@1`, subject to explicit type bindings. Its metadata and provenance identify all transitive components. Its effect class and required authority conservatively include all reachable leaves; authority is never amplified by nesting, branching or registration. External callers use the same interface regardless of implementation kind. The graph is checked on registration and rechecked on use against the frozen identities.

For a concrete pure example, the following registration fragment assumes `text.trim@1` is installed with the same semantic type and a pure trimming implementation. The full public descriptor resolves the input/output schemas through their types and supplies documentation, implementation identity and derived effect metadata.

```json
{
  "id": "text.clean@1",
  "inputType": "text.value@1",
  "outputType": "text.value@1",
  "implementation": {
    "kind": "composition",
    "definition": {
      "compositionVersion": 1,
      "inputType": "text.value@1",
      "outputType": "text.value@1",
      "steps": [
        {"id": "normalize", "capability": "text.normalize@1", "from": "$input"},
        {"id": "trim", "capability": "text.trim@1", "from": "normalize"}
      ],
      "output": "trim",
      "limits": {"maxCalls": 2, "timeoutMs": 2000}
    }
  }
}
```

```bash
sawe text.clean@1 '{"text":"  hello  "}'
```

Its expected successful value is `{"text":"hello"}`. The fragment is declarative, not a user-controlled install command.

Agents may propose JSONC compositions, validate and qualify them, and submit repository PRs for human review; neither an agent nor its payload installs executable capabilities or changes policies in the current session. This enables declarative extension without bespoke Python for ordinary supported compositions.

### 7.3 Purity, state and effects

| Class in code (D-SEP4-7) | Descriptive properties | Example | Operational rule |
| --- | --- | --- | --- |
| `query` | Pure, or an observation of external state with its freshness; it records nothing of the managed state | Frozen `planning.compile@1`; `workflow.context@1`; `plan`; `step` that only proposes | Reflection, composition, value pipes and batch, when expressly offered. Cache only with established determinism |
| `local` | Changes the local managed state, even if it also reads | `next`, `operation track`, `operation register`, `reconcile` without `--dry-run` | Individual and explicit request, with the existing mediation and revision checks |
| `sensitive` | An external effect, or an action kept for a person even if it only changes local state | dispatch, publish, close, recover, merge, granting | Individual request under human authority, exact binding, receipt and reconciliation; never for a role that coordinates |

The class of an action is code (D-SEP4-7), and it has one source: the descriptor shows what the code defines, and a descriptor that disagrees is refused at registration. Neither a profile, a mode nor a composition changes it: where a command has modes, such as `step`, the class is that of what was really asked, and the class of a composition is never less than that of any leaf. Purity, determinism, idempotence and cache are properties, and authorize nothing. `--value` and the continue policy of the batch are only for `query`.

Some reads have operational side effects (logs, caches, SQLite bookkeeping); declare them and distinguish them from managed state mutations. A solver with variable timing, resource use or tie-breaking may not be deterministic. Idempotence, purity and statelessness are separate properties. No hidden mutable session state in capabilities: explicit state references or versioned snapshots cross boundaries; the journal remains the authority. Reuse processes only with tested isolation; cache keys include implementation/configuration identities and, for eligible observations, explicit freshness conditions.

### 7.4 Composition built in a program

The SDK is a thin adapter of the same invocation service: discover, describe, validate and invoke in C1, build compositions in C2 (D-SEP5-17). The builder describes and does not execute. What comes out of it is the definition of §7.1, as data. Example:

```python
from ctk import compose, step

pipeline = compose(
    step("normalize", "text.normalize@1"),
    step("trim", "text.trim@1"),
    input_type="text.value@1",
    output_type="text.value@1",
    limits={"maxCalls": 2, "timeoutMs": 2000},
)

definition = pipeline.to_definition()
diagnosis = client.check(definition)
result = client.run(definition, {"text": "  hello  "})
```

`definition` has the same content as the `definition` of `text.clean@1` in §7.2, and the same digest under the same canonicalization. It can therefore be reviewed in a PR, installed by a trusted host and reflected as a new capability, without Python of its own.

- **The host gives the `client`,** already with its context. The program attributes no role to itself, and does not choose a provider of context.
- **Building and checking execute nothing.** `check` passes through the whole preflight of §7.1, nested compositions included, and authorizes nothing. `run` checks context, catalog, types, policy and limits again, whether or not there was a `check`, and mediates each leaf.
- **Only references are serialized:** registered capabilities, types and permitted bindings. A closure, a function, an import or an expression is refused, not converted. Calling a private Python function and invoking a public capability stay visibly different.
- **The limits are those of v1 (§7.1), and not of the SDK.** Only `query` leaves, in every branch and level, as in any other interface. The SDK adds no effects, retries, resumption or compensation, and it does not execute a plan. A sensitive capability is asked for by itself, in C3b.
- **Types.** Reflection at runtime is the requirement. Generated `.pyi` stubs or `TypedDict` are a later convenience: projections of the registry, which do not replace the nominal and schema validation of each call. The later operators of §7.2 stay later in the SDK too.

## 8. Symbolic integration and governance

Use a shared semantic catalog with **explicit projections**, not an indiscriminate translation between languages.

| Mechanism | Role | Boundary |
| --- | --- | --- |
| JSON Schema and type registry | Shape and semantic identity of data | Do not establish correctness, permission or proof. |
| CLIPS | Derived conclusions and evidence evaluation from qualified facts | No external effects or policy overrides. |
| PDDL (bounded native search; Fast Downward only for external validation) | Plan candidates from goals, known state, bound actions, preconditions, expected effects and costs | No dispatch, grants or conversion of predictions to observations. |
| EFSM | State admissibility over finite declared facts | Not the owner of state or authorization. |
| OPA/Rego | Contextual policy for identity, role, action and parameters | Cannot override mandatory guards or create a human grant. |
| SQLite journal | Durable operation/attempt/call identity, revision and causal history | Cannot prove external effects merely by having a record. |
| TLA+/TLC | Model qualification, invariants, bounded exploration/replay | Outside operational authorization; model proof is not implementation proof. |
| Z3 (optional future) | Bounded constraint questions where justified | Not adopted by SEP-0003; require separate decision and qualification. |

Illustrative composable capabilities: `observation.qualify@1`, `logic.infer@1`, `policy.evaluate@1`, `state.enabled@1`, `planning.compile@1`, `planning.solve@1`, `planning.validate@1`, `workflow.reconcile@1`; future qualification-only `model.check@1` and optional `constraint.solve@1`. Wrapping a motor does not make it available to every role or installed host. Operational and qualification surfaces must be distinct.

The domain's authoritative action → capability → purpose mapping remains intact; bind typed parameters to predicates and effects and cross-check versions/guards across EFSM, planner and registry. Not every capability is plannable (reflection, authorization management and internal mechanics are obvious examples). The PDDL planner can eventually synthesize a typed sequence or graph by solving for a target state/type, not by guessing schemas. It may choose observations when explicitly modeled. The resulting plan must satisfy the composition and existing guided execution guards; it is a proposal. Pure dataflow composition is not identical to planning over a changing world. No full-plan authorization, automatic execution of a predicted-only step, or replacement of established human confirmations.

Example: from an IssueRef and qualified observations, recommend the next review-cycle action, or block with missing evidence; the PR need not exist at discovery time. Any real dispatch must be bound to a supported purpose and exact current target, with authorization rechecked at dispatch. Existing issue/PR eligibility and work-unit bindings are not relaxed by this example.

Of this table, the CTK provides only the generic infrastructure of the first row: the nominal, versioned registry of types and the validation of contracts by the adopted profile of JSON Schema (§5.2). What the types mean belongs to the domain. The other mechanisms are not part of its core. The engines are connected by providers, or used in the host's infrastructure of qualification, according to the responsibility of each. The journal, the policy, the grants and the reconciliation stay under the authority of the host: the CTK defines ports for them where they apply and enforces the answer (§4.2), and that does not make them interchangeable providers. The CTK does not translate between engines, does not choose among their answers, and does not replace the operational and domain authorities.

## 9. Security, failure and audit

The invocation pipeline MUST: (1) resolve the exact registered capability, (2) parse/validate bounded input, (3) derive trusted identity/context and effect class, (4) check role, EFSM where applicable, policy, mandatory guards and precise human authorization, (5) reserve/check the relevant revision/generation at the existing transactional boundary, (6) execute the trusted adapter, (7) validate the result, and (8) persist/associate applicable receipts and reconcile evidence using the existing operation semantics. These layers are conceptual; do not duplicate domain logic or move authoritative checks earlier than the last point the runtime controls.

Steps (3) and (4) are those of §4.1, for every caller and every path. The context is resolved inside the trusted boundary and verified again at each call and at each leaf. A positive answer of reflection, validation or planning is not an authorization.

Invariants:

- Default deny on unknown/unavailable authority, unsupported version, incomplete binding, stale state or failed mandatory validation. A pure functional path need not open a journal just to normalize immutable data.
- Caller-supplied role, identity, profile, snapshot, digest, grant ID, annotations or tool description are not proof of authority. Constrain a grant to the exact material capability/implementation/configuration, target, parameters, purpose and expiry under the existing authorization model; changes require re-evaluation or a fresh grant.
- SEP-0002 explicitly notes that the existing grant digests do not yet cover the material effective configuration. Before promoting a sensitive invocation through this interface, define and qualify that binding; do not assume it already exists. That is slice C3g, the gate of C3b (D-SEP5-14, RC-13). The domain and host declare, with a version, which parts of the configuration are material and why: the binding, the contract, the implementation, the policy, the machine and the profile when it matters. Facts, revision and snapshot are not configuration, and the present guards keep checking them. The binding is checked at the last point before sending, for exact and scoped grants. A grant without it is not accepted in the new path, and the legacy path does not change. Each effectful leaf checks current authority even after successful preflight and confirmation. Preserve SEP-0003/0004 invariants (revision/generation, uncertainty, unique call, no unsafe repeat), including the remaining external race window.
- Validate outputs without declaring an ambiguous external mutation undone when validation fails. Timeout, cancellation, disconnect or malformed receipt after sending leads to uncertainty and reconciliation, not blind retry; only a proven not-started case can be retried under the applicable contract and authority.
- Record correlation, exact capability and contract digest, composition identity/step, effective configuration, input identity (redacted/minimized as required), policy/machine decision, attempt/call/receipt and evidence references for managed effects. Preserve historical contracts and avoid logging credentials, sensitive payloads or raw untrusted text.
- No arbitrary subprocess/shell commands, dynamic imports, path traversal, remote schema fetches, prompt injection through metadata or unverified/untrusted provider registration. Bound bytes, depth, execution time, graph size, parallelism, recursion and memory; isolate untrusted providers and symbolic engines according to deployment.
- The gateway mediates only calls passing through it. OS/container/host sandboxing, restricted credentials, network policy and direct-tool controls are complementary. A capability string or JSON Schema is not an enforcement sandbox. No claim of complete mediation of an unrestricted shell.
- The CTK makes the generic checks (contract, class of the binding, limits, one mediation per leaf) and asks the host for the decision. It has no authorization of its own, no journal and no fallback when the host does not answer. Installing a provider, registering it, listing its capabilities and reading its manifest give no authority.

## 10. MCP, SDK, Toolbox and portability

Map the same semantics to MCP, without making MCP a dependency of the kernel. Target an explicitly pinned MCP revision (the 2026-07-28 tool specification is a reference point [R4]); qualify tool naming, metadata, pagination, protocol-version behavior and error mapping against that revision.

| Native interface | MCP mapping |
| --- | --- |
| Registry/reflection | `tools/list` and, where needed, explicit reflection tools/resources |
| ID + version | Collision-free legal tool name; reversible mapping table (e.g. `workflow.context.v1` where allowed) |
| Input contract | `inputSchema` and `tools/call.arguments` |
| Successful result | `outputSchema` and `structuredContent`. The 2026-07-28 revision accepts any JSON value; using an object is a choice of the SAWE profile, which also serves earlier revisions |
| Framing | `resultType: "complete"` says that the answer is complete, never that an effect happened |
| Refusal/error | An unknown tool or a malformed request is a protocol error; a failure of the tool is `isError`; a domain refusal keeps its outcome and reasons |
| `pending`/`uncertain` | A structured result with the outcome, the references of operation and receipt, and how to observe it; never a success of the effect, nor `input_required`. The tasks extension, outside the core protocol, is optional and needs its own decision |
| Composition check/run | Optional explicitly exposed tools, still mediated per leaf |
| Catalog updates | Revision-supported discovery/invalidation mechanisms, not assumed session behavior |

A client receiving advertised metadata still needs contextual execution authorization. Do not assume all MCP revisions permit per-session catalog filtering or share change-notification semantics. In the 2026-07-28 revision the list must not vary per connection, but may vary by the authorization presented on each request: use that where requests are authenticated. Order the list deterministically. Elsewhere, expose only a safe static subset per served endpoint and use authorized reflection/context checks for finer visibility. Do not put internal permissions or secrets in MCP metadata; client hints such as read-only annotations are not enforcement. CLI JSONL is not MCP JSON-RPC; implement transport translation, not protocol conflation. From C1 on, identity, types, reflection and outcomes are independent of the transport, with a documented mapping and vectors for that revision. The adapter itself is C4, and a capability whose outcomes it cannot represent is not exposed. No interoperability exists today.

SDKs and HTTP/subprocess bindings use the same canonical request semantics and dispatcher (§4.2, §7.4). Only the native execution of trusted functions is needed at first; subprocess and HTTP wait for a concrete need. Native Python remains available for private implementation. A persistent local subprocess is an optional optimization to reduce engine startup costs, not a required daemon. Remote calls need authenticated transport, audience/principal binding, bounded execution and uncertainty semantics; no default networking.

The Acessilia Toolbox already offers a related capability architecture; qualify compatibility against actual descriptors and routes before adopting any common syntax. Aim for shared identity/version, schema/type conventions, reflection, invocation/outcome and conformance vectors, not a mandatory SAWE Toolbox microservice deployment. The Toolbox adopts the CTK only by a decision of its own project, and nothing here changes it. SAWE may use lightweight local/subprocess adapters for symbolic engines while Acessilia keeps its document-processing services. If a common protocol is viable, a narrow independent specification can be extracted after two real consumers demonstrate reuse.

### 10.1 Distribution: the CTK, and toolboxes made of providers

Two separations are easily confused, and have different evidence:

| Separation | What it is | Evidence and decision |
| --- | --- | --- |
| Generic code | The CTK in a repository of its own, with SAWE as consumer | C0 shows the boundary and the benefit, and the maintainer decides expressly (D-SEP5-18) |
| Public protocol | A specification that others can implement, with a commitment of compatibility | Two real consumers in C6, and a later decision (D-SEP5-10) |

The first does not prove the second: a small repository with one consumer shows no portability.

**The CTK.** It lives in the repository `A11yDevs/ctk`, created by the maintainer on 2026-12-29, with the Python module `ctk`, the distribution `a11ydevs-ctk` and the MIT license (D-C0-5). Release [0.1.0](https://github.com/A11yDevs/ctk/releases/tag/v0.1.0) delivers C1, and `tests/test_ctk.py` compares three queries of SAWE through it with the commands of today ([#175](https://github.com/A11yDevs/sawe/pull/175)). CTK, SAWE and Acessilia Toolbox have versions of their own. A consumer depends on an exact, qualified version of an artifact, and an update has its qualification and its rollback: never a floating branch in a release, a mandatory Git submodule or a circular dependency. For SAWE it is a dependency of development only until C3a, and from then on a runtime dependency with exact version and SHA-256 (D-C0-6), which lot 2 of the first part of C3a makes it, with release [0.3.0](https://github.com/A11yDevs/ctk/releases/tag/v0.3.0); what D-SEP5-13 avoids is a third-party validator. While it is experimental, the protocol lives with its reference implementation.

**The way back.** The core depends on nothing and has few files. If the separation does not pay, it returns to SAWE as an isolated module, with the same import tests. The completion of this SEP does not depend on the repository.

**Toolboxes.** The portable unit of extension is the provider: a trusted package with manifest, types, capabilities, compositions, bindings and tests. A possible layout, not a ratified format:

```text
text-provider/
  manifest.jsonc
  types/
  capabilities/
  compositions/
  implementations/
  provider.py
  tests/
```

- **The manifest is data.** It has identity, version, namespaces, dependencies and references to contracts. It names no module to import, no command and no URL to execute. Only the Composition Root connects an implementation.
- **Installed, enabled, visible, authorized.** Four different states, and each one is decided separately. Python entry points, if used, only show candidates; the explicit configuration of the host enables them.
- **Everything resolves before the catalog is offered.** A conflict of namespace, type or ID, a missing version or dependency, an ambiguous binding, a digest that does not match or a provider that is not enabled is refused with a diagnosis, and never resolved in silence.
- **What does not exist here:** automatic download or installation, a remote catalog, a marketplace, or a loader that takes imports or shell from JSONC or from a payload.

External providers are the stage E3 of SEP-0002, and its evidence is required: compatibility, trust, isolation, test of the wheel and rollback, with a real case.

## 11. Migration, qualification and acceptance

No breaking replacement of the 1.0.0 stable public surface. Existing commands retain grammar, behavior, JSON fields, exit codes and guards. They progressively become thin compatibility adapters to the same semantic executor. Commands with no clear mapping remain temporarily legacy, explicitly inventoried. A mutation must not gain a second enforcement path. Migrate in small parity-tested slices, remove duplicated decision code only after equivalence is established. Preserve journal formats and historical interpretation; any incompatible change needs a separate explicit decision, migration and rollback rehearsal.

| Slice | Deliverable and promotion evidence |
| --- | --- |
| C0 | Inventory real main/tag baseline: public commands/options, outputs, effect classes, capabilities, host/policy bindings, planning IDs and dependencies. Map, do not rename by guesswork. Record latency/size baseline. Inventory also where the identity of person and agent comes from in Orca and in the local shell, the threat model, every consumer of `sawe-role` and every path that could escape the gate; propose the smallest ContextProvider. For the CTK: prototype the boundary in isolation, without effects and without creating a repository; compare the real contracts of the Acessilia Toolbox (names, sync and async, job states, idempotency, isolation); check names, license and packaging; measure the baseline of RC-18, and recommend the separate repository or the fallback. |
| C1 | Minimal registry and nominal types, strict schema validation, reflection list/describe/validate/help; pure fixtures and native CLI/SDK entry. The minimum of §6.3. In the CTK; a SAWE fixture enters by a port. |
| C2 | Sequential native composition, check/run, limits, error propagation, shell data mode; registered pure composite and second-domain fixture. The builder of the SDK, equivalent to the declarative definition, and the second domain as a provider, without a change in the core. |
| C3a | In two parts (D-C0-11). First, in the 1.3.0: queries and local records in `sawe`, under one gate, with records only for a corroborated agent. Then, with the isolation and the evidence of RC-14: migrate the consumers of `sawe-role` and remove its script, parser and entry point, keeping its functions of mediation in the common core. No new sensitive effect. |
| C3g | Binding between grant and material effective configuration, under SEP-0002 §5 (E1) or here, with a single authority (D-SEP5-14, RC-13). It is the gate of C3b, and it goes ahead without it, because it also protects the grants of today. |
| C3b | After the 1.3.0, with the isolation (D-C0-13). One individual sensitive operation, after C3a and C3g, in a controlled test host with reconciliation gates. No real work effects by default. |
| C4 | Only with an identified consumer. Generic MCP adapter against a pinned revision, schema/name/outcome mappings and cross-transport conformance; demonstrate no bypass. |
| C5 | Explicit symbolic catalog projections and plan-to-composition validation in shadow first; guided step remains human-confirmed and authorized. Extend operators only with actual consumers and qualification. |
| C6 | Cross-project prototype with Acessilia Toolbox or another independent provider, with its real contracts, conformance suite and decision on protocol extraction. It is the proof of portability, and a fixture does not stand for it. |

The SEP can be completed once the agreed mandatory scope (C0, C1, C2, C3a whole, C3g and C3b, by D-SEP5-11) is evidenced, including a second domain and one registered nontrivial composition using two or more capabilities. C4–C6 are direction and separately promoted work, each by a concrete case. Do not delay the existing pilots on this initiative.

**Order of adoption.** SAWE first, and the Acessilia Toolbox later if its project so decides. Release 1.3.0 brought C1, C2, the first part of C3a and C3g (D-C0-11, D-C0-13). The release does not complete this SEP: the rest of C3a and C3b wait for the isolation. C4, C5 and C6 are conditions of neither. Authorizing each next slice is a decision of its own.

| ID | Proposed acceptance criterion |
| --- | --- |
| RC-01 | Every migrated public capability has exact version, input/output schemas, semantic type, examples, dependency/effect metadata; unknown/duplicate version and invalid providers fail explicitly. Each public ID resolves to one internal binding, each type to one schema, and the class is that of the code. |
| RC-02 | A client with only bootstrap instructions can discover, validate and invoke a permitted unfamiliar capability; list/describe expose only authorized metadata, by the CapabilityView of the context, with and without a profile. |
| RC-03 | Invalid JSON, duplicate keys, coercion attempts, overflow/size/depth violations and invalid outputs reject with stable typed diagnostics. No invalid request initiates an effect. |
| RC-04 | Type-compatible sequences execute; same-shape different semantic types, cycles, missing bindings, exhausted limits and unregistered references are detected; no arbitrary evaluation. Only `query` leaves, including nested ones. |
| RC-05 | A registered composition is itself discoverable/invocable; nested effects/permissions cannot escalate. Failures/unknown block dependent stages; validate each leaf. |
| RC-06 | Legacy command fixtures and new interface are semantically equivalent, including refusal and uncertain cases, with no change to documented legacy CLI contracts. The same work asked through both has the same `operation_key` and finds the same operation, in whatever state, without another call. |
| RC-07 | Policy/EFSM/generation/authorization stale-race, missing-grant, ambiguous-send, replay, cancellation and concurrency tests preserve SEP-0003/0004 invariants. No predicted or merely returned result becomes proof. |
| RC-08 | A second domain adds descriptors/implementations without modifications to generic CLI/composer; architecture/import tests verify dependencies. |
| RC-09 | CLI and SDK conformance vectors yield equivalent decisions and results for the same frozen context, or an explicit transport limitation; no adapter bypass. The mapping to MCP is documented with vectors; the same ones run against the adapter when C4 is promoted. |
| RC-10 | Independent expected-value tests, schema-negative fixtures, mutations and, where relevant, TLC model plus implementation transition/interleaving checks. Model limits/failures are inconclusive, never proof. |
| RC-11 | Measure cold/warm latency, CPU/memory, payload bytes, schema discovery size, startup costs and CI duration against baseline; the budgets of C0 are adopted (D-C0-10), and each slice is measured against them before it is promoted. No claimed performance gain without evidence. |
| RC-12 | Rollback keeps the original journal/evidence meaning. Dry-run/observe default and human-controlled sensitive actions survive migration; any incompatible extension requires a ratified decision. |
| RC-13 | A grant given under one material effective configuration is refused under another, both exact and scoped, with no attempt and no external call, also when the change comes after the preflight. A change that is not material does not invalidate it. A grant without the binding is refused in the new path, and old grants and journal stay as they are. |
| RC-14 | One CLI, with verified context. Two legitimate contexts see different views of one catalog. An absent, forged, expired or foreign context, a self-declared role, and a changed scope, profile, directory, grant or provider give no authority and cause zero effects. No path escapes the gate: legacy CLI, SDK, stdin, batch, reflection or composition. The chosen boundary has an integration test in the real host. At the end of C3a neither `sawe-role` nor a substitute of it exists. It is met only with isolation, after the 1.3.0 (D-C0-11). |
| RC-15 | One contract for people and agents. A capability newly registered appears in help and reflection, with the same meaning and visibility, valid examples and a coherent diagnosis, and without a parser of its own. A presentation changes neither outcome, exit code nor authority, and does not pollute JSON, JSONL or value pipes. Complements RC-02 and RC-09. |
| RC-16 | One composition in SDK and data. The builder gives the same definition as the declarative form, and going and coming back keeps types, IDs, limits and digest. CLI and SDK give equivalent results and refusals for one frozen context. A leaf that is not `query`, direct or nested, is refused in preflight. Building and checking execute nothing. Complements RC-04 and RC-05. |
| RC-17 | Independent core and trusted providers. A provider of a second domain enters without a change in core, CLI or composer. Tests of imports find no engine, SAWE, Toolbox or transport in the core. A conflict, a missing binding and a provider that is not enabled are refused; nothing from a manifest or payload is imported or executed. Without mediation there is no privileged fallback. Complements RC-08 and RC-14. |
| RC-18 | Cost of extension, measured. In comparable cases, before and after: the fixed infrastructure, and per capability the Python, descriptors, documentation, tests and time, with domain logic counted apart; generic places changed, with zero as the objective in the supported scope; latency, dependencies and CI. An increase is reported as well. No guard or test is removed to save lines, and no saving is claimed without the measure. The goal is one contract per command and zero generic places; the cost in lines is reported, without a goal (D-C0-10). Complements RC-11. |

**Mutations the future suites must catch,** each in its own suite and never in a real pilot: a schema duplicated in a descriptor; a protected capability shown by help; a refusal that the human format shows as success; a call made by the builder or by `check`; a graph checked only at its root; a provider imported from a payload; a concrete dependency in the core; the mediation removed; an absent context taken for the maintainer. These criteria are for the slices that deliver them, and accepting this text does not mean that any of them is met.

## 12. Related work and position

| Work | Relevant precedent | Difference in scope / lesson |
| --- | --- | --- |
| Unix pipes [R1], PowerShell and Nushell [R2] | Small composable commands, structured object streams and typed custom commands. | Adopt familiar dataflow and ergonomics; add explicit semantic contracts, versioning and effect governance. Shell exit codes are not proofs. |
| Common Workflow Language (CWL) [R3] | Portable typed command-line tools and workflows, nested workflows, scatter/gather. | Closest established model to declarative CLI composition; this SEP emphasizes reflective runtime discovery and contextual agent authority rather than scientific-job execution. |
| MCP [R4] and OpenRPC [R5] | Tool/method descriptions, structured discovery and invocation contracts. | Reuse transport conventions and discovery; don't invent another RPC unless needed. General typed composition and SAWE-specific proof/authorization semantics require explicit additional contracts. |
| OWL-S (2004) [R6] | Semantic service description with inputs, outputs, preconditions, effects (IOPEs); atomic/composite processes and control constructs. | Closest conceptual predecessor: names/types and metadata alone are not novel. Prefer lightweight JSON contracts and explicit operational evidence rather than requiring OWL ontologies. |
| Sirin et al., SHOP2 (2004) [R7] | Translation of OWL-S to HTN planning and execution of composed services; formal translation result. | Closest scientific precedent for integrated automated composition. SAWE uses PDDL, qualified observations and supervised execution, not necessarily HTN. |
| Kuter et al., ENQUIRER (2005) [R8] | Information acquisition during HTN planning with incomplete initial state. | Relevant to distinction between observation and mutation, freshness, uncertainty and replanning. |
| Toolformer, ToolLLM, LLMCompiler [R9–R11] | Learning tool use, large-catalog tool retrieval and parallel function-call planning/execution. | Modern agent baselines; our hypothesis is that explicit types, reflection and symbolic governance reduce preventable errors and costs. |
| WebAssembly Component Model/WIT [R16] | Language-independent typed interfaces and component composition. | Study interface identity, compatibility and link-time validation; no Wasm requirement. |
| PDDL [R17] | Declarative actions, state and planning problems. | Reuse established planning representation without treating expected effects as realized effects. |

OWL-S + SHOP2 is the closest identified conceptual and scientific antecedent; Nushell is particularly close to the desired CLI experience and CWL to declarative workflows. WSMO is another relevant semantic-service tradition [R18]. The comparison is scoped, not a feature-by-feature conformance test or exhaustive literature review. In particular, other work may address authorization, effects or workflow recovery more deeply than this comparison. The possible contribution is integrating a lightweight, transport-independent reflective capability contract and bounded typed composition with a neuro-symbolic agent workflow that explicitly qualifies evidence, effects and authority. Separating the generic part in a toolkit adds the hypothesis that a contract written once lowers the cost of each new capability (RC-18). Its patterns, such as ports and adapters, are established and not a contribution. Originality and benefits remain hypotheses requiring systematic review and experiments.

### 12.1 Potential scientific evaluation and open specification

Compare matched agents on held-out tool contracts in software and document tasks:

1. Conventional CLI plus documentation.
2. Standard MCP tools with equivalent functionality.
3. Reflective typed interface without symbolic synthesis.
4. Same interface with symbolic planning/qualified evidence, optionally with composition ablations.

Hold model/version, tool functionality, budgets, permissions, tasks and environment constant where feasible. Distinguish interface effect from planner and catalog-retrieval effects. Count completed tasks with independent effect oracles, invalid calls, unauthorized attempts and actual violations, recovery after injected faults, discovery/schema and total tokens, wall time, cost and overhead. Include unfamiliar capabilities, version drift, ambiguous failures and limited context; report distributions, failure categories, repeated trials and uncertainty. SWE-bench tasks may provide a software setting but do not alone test discovery, security or attribution [R19]. No savings or superior accuracy are asserted before measurement.

An eventual open protocol (working name **Reflective Composable Capability Protocol**, RCCP; name collision check pending) would be the specification, and the CTK an implementation of it. It could standardize discovery, identity/version, contract schema, input/output/error framing, semantic type compatibility, effect metadata, bounded composition and interoperability/security considerations. Keep SAWE-specific journal, motors, policy implementations and methodologies outside the protocol core. Start with project SEP, two independently implemented consumers/providers and portable conformance vectors; then discuss a reproducible draft publicly. An Internet-Draft can be submitted through IETF Datatracker; publication as an independent Informational or Experimental RFC is subject to editorial review and Internet-community relevance, not a standards endorsement [R20–R21]. Alternatively propose a scoped MCP SEP/extension if a demonstrable protocol gap remains [R22]. No RFC, external submission, project affiliation or adoption is implied by this draft.

## 13. Decisions

The decisions below record architectural direction, not implementation progress. They come in two groups, and the last item says what the amendment does not decide:

- **Ratified:** as direction only, by the maintainer: six (01, 03, 07, 08, 11 and 15) in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160), and four (16, 17, 18 and 19) in that of [#168](https://github.com/A11yDevs/sawe/pull/168). Three more (02, 06 and 13), and the part of 04 on single calls and errors, were ratified in that of [#173](https://github.com/A11yDevs/sawe/pull/173), with the decisions of §13.1. 05, and the part of 04 on value pipes, were ratified with the authorization of C2 (§13.2). None of the merges authorized a slice. C0 and C1 were authorized apart, on 2026-12-29, and are done; C2 was authorized on the same day (§13.2); the first part of C3a, on 2026-12-30 (§13.3); the others wait for the maintainer's express authorization, and none is a requirement of release 1.2.0.
- **Proposed after C0:** they wait for the slice that uses them, with its specification in `docs/specs/sep-0005/`. The merges did not ratify them, nor the concrete mechanism of the ContextProvider. A guard already ratified in another SEP does not become optional by being mentioned here.
- **Limits of the four of the amendment:** none of them creates the CTK, authorizes a slice, or decides names, formats, options or APIs.

| ID | Decision | Status |
| --- | --- | --- |
| D-SEP5-01 | Adopt a transport-independent, capability-first public invocation boundary, with one CLI for humans and agents; retain ordinary functions internally. | Ratified by the maintainer, 2026-12-28, in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-02 | Exact versioned dotted IDs, strict JSON contracts plus nominal semantic types; JSONC only for trusted definitions. | Ratified by the maintainer, 2026-12-29, in the merge of [#173](https://github.com/A11yDevs/sawe/pull/173) |
| D-SEP5-03 | Reflection is mandatory and visibility-aware; help derives from the registry. | Ratified by the maintainer, 2026-12-28, in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-04 | JSON single calls, framed JSONL batch mode, validated value pipes for non-mutating calls, structured errors. The part on single calls and errors was ratified by D-C0-9, and the one on value pipes with the authorization of C2. Batch is deferred, and waits for concrete cases of use (§13.2). | Ratified in part by the maintainer, 2026-12-29, with the authorization of C2 |
| D-SEP5-05 | Start with bounded sequences and registered compositions, without effects in v1; promote later operators only upon use and qualification. | Ratified by the maintainer, 2026-12-29, with the authorization of C2 |
| D-SEP5-06 | Explicit effect classes, defined in code with one source, and per-leaf mediation; no new authorization, unsafe retry or journal authority. | Ratified by the maintainer, 2026-12-29, in the merge of [#173](https://github.com/A11yDevs/sawe/pull/173) |
| D-SEP5-07 | Preserve action → capability → purpose and engine responsibilities; projections are validated mappings, not automatic equivalence. | Ratified by the maintainer, 2026-12-28, in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-08 | Legacy public surface remains compatible; migrations require parity and rollback. `operation_key`, journal and grants keep their present identities. The removal of the experimental `sawe-role` is a deliberate exception. | Ratified by the maintainer, 2026-12-28, in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-09 | Implement MCP as a thin adapter, pin its revision; no mandatory transport dependency or service deployment. | Proposed after C0 |
| D-SEP5-10 | Aim for a shared protocol with Acessilia Toolbox after compatibility inventory and second implementation, proven in C6; avoid premature extraction. Separating the generic code at the start (D-SEP5-18) is another matter: it publishes no protocol, makes no commitment of interoperability and proves no portability. | Proposed after C0 |
| D-SEP5-11 | C0, C1, C2, C3a, C3g and C3b are the completion cut; C4–C6 are separately promoted by a concrete case; no release/pilot blocking or Z3 requirement. The cut completes the SEP, and no longer the 1.3.0 (D-C0-11, D-C0-13). | Ratified by the maintainer, 2026-12-28, in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-12 | Scientific evaluation and possible open RFC/MCP proposal follow evidence and community review; no novelty claim now. | Proposed after C0 |
| D-SEP5-13 | Native runtime validator over a closed and versioned subset of JSON Schema, without an additional dependency on a third-party validator in the runtime of the generic infrastructure; `jsonschema` only in development and CI, as the oracle of parity. Whether SAWE comes to depend on the CTK has a qualification and a decision of its own (§10.1). | Ratified by the maintainer, 2026-12-29, in the merge of [#173](https://github.com/A11yDevs/sawe/pull/173) |
| D-SEP5-14 | A new sensitive path requires a grant bound to the material effective configuration, exact or scoped; C3g comes before C3b. | Ratified by the maintainer, 2026-12-30, in the merge of [#184](https://github.com/A11yDevs/sawe/pull/184) |
| D-SEP5-15 | Replace D-SEP4-8 as to the mechanism of entry: one CLI `sawe`, mediation by verified context and one executor; `sawe-role` is removed at the end of C3a, without shim, under RC-14. D-SEP4-7 and the other guards stay. C3a was divided, and the removal is of its second part (D-C0-11). | Ratified by the maintainer, 2026-12-28, in the merge of [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-16 | One contract, registry and invocation service from which the interfaces for people and programs derive; the CLI is machine-first and human-friendly, one per toolbox. It fixes no syntax of formats, generated flags or completion, and asks for no TUI. | Ratified by the maintainer, 2026-12-29, in the merge of [#168](https://github.com/A11yDevs/sawe/pull/168) |
| D-SEP5-17 | Functional and reflective SDK, whose compositions use the same declarative, serializable representation as the other interfaces. Public composition in v1, whatever the interface, admits only `query` leaves, nested ones included. It fixes no concrete API, syntax, later operator or transport mechanism, and admits neither arbitrary code nor composition with effects. The concrete sequences and operators stay in D-SEP5-05, which this one does not ratify. | Ratified by the maintainer, 2026-12-29, in the merge of [#168](https://github.com/A11yDevs/sawe/pull/168) |
| D-SEP5-18 | The CTK as a generic and portable toolkit, preferably in a repository of its own, after the evidence of C0 and an express decision; a toolbox is a logical instance, and SAWE the first consumer. It creates no repository or package, fixes no version, and declares neither compatibility with the Toolbox nor an RFC. | Ratified by the maintainer, 2026-12-29, in the merge of [#168](https://github.com/A11yDevs/sawe/pull/168) |
| D-SEP5-19 | Hexagonal and functional boundary: dependency inversion, ports and adapters, registry, trusted providers and Composition Root. The core depends on no consumer or implementation, and the host keeps the authority. It imposes no hierarchy of classes, injection framework or new security system. | Ratified by the maintainer, 2026-12-29, in the merge of [#168](https://github.com/A11yDevs/sawe/pull/168) |

### 13.1 The decisions of C0

Ratified by the maintainer on 2026-12-29, in the merge of [#173](https://github.com/A11yDevs/sawe/pull/173). The evidence and the reasons are in the [opinion of C0](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/parecer-c0.md), in Portuguese.

| ID | Decision | What it changes here |
| --- | --- | --- |
| D-C0-5 | The CTK is born in a repository of its own, with the module `ctk`, the distribution `a11ydevs-ctk` and the MIT license. | §10.1 |
| D-C0-6 | Until C3a, the CTK is a dependency of development only of SAWE; from then on, an exact version with SHA-256. | §10.1 |
| D-C0-7 | IDs take `_`. The profile takes `type` with two names, if one is `null`, and only integers in the numbers of a schema. Nothing else enters version 1 of the profile. | §5.1, §5.2, D-SEP5-13 |
| D-C0-8 | One closed form of the envelope, and the exit codes of the new interface. | §6.2 |
| D-C0-9 | Ratify D-SEP5-02, 06 and 13, and the part of D-SEP5-04 on single calls and errors. | §13 |
| D-C0-10 | Adopt the budgets of the [measures](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/medidas-e-distribuicao.md). The goal is one contract per command and zero generic places; lines are reported, without a goal. | RC-11, RC-18 |
| D-C0-11 | C3a is divided. The common gate, the queries and the records of corroborated agents enter the 1.3.0; the removal of `sawe-role` and the whole of RC-14 wait for the isolation. | §4.1, §11, D-SEP5-11, D-SEP5-15, RC-14 |
| D-C0-12 | D-SEP4-9 stays in `sawe-role`. In the new path, an unknown identity makes no record. | §4.1, SEP-0004 |
| D-C0-13 | C3b leaves the 1.3.0 and waits for the isolation. C3g goes on. | §11, D-SEP5-11 |

### 13.2 The decisions that open C2

Taken by the maintainer on 2026-12-29, in the project, on authorizing slice C2. The [specification of C2](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/especificacao-c2.md), in Portuguese, has the details (D-C2-1 to 6), ratified in the merge of [#176](https://github.com/A11yDevs/sawe/pull/176).

- **Ratified: D-SEP5-05.** Composition in v1 is a bounded sequence of queries, checked before it runs, and a host can install one as a capability.
- **Ratified: the value pipes of D-SEP5-04.** Queries are chained in the shell with `--value`.
- **Deferred: the JSONL batch of D-SEP5-04.** It is kept as a future evolution. Resuming it needs a concrete case of use that neither a single call, a pipe nor a composition serves, and a decision of its own.
- **Kept apart:** composition by the shell and typed composition by the CTK (§7.1).
- **Authorized: C2, and only it.** The slices after it still wait for an express authorization.

### 13.3 The decisions that open the first part of C3a

Taken by the maintainer on 2026-12-30, in the project, on authorizing the first part of C3a. Its [specification](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/especificacao-c3a-1.md), in Portuguese, has the details (D-C3A-1 to 15), which the merge of [#178](https://github.com/A11yDevs/sawe/pull/178) ratified on the same day.

- **Who is not recognized** only has help, discovery and neutral queries. For a person, the restriction is transitory, until there is a reliable mechanism that establishes the human context. The commands of today do not change.
- **`sawe-role`** stays only as a transitory mechanism, without functional expansion, and its future removal is preserved.
- **The names of the actions in the profile,** and its format, do not change. Whoever uses the old rules without declaring the role has to add the role and the policy of the domain. Their translation to IDs is a single one, explicit and testable, in SAWE, without duplicating policies and with nothing of SAWE in the CTK.
- **The rules of `coordinator-sawe.json`** move to the checked path, with tests against bypasses of the mediation and functional regressions.
- **Contextual mediation is not effective isolation.** RC-14 stays open after this part.
- **Authorized: the first part of C3a, and only it.** The slices after it still waited for an express authorization.

### 13.4 The authorization of C3g

Given by the maintainer on 2026-12-30, in the project, with no reservation. Its [specification](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/especificacao-c3g.md), in Portuguese, has D-C3G-1 to 9, which the merge of [#184](https://github.com/A11yDevs/sawe/pull/184) ratified on the same day, with D-SEP5-14. They answer the question of which projection of the configuration a grant covers. **It is done:** the maintainer merged its implementation, [#185](https://github.com/A11yDevs/sawe/pull/185), on 2026-12-30.

- **Authorized: C3g, and only it.** The rest of C3a and C3b wait for the isolation and for an express authorization.

### 13.5 The cut of 1.4.0

**Ratified by the maintainer, 2026-12-30, in the merge of [#188](https://github.com/A11yDevs/sawe/pull/188).** The direction is of that day: remove the legacy, break the compatibility of the interfaces and reduce the scope. It came together with [SEP-0006](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0006-delimitacao-de-responsabilidade.md), in Portuguese, which has the reasons. Where the rows above differ from this section, this section prevails. The code follows it in parts, and until a part is in `main` what it replaces is still there. The deliveries of 1.3.0 do not change.

**The isolation that RC-14 asks for was not reached, and nothing here says that it was.** The condition is replaced by a decision, because what it protected leaves the product: SAWE no longer dispatches, publishes or authorizes external effects.

| What changes | Until 1.3.0 | From 1.4.0 |
| --- | --- | --- |
| The slices C0, C1 and C2 | Done | Kept: contracts, reflection, and composition of queries only |
| The rest of C3a (D-C0-11, D-SEP5-15) | Waits for the isolation | Done by the cut: `sawe-role`, its parser and rules, and the grammar of commands leave, with no alias or shim |
| Who may record (D-C0-12) | Only a corroborated agent of OpenCode | A consumer that the profile declares, with the capability in its list and `--mode execute`. The name is a scope and proves no identity. Without a declared consumer nothing is recorded |
| RC-14 | One CLI, verified context, isolation and no `sawe-role` | One CLI and one gate. A consumer that is absent, unknown or without the capability, and a scope, profile or operation of another, cause zero effects. No legacy path stays. Nothing sensitive is offered. The isolation becomes a condition of C3b |
| C3g, RC-13 and D-SEP5-14 | Grants bound to the material configuration | The grants of dispatch and publication leave with their executors. The requirement stays for any future sensitive decision: a new path takes no grant without the binding |
| C3b (D-C0-13) | After 1.3.0, with the isolation | After 1.4.0, for an internal sensitive effect with a concrete case and an authority that the caller cannot declare. Never a dispatch by name. It has no privileged substitute meanwhile |
| C4, C5 and C6 | Each promoted by a concrete case | The same, after 1.4.0. A second client of the same contract is not the proof across projects of C6 |
| The cut of conclusion (D-SEP5-11) | C0, C1, C2, C3a, C3g and C3b | The same for this SEP. C3b is no criterion of 1.4.0 |
| SEP-0004: D-SEP4-7, 8 and 9 | The class of an action is code; an entry of its own; unknown identity records there | D-SEP4-7 stays. D-SEP4-8 and D-SEP4-9 end with `sawe-role` |
| Stability (V1-D1 of SEP-0001, D-SP-3) | The surface of 1.x is stable | The promise ends at 1.3.0, by the exception of a prototype (D-SEP6-05) |

Open questions for the architect: whether and how a composition may have effects after v1; what isolation to use, and at what cost; which host, second domain and controlled effect to qualify; whether the profile of schemas grows for the contracts of the Toolbox, of which 26 of 72 fit with an adapter; the format of the manifest, the allocation of namespaces and the syntax of the human format; whether and when to standardize a shared protocol. Resolve with the inventory rather than inventing a parallel runtime.

## 14. References

### SAWE project references

- [S1] SAWE, [README](https://github.com/A11yDevs/sawe/blob/main/README.md), [current architecture](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/current.md) and [stable public surface](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/public-surface.md).
- [S2] SAWE, [SEP-0001: 1.0.0 scope](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md).
- [S3] SAWE, [SEP-0002: extensibility](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md).
- [S4] SAWE, [SEP-0003: symbolic qualification](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0003-qualificacao-simbolica.md).
- [S5] SAWE, [SEP-0004: declarative transitions](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0004-transicoes-declarativas.md); [SEP index and rules](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/README.md).
- [S6] SAWE, [composition.py](https://github.com/A11yDevs/sawe/blob/main/src/sawe/composition.py), [cli.py](https://github.com/A11yDevs/sawe/blob/main/src/sawe/cli.py) and [F03 effect contracts](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/f03-expected-effect-contracts.md).

### Technical and scientific references

- [R1] POSIX Shell Command Language, [Pipelines](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html).
- [R2] Nushell, [Pipelines](https://www.nushell.sh/book/pipelines.html), [Custom Commands](https://www.nushell.sh/book/custom_commands.html); Microsoft, [PowerShell about_Pipelines](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_pipelines).
- [R3] Common Workflow Language, [v1.2.1 standards](https://www.commonwl.org/v1.2/) and [Workflow](https://www.commonwl.org/v1.2/Workflow).
- [R4] Model Context Protocol, [Tools, revision 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) and [revision changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog); [2025-11-25 tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) for historical comparison.
- [R5] OpenRPC, [Specification](https://spec.open-rpc.org/).
- [R6] Martin, D. et al. (2004). *OWL-S: Semantic Markup for Web Services*. W3C Member Submission, 22 November 2004. [Text](https://www.w3.org/submissions/OWL-S/). A member submission, not a W3C Recommendation.
- [R7] Sirin, E.; Parsia, B.; Wu, D.; Hendler, J.; Nau, D. (2004). *HTN planning for Web Service composition using SHOP2*. Journal of Web Semantics, 1(4), 377–396. [DOI 10.1016/j.websem.2004.06.005](https://doi.org/10.1016/j.websem.2004.06.005); [author PDF](https://www.cs.umd.edu/~nau/papers/sirin2004htn.pdf).
- [R8] Kuter, U.; Sirin, E.; Parsia, B.; Nau, D.; Hendler, J. (2005). *Information gathering during planning for Web Service composition*. Journal of Web Semantics, 3, 183–205. [DOI 10.1016/j.websem.2005.07.001](https://doi.org/10.1016/j.websem.2005.07.001).
- [R9] Schick, T. et al. (2023). *Toolformer: Language Models Can Teach Themselves to Use Tools*. [arXiv:2302.04761](https://arxiv.org/abs/2302.04761).
- [R10] Qin, Y. et al. (2023). *ToolLLM: Facilitating Large Language Models to Master 16000+ Real-world APIs*. [arXiv:2307.16789](https://arxiv.org/abs/2307.16789).
- [R11] Kim, S. et al. (2023). *An LLM Compiler for Parallel Function Calling*. [arXiv:2312.04511](https://arxiv.org/abs/2312.04511).
- [R12] [RFC 8259, JSON](https://www.rfc-editor.org/rfc/rfc8259); [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12/); [JSON Lines convention](https://jsonlines.org/) (not an IETF-standardized media type).
- [R13] Rundgren, A. et al. (2020). [RFC 8785, JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785).
- [R14] Bryan, P. et al. (2013). [RFC 6901, JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901).
- [R15] Miller, M. S.; Yee, K.-P.; Shapiro, J. (2003). *Capability Myths Demolished*. [Technical report](https://srl.cs.jhu.edu/pubs/SRL2003-02.pdf).
- [R16] Bytecode Alliance, WebAssembly Component Model, [WIT reference](https://component-model.bytecodealliance.org/design/wit.html) and [Component Model repository](https://github.com/WebAssembly/component-model).
- [R17] McDermott, D. et al. (1998). *PDDL — The Planning Domain Definition Language*. [AIPS-98 manual](https://ipc08.icaps-conference.org/deterministic/data/mcdermott-et-al-tr-1998.pdf).
- [R18] W3C Member Submission (2005), [Web Service Modeling Ontology (WSMO)](https://www.w3.org/submissions/WSMO/).
- [R19] Jimenez, C. E. et al. (2023). *SWE-bench: Can Language Models Resolve Real-World GitHub Issues?* [arXiv:2310.06770](https://arxiv.org/abs/2310.06770).
- [R20] IETF, [Submitting your Internet-Draft](https://authors.ietf.org/submitting-your-internet-draft).
- [R21] RFC Editor, [Independent Submissions](https://www.rfc-editor.org/authors/rfc-independent-submissions/).
- [R22] MCP, [Specification Enhancement Proposals](https://modelcontextprotocol.io/seps).

Core source references and the principal technical/scientific antecedents were consulted during preparation; supplementary bibliographic pointers warrant full-text review before a formal RFC or scientific publication. Examples throughout are proposed illustrative contracts, not currently supported commands.
