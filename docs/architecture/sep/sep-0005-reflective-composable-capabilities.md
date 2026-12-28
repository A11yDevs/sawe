# SEP-0005 — Reflective, typed and composable capability architecture

**Status:** Proposed (not ratified).\
**Date:** 2026-12-28.\
**Type:** Architecture and interoperability.\
**Horizon:** Incremental adoption after the relevant SEP-0004 foundations are qualified; no release number is reserved. This proposal does not block the existing operational pilots.\
**Language:** English canonical draft; Brazilian Portuguese companion: `sep-0005-reflective-composable-capabilities.pt-br.md`.\
**Related:** [SEP-0001](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md), [SEP-0002](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md), [SEP-0003](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0003-qualificacao-simbolica.md), [SEP-0004](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0004-transicoes-declarativas.md).

## 1. Abstract

SAWE (Symbolic Agentic Workflow Engine) should expose its public functionality through a uniform, versioned, self-describing capability interface shared by humans, language-model agents, symbolic planners and conventional software. A capability is a semantic operation with explicit contracts, admissibility conditions and effects, not merely a programming-language function or a shell command.

This SEP proposes a capability registry, reflection, typed JSON invocation, a composable command-line interface (CLI), a bounded declarative composition model and transport adapters, particularly MCP. A registered composition may itself become a capability. Existing symbolic engines remain authoritative within their own responsibilities. Planning, permission, human authorization, execution, observation and proof remain separate.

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
- Machine-readable reflection and human help generated from the same registry.
- Strict structured inputs, outputs and errors, versioning and explicit effect classification.
- Functional-first design: explicit inputs, immutable values, no hidden mutable working state, controlled side effects and reusable composition.
- Statically checkable composition where feasible, runtime validation always, and integration with existing symbolic planning and qualification.
- Incremental compatibility, independent domain extension and testable cross-project interoperability.

Non-goals: replacing Python, the journal, PDDL, CLIPS, Rego or the EFSM; promising exactly-once remote effects; developing a shell language, general-purpose evaluator, arbitrary plugin loader, distributed transaction coordinator or persistent methodology engine; mandating Docker, MCP, Java, Z3, an external planner or a network service in base installations; retroactively granting agents autonomy or claiming scientific novelty.

## 3. Concepts and semantic model

| Concept | Meaning in this SEP |
| --- | --- |
| Function | Computational mapping from inputs to a result; a pure function is deterministic and has no externally observable side effect for fixed input and implementation/configuration. |
| Capability | Named, versioned, framed semantic operation, with a contract for inputs, results, errors, effects and execution conditions. It may be implemented by a function, adapter, service or composition. |
| Adapter | Trusted binding of a capability to a concrete implementation/transport. It is not the semantic identity of the capability. |
| Action | Domain/planner representation of a candidate change with bindings, preconditions and expected effects. An action may reference a capability; not every capability is a planning action. |
| Purpose | Domain-defined intended objective and effect contract of an operation/attempt. |
| Grant | Authority derived from a trusted principal or human approval and scoped to a specific permitted operation. Capability discovery or possession of a name is not a grant. |
| Composition | Validated dataflow/control structure connecting capability invocations. |
| Reflection | Inspection of registered, visible capability contracts and related metadata. |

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
| `sawe` | Generic registry, descriptor/contract validation, invocation protocol, bounded composition infrastructure and existing journal/safety invariants. No GitHub, Orca or document semantics. |
| Domain packages (e.g. `sawe_dev`) | Semantic types, public capability definitions, purposes, mappings to planning actions, domain evidence rules. |
| Integration packages (e.g. `sawe_orca`) | Trusted implementations/adapters, origin and identity of observations, host mediation, transport adapters and effect-specific receipts. |
| Host composition | Explicit registration of trusted, installed providers; selected profile, observed identity, policy and authority context. |
| Qualification | Independent tables, models, tests, conformance fixtures; no authority to invoke effects. |

Follow the SEP-0002 distinction between installed packages, presets, profiles and grants. No user-provided descriptor may import Python modules, load arbitrary CLIPS/Rego code, name a shell executable or dynamically add authority. A profile selects and restricts; it may not override a capability's mandatory effect class or core guards.

## 5. Capability registry and contracts

### 5.1 Identity and version

Proposed identifier syntax (ASCII, case-sensitive): `namespace.subnamespace.name@N`, where each segment is `[a-z][a-z0-9-]*`, there are at least two segments, and `N` is a positive integer without leading zeros. The protocol version is separate from the capability version. Examples: `reflect.list@1`, `planning.solve@1`, `dev.review.publish@2`.

Names describe semantics, not vendors. Exact versions are mandatory for programmatic invocation; no implicit "latest", alias or incompatible upgrade. A version cannot change its observable meaning, mandatory fields, effects or safety boundary incompatibly. Changes requiring new semantics get a new version; compatible implementation changes remain traceable by implementation/configuration digest. Existing SAWE IDs such as planning catalog/purpose IDs are not automatically CLI capabilities; inventory, explicit mapping and compatibility review must precede migration.

**The new ID is an address, not a new identity.** Current names such as `publish_review` follow `[a-z][a-z0-9_]*` and are not valid IDs here, nor the reverse. The name takes part in the `operation_key` of the journal and is matched exactly by a grant. Therefore `operation_key`, journal records and grants keep the current name of the domain, and the registry holds a checked one-to-one map from the base ID (the ID without its version) of each capability that a domain already declares to that name. The same work asked through either path finds the same record, including an `uncertain` one. A new version alone never changes the key: only the domain can declare that something is different work, by another name.

The registry is constructed from explicitly trusted installed providers. It rejects ambiguous IDs, conflicts, unresolved references and cycles in registered compositions. Reflection lists only what is served and visible; listed does not mean executable now. The implementation identity includes the relevant effective configuration and rule/model versions. Existing SAWE digests must not be silently redefined. For new portable digests specify canonical serialization and its number/Unicode restrictions (RFC 8785 is a candidate) [R13]. A digest establishes identity, not trust or correctness.

### 5.2 Contracts and semantic types

Each public capability MUST declare:

- Exact ID, descriptor/protocol version, concise purpose and human-readable description, examples and deprecation/replacement metadata where relevant.
- IDs and digests of the input and successful output types, whose schemas belong to the type registry and resolve locally; the JSON Schema dialect; standardized errors and outcome states.
- Effect class, determinism/cache/retry semantics, resource bounds and dependencies.
- If applicable: preconditions, expected effects, authorization requirements, evidence/receipt contract and domain bindings; descriptive metadata does not itself enforce them.
- Trusted implementation binding (native, subprocess, remote adapter or composition) and identity. Private details need not be exposed.

Prefer a supported, explicitly documented subset of JSON Schema 2020-12 [R12]; closed object contracts by default, strict validation, deterministic handling of numbers and no automatic string/number/boolean coercion. Reject duplicate keys, non-JSON numbers and untrusted remote schema retrieval. The validator must enforce the selected profile at runtime for the new public interface; this does not redefine the qualification-only or EFSM validation decisions of SEP-0003/0004. The proposed choice (D-SEP5-13) is a native validator, without a new runtime dependency, over a closed set of keywords: `type`, `properties`, `required`, `additionalProperties`, `items`, `enum`, `const` and the size and range limits. A schema with any other keyword is refused at registration. `jsonschema` stays in development and CI, as the oracle of parity, as in SEP-0004.

A type has one owner: its schema is registered once, under its ID, and a descriptor cites the ID and the digest, never a copy of the schema. A digest that does not match refuses the registration. Structure alone is not meaning. A Git commit ID and document-content hash may both be strings but are not interchangeable. Use nominal, versioned type IDs in the registry and validate concrete values against their schemas. For v1 composition, accept identical declared type IDs and digests or an explicitly registered compatibility/migration adapter. Do not attempt full general JSON Schema subtype inference. Explicit projections/bindings are checked and validated at every consuming edge.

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
  "typeDigests": {"text.value@1": "sha256:<digest of the type>"},
  "effects": {"class": "pure", "deterministic": true},
  "limits": {"maxInputBytes": 65536, "timeoutMs": 1000}
}
```

The deployed descriptor also binds an implementation version/identity, the schema dialect, and the type registry identities. The Unicode normalization implementation/version belongs to the effective configuration. Detailed descriptor schemas and canonicalization vectors are deliverables, not purported existing standards.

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

The first four are the minimum; the last three can initially be sections of `describe`. Listing is bounded, reproducible for a catalog snapshot and visibility context; cursors are not authorization tokens. Distinguish unknown, unavailable, not visible and not currently admissible without leaking protected catalog entries. Documentation from external sources is data, not instructions. A current contextual check can explain refusal but may not guarantee future admission.

## 6. CLI and wire protocol

### 6.1 Invocation

One grammar with exact version and a single structured payload:

```text
sawe [<context>] <capability-name>@<version> [--live [--confirm <digest>]] [--value] [<json-object>]
sawe [<context>] --jsonl
sawe [--help]

<context> = [--profile <name>] [--config-dir <dir>] [--state-dir <dir>] [--authorization <file>]
```

Here the placeholder before @ means the unversioned dotted name; `--value` is the restricted output mode defined below. The context, defined after the examples, is never part of the payload. A single invocation accepts one JSON object from an argument **or** stdin, never both; omitted argument reads exactly one object until EOF (interactive TTY without input gives usage, not an implicit mutation). JSON is the data format; JSONL is the framing of a stream of independent messages. JSONC is for trusted static definitions only, not the wire. No shell interpolation, executable selector or undeclared global operational options in a payload. Host/bootstrap configuration and authentication remain separate; the profile is chosen by the context, never by a payload.

```bash
sawe reflect.list@1 '{"namespace":"planning"}'
sawe reflect.describe@1 '{"capability":"workflow.context@1"}'
sawe reflect.validate@1 '{"capability":"text.normalize@1","input":{"text":"hello"}}'
sawe text.normalize@1 < payload.json
sawe --jsonl < requests.jsonl
sawe --profile NAME dev.review.publish@1 < review.json                              # observes
sawe --profile NAME --authorization grant.json dev.review.publish@1 --live < review.json  # executes
```

**Context of an invocation.** It is given outside the payload, by whoever starts the process, with the options that are already stable in 1.0.0:

- **Profile.** It selects the domain, and with it the capabilities, the policy and the runtime. Without one, only the capabilities that belong to no domain, such as reflection and pure ones, are listed and invocable; any other answers with a refusal that says a profile is needed.
- **Authorization and state.** `--authorization`, `--config-dir` and `--state-dir` keep their present meaning. Naming an authorization file is not proof of authority: it is checked as today.
- **Mode.** The default is to *observe*: a `sensitive` capability (§7.3) is evaluated and nothing is executed. `--live` asks for its execution, and is refused for any other class. A `local` one records when it is called, as its command does today, under the same mediation. Where the present contract requires confirmation, as in the guided step, `--confirm` with the digest of the proposal is also needed.
- **Batch.** The context holds for the whole stream and a record cannot change it. In v1 a batch neither records nor executes: `--jsonl` does not take `--live`, and a request for a `local` capability is refused.

SDK and other transports carry the same four things as arguments of the host, apart from the input.

These examples illustrate proposed names. Legacy commands and `--help` remain supported during migration. Shell completion and compact help can be generated from reflection. Prefer stdin for large or sensitive data; argv may be visible to process inspection. Credentials must not be embedded in payloads or logs.

### 6.2 Machine framing and errors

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

`path` is a JSON Pointer [R14] to the innermost value that exists; for a missing property it is the object that lacks it (here the root, `""`), and `property` names what is missing.

Outcomes are disjoint: `ok`, `observed`, `refused`, `unknown`, `error`, `pending`, `uncertain` (`observed` only for a `sensitive` capability that was not asked to execute; the last two only when it supports an operational lifecycle). `unknown` says that what is needed to answer is not known, and lists what is missing. It is neither a refusal nor a success, and it blocks whatever depends on it. `refused` carries `by`: `policy`, `authorization`, `state`, `role`, `guided-step` or `context`.

Proposed correspondence with the present answers, which C0 confirms against the fixtures:

| Present answer | Outcome |
| --- | --- |
| Answer of a query; `plan` with `plan_found`, `goal_satisfied` or `unsolvable_in_model`; `step` with `proposed` or `goal_satisfied` | `ok` |
| `check`, and `dispatch` without `--live`: `observed` | `observed`, with `allowed` |
| `denied` | `refused`, `by` `policy` or `authorization` |
| `step`: `refused` | `refused`, `by` `guided-step` |
| `step`: `blocked` | `unknown` when the plan was not reached or abstained; otherwise `refused`, `by` `guided-step` |
| `plan`: `abstain` or `search_limit` | `unknown` |
| State machine: `refused`; `unknown` | `refused`, `by` `state`; `unknown` |
| `submitted` | `pending`, with the operation |
| `error`; `plan` with `invalid_model` | `error`; `uncertain` when an effect may have begun |

The present codes in `reasons` are kept in the answer. The legacy commands keep their own `status` and exit codes.

An effectful result includes references to the durable operation, attempt, receipt and evidence when available; the existing operation state, effect realization, attribution and satisfaction remain separate. Stable diagnostic codes distinguish syntax/validation, version/type, unavailable provider, policy refusal, authorization missing, stale context, resource limits, implementation failure and ambiguous external effect.

Machine stdout contains only contract data; stderr carries redacted diagnostics. Single-call default returns the response envelope; a specific `--value` mode emits only a successful, validated result and nothing on failure (nonzero exit); restrict this raw mode to pure or observational capabilities. Define new-interface exit categories in the detailed contract without changing legacy exit codes. JSONL exits nonzero on any request or stream failure; per-record envelopes are authoritative, not the process status. No batch invocation is implicitly atomic, and timeout/cancellation does not imply the absence of an effect.

## 7. Functional composition

### 7.1 External pipelines and internal typed graphs

External Unix pipelines enable simple reuse; the bounded internal composer provides whole-graph validation and controlled execution.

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

**In v1 a composition has no effects.** `compose.check` and the registry refuse a graph with any leaf that records or mutates, directly or through a nested composition. The journal knows operations and attempts, not instances of a composition, so nothing could say what to do with the first leaf when the second ended `uncertain` and the graph is asked again. Composition with effects needs a decision of its own, with resumption, one mediation and one authorization per leaf, and the relation to the persistent workflow that SEP-0002 leaves for later. What this document says of effectful leaves in a graph is a condition on that decision.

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

| Class | Class in code (SEP-0004) | Example | Operational rule |
| --- | --- | --- | --- |
| Pure | `query` | `contract.validate@1`, frozen `planning.compile@1` | Referentially transparent for fixed implementation/configuration; cache only when determinism is established for the implementation and its effective inputs. |
| Observation | `query` | `workflow.context@1`, external status read | Does not intentionally mutate managed business state; freshness, identity, coverage and provenance matter. |
| Local registration | `local` | Work Unit/attempt registration; `sawe next`, which records what it reads | Journal mutation, revision checks and role policy; classify by actual effects. |
| Sensitive mutation | `sensitive` | dispatch, publish, close, recover, merge | Existing human authority, exact binding, receipt and reconciliation. |

The class of an action is code (D-SEP4-7), and it has one source: the descriptor shows what the code defines, and a descriptor that disagrees is refused at registration. Neither a profile nor a composition changes it. `--value` and the continue policy of the batch are only for `query`.

Some reads have operational side effects (logs, caches, SQLite bookkeeping); declare them and distinguish them from managed state mutations. A solver with variable timing, resource use or tie-breaking may not be deterministic. Idempotence, purity and statelessness are separate properties. No hidden mutable session state in capabilities: explicit state references or versioned snapshots cross boundaries; the journal remains the authority. Reuse processes only with tested isolation; cache keys include implementation/configuration identities and, for eligible observations, explicit freshness conditions.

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

## 9. Security, failure and audit

The invocation pipeline MUST: (1) resolve the exact registered capability, (2) parse/validate bounded input, (3) derive trusted identity/context and effect class, (4) check role, EFSM where applicable, policy, mandatory guards and precise human authorization, (5) reserve/check the relevant revision/generation at the existing transactional boundary, (6) execute the trusted adapter, (7) validate the result, and (8) persist/associate applicable receipts and reconcile evidence using the existing operation semantics. These layers are conceptual; do not duplicate domain logic or move authoritative checks earlier than the last point the runtime controls.

**The entry of a role stays apart (D-SEP4-8).** A role that coordinates asks through `sawe-role`, which becomes an adapter of the same executor and remains the restricted boundary:

- it offers and lists only the `query` and `local` capabilities that the profile gives to the role, and never a `sensitive` one;
- it accepts neither `--live`, `--confirm`, `--authorization`, another configuration or state, nor `--jsonl`, whose requests come by stdin where the text rules of a host do not see them;
- the public CLI declares no role: whoever calls it is not mediated as one, and a `role` in a payload is refused. The rules of the host keep opening `sawe-role` to the agent and closing the rest of `sawe`, including `--jsonl`.

This SEP does not amend D-SEP4-8.

Invariants:

- Default deny on unknown/unavailable authority, unsupported version, incomplete binding, stale state or failed mandatory validation. A pure functional path need not open a journal just to normalize immutable data.
- Caller-supplied role, identity, profile, snapshot, digest, grant ID, annotations or tool description are not proof of authority. Constrain a grant to the exact material capability/implementation/configuration, target, parameters, purpose and expiry under the existing authorization model; changes require re-evaluation or a fresh grant.
- SEP-0002 explicitly notes that the existing grant digests do not yet cover the material effective configuration. Before promoting a sensitive invocation through this interface, define and qualify that binding; do not assume it already exists. It is the entry condition of slice C3b, with a criterion of its own (RC-13). Each effectful leaf checks current authority even after successful preflight and confirmation. Preserve SEP-0003/0004 invariants (revision/generation, uncertainty, unique call, no unsafe repeat), including the remaining external race window.
- Validate outputs without declaring an ambiguous external mutation undone when validation fails. Timeout, cancellation, disconnect or malformed receipt after sending leads to uncertainty and reconciliation, not blind retry; only a proven not-started case can be retried under the applicable contract and authority.
- Record correlation, exact capability and contract digest, composition identity/step, effective configuration, input identity (redacted/minimized as required), policy/machine decision, attempt/call/receipt and evidence references for managed effects. Preserve historical contracts and avoid logging credentials, sensitive payloads or raw untrusted text.
- No arbitrary subprocess/shell commands, dynamic imports, path traversal, remote schema fetches, prompt injection through metadata or unverified/untrusted provider registration. Bound bytes, depth, execution time, graph size, parallelism, recursion and memory; isolate untrusted providers and symbolic engines according to deployment.
- The gateway mediates only calls passing through it. OS/container/host sandboxing, restricted credentials, network policy and direct-tool controls are complementary. A capability string or JSON Schema is not an enforcement sandbox. No claim of complete mediation of an unrestricted shell.

## 10. MCP, SDK, Toolbox and portability

Map the same semantics to MCP, without making MCP a dependency of the kernel. Target an explicitly pinned MCP revision (the 2026-07-28 tool specification is a reference point [R4]); qualify tool naming, metadata, pagination, protocol-version behavior and error mapping against that revision.

| Native interface | MCP mapping |
| --- | --- |
| Registry/reflection | `tools/list` and, where needed, explicit reflection tools/resources |
| ID + version | Collision-free legal tool name; reversible mapping table (e.g. `workflow.context.v1` where allowed) |
| Input contract | `inputSchema` and `tools/call.arguments` |
| Successful result | `outputSchema` and `structuredContent`, always an object by a rule of SAWE (the 2026-07-28 revision accepts any JSON value, earlier ones only an object); if projecting an envelope, its declared schema must match the projection |
| Refusal/error | Correct protocol vs tool failure classification, stable native error data |
| `pending`/`uncertain` | A complete tool result with the outcome and the reference of the operation, followed by its own observation capability; the tasks extension, outside the core protocol in 2026-07-28, is optional |
| Composition check/run | Optional explicitly exposed tools, still mediated per leaf |
| Catalog updates | Revision-supported discovery/invalidation mechanisms, not assumed session behavior |

A client receiving advertised metadata still needs contextual execution authorization. Do not assume all MCP revisions permit per-session catalog filtering or share change-notification semantics. In the 2026-07-28 revision the list must not vary per connection, but may vary by the authorization presented on each request: use that where requests are authenticated. Elsewhere, expose only a safe static subset per served endpoint and use authorized reflection/context checks for finer visibility. Do not put internal permissions or secrets in MCP metadata; client hints such as read-only annotations are not enforcement. CLI JSONL is not MCP JSON-RPC; implement transport translation, not protocol conflation.

SDKs and HTTP/subprocess bindings use the same canonical request semantics and dispatcher. Native Python remains available for private implementation. A persistent local subprocess is an optional optimization to reduce engine startup costs, not a required daemon. Remote calls need authenticated transport, audience/principal binding, bounded execution and uncertainty semantics; no default networking.

The Acessilia Toolbox already offers a related capability architecture; qualify compatibility against actual descriptors and routes before adopting any common syntax. Aim for shared identity/version, schema/type conventions, reflection, invocation/outcome and conformance vectors, not immediate shared code or a mandatory SAWE Toolbox microservice deployment. SAWE may use lightweight local/subprocess adapters for symbolic engines while Acessilia keeps its document-processing services. If a common protocol is viable, a narrow independent specification/SDK can be extracted after two real consumers demonstrate reuse.

## 11. Migration, qualification and acceptance

No breaking replacement of the 1.0.0 stable public surface. Existing commands retain grammar, behavior, JSON fields, exit codes and guards. They progressively become thin compatibility adapters to the same semantic executor. Commands with no clear mapping remain temporarily legacy, explicitly inventoried. A mutation must not gain a second enforcement path. Migrate in small parity-tested slices, remove duplicated decision code only after equivalence is established. Preserve journal formats and historical interpretation; any incompatible change needs a separate explicit decision, migration and rollback rehearsal.

| Slice | Deliverable and promotion evidence |
| --- | --- |
| C0 | Inventory real main/tag baseline: public commands/options, outputs, effect classes, capabilities, host/policy bindings, planning IDs and dependencies. Map, do not rename by guesswork. Record latency/size baseline. |
| C1 | Minimal registry and nominal types, strict schema validation, reflection list/describe/validate/help; pure fixtures and native CLI/SDK entry. |
| C2 | Sequential native composition, check/run, limits, error propagation, shell data mode; registered pure composite and second-domain fixture. |
| C3a | Wrap existing read/observation commands and then governed local registration, also through the entry of a role; legacy parity, replay and policy gates. |
| C3b | Entry condition: the binding between grant and material effective configuration (SEP-0002 §5) specified, implemented and qualified (RC-13). Then one sensitive operation in an authorized controlled test host, with reconciliation gates. No real work effects by default. |
| C4 | Only with an identified consumer. Generic MCP adapter against a pinned revision, schema/name/outcome mappings and cross-transport conformance; demonstrate no bypass. |
| C5 | Explicit symbolic catalog projections and plan-to-composition validation in shadow first; guided step remains human-confirmed and authorized. Extend operators only with actual consumers and qualification. |
| C6 | Cross-project prototype with Acessilia Toolbox or another independent provider, conformance suite and decision on protocol extraction. |

The SEP can be completed once the agreed mandatory scope (proposed C0–C3b) is evidenced, including a second domain and one registered nontrivial composition using two or more capabilities. C4–C6 are direction and separately promoted work, each by a concrete case; the maintainer must ratify or amend the cut. Do not delay the existing pilots on this initiative.

| ID | Proposed acceptance criterion |
| --- | --- |
| RC-01 | Every migrated public capability has exact version, input/output schemas, semantic type, examples, dependency/effect metadata; unknown/duplicate version and invalid providers fail explicitly. |
| RC-02 | A client with only bootstrap instructions can discover, validate and invoke a permitted unfamiliar capability; list/describe expose only authorized metadata. |
| RC-03 | Invalid JSON, duplicate keys, coercion attempts, overflow/size/depth violations and invalid outputs reject with stable typed diagnostics. No invalid request initiates an effect. |
| RC-04 | Type-compatible sequences execute; same-shape different semantic types, cycles, missing bindings, exhausted limits and unregistered references are detected; no arbitrary evaluation. |
| RC-05 | A registered composition is itself discoverable/invocable; nested effects/permissions cannot escalate. Failures/unknown block dependent stages; validate each leaf. |
| RC-06 | Legacy command fixtures and new interface are semantically equivalent, including refusal and uncertain cases, with no change to documented legacy CLI contracts. The same work asked through both finds the same operation in the journal. |
| RC-07 | Policy/EFSM/generation/authorization stale-race, missing-grant, ambiguous-send, replay, cancellation and concurrency tests preserve SEP-0003/0004 invariants. No predicted or merely returned result becomes proof. |
| RC-08 | A second domain adds descriptors/implementations without modifications to generic CLI/composer; architecture/import tests verify dependencies. |
| RC-09 | CLI and SDK conformance vectors yield equivalent decisions and results for the same frozen context, or an explicit transport limitation; no adapter bypass. The same vectors apply to MCP when C4 is promoted. |
| RC-10 | Independent expected-value tests, schema-negative fixtures, mutations and, where relevant, TLC model plus implementation transition/interleaving checks. Model limits/failures are inconclusive, never proof. |
| RC-11 | Measure cold/warm latency, CPU/memory, payload bytes, schema discovery size, startup costs and CI duration against baseline; agree budgets before implementation promotion. No claimed performance gain without evidence. |
| RC-12 | Rollback keeps the original journal/evidence meaning. Dry-run/observe default and human-controlled sensitive actions survive migration; any incompatible extension requires a ratified decision. |
| RC-13 | A grant given under one material effective configuration is refused under another, both exact and scoped, and existing grants have a stated migration. |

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

OWL-S + SHOP2 is the closest identified conceptual and scientific antecedent; Nushell is particularly close to the desired CLI experience and CWL to declarative workflows. WSMO is another relevant semantic-service tradition [R18]. The comparison is scoped, not a feature-by-feature conformance test or exhaustive literature review. In particular, other work may address authorization, effects or workflow recovery more deeply than this comparison. The possible contribution is integrating a lightweight, transport-independent reflective capability contract and bounded typed composition with a neuro-symbolic agent workflow that explicitly qualifies evidence, effects and authority. Originality and benefits remain hypotheses requiring systematic review and experiments.

### 12.1 Potential scientific evaluation and open specification

Compare matched agents on held-out tool contracts in software and document tasks:

1. Conventional CLI plus documentation.
2. Standard MCP tools with equivalent functionality.
3. Reflective typed interface without symbolic synthesis.
4. Same interface with symbolic planning/qualified evidence, optionally with composition ablations.

Hold model/version, tool functionality, budgets, permissions, tasks and environment constant where feasible. Distinguish interface effect from planner and catalog-retrieval effects. Count completed tasks with independent effect oracles, invalid calls, unauthorized attempts and actual violations, recovery after injected faults, discovery/schema and total tokens, wall time, cost and overhead. Include unfamiliar capabilities, version drift, ambiguous failures and limited context; report distributions, failure categories, repeated trials and uncertainty. SWE-bench tasks may provide a software setting but do not alone test discovery, security or attribution [R19]. No savings or superior accuracy are asserted before measurement.

An eventual open protocol (working name **Reflective Composable Capability Protocol**, RCCP; name collision check pending) could standardize discovery, identity/version, contract schema, input/output/error framing, semantic type compatibility, effect metadata, bounded composition and interoperability/security considerations. Keep SAWE-specific journal, motors, policy implementations and methodologies outside the protocol core. Start with project SEP, two independently implemented consumers/providers and portable conformance vectors; then discuss a reproducible draft publicly. An Internet-Draft can be submitted through IETF Datatracker; publication as an independent Informational or Experimental RFC is subject to editorial review and Internet-community relevance, not a standards endorsement [R20–R21]. Alternatively propose a scoped MCP SEP/extension if a demonstrable protocol gap remains [R22]. No RFC, external submission, project affiliation or adoption is implied by this draft.

## 13. Proposed decisions

All decisions below are **pending maintainer ratification**. They record architectural direction, not implementation progress. They come in two groups:

- **Proposed now:** direction, and what keeps earlier decisions valid. The merge of this SEP ratifies them and authorizes C0, which only inventories.
- **Proposed after C0:** they depend on the inventory and on a specification in `docs/specs/sep-0005/`. The merge does not ratify them.

| ID | Decision | Status |
| --- | --- | --- |
| D-SEP5-01 | Adopt a transport-independent, capability-first public invocation boundary; retain ordinary functions internally. | Proposed now |
| D-SEP5-02 | Exact versioned dotted IDs, strict JSON contracts plus nominal semantic types; JSONC only for trusted definitions. | Proposed after C0 |
| D-SEP5-03 | Reflection is mandatory and visibility-aware; help derives from the registry. | Proposed now |
| D-SEP5-04 | JSON single calls, framed JSONL batch mode, validated value pipes for non-mutating calls, structured errors. | Proposed after C0 |
| D-SEP5-05 | Start with bounded sequences and registered compositions, without effects in v1; promote later operators only upon use and qualification. | Proposed after C0 |
| D-SEP5-06 | Explicit effect classes, defined in code with one source, and per-leaf mediation; no new authorization, unsafe retry or journal authority. | Proposed after C0 |
| D-SEP5-07 | Preserve action → capability → purpose and engine responsibilities; projections are validated mappings, not automatic equivalence. | Proposed now |
| D-SEP5-08 | Legacy public surface remains compatible; migrations require parity and rollback. | Proposed now |
| D-SEP5-09 | Implement MCP as a thin adapter, pin its revision; no mandatory transport dependency or service deployment. | Proposed after C0 |
| D-SEP5-10 | Aim for a shared protocol with Acessilia Toolbox after compatibility inventory and second implementation; avoid premature extraction. | Proposed after C0 |
| D-SEP5-11 | C0–C3b are the completion cut; C4–C6 are separately promoted by a concrete case; no release/pilot blocking or Z3 requirement. | Proposed now |
| D-SEP5-12 | Scientific evaluation and possible open RFC/MCP proposal follow evidence and community review; no novelty claim now. | Proposed after C0 |
| D-SEP5-13 | Native runtime validator over a closed subset of JSON Schema, without a new dependency; `jsonschema` only in CI, as the oracle of parity. | Proposed after C0 |
| D-SEP5-14 | `operation_key`, journal and grants keep the current name of the domain; the new ID is a public address with a checked one-to-one map. | Proposed now |
| D-SEP5-15 | The entry of a role stays separate and restricted (D-SEP4-8), as an adapter of the same executor; the public CLI declares no role. | Proposed now |
| D-SEP5-16 | A sensitive operation passes through this interface only after the grant is bound to the material effective configuration (RC-13). | Proposed now |

Open questions for the architect: the table of existing capability/adapter/action identifiers and their base IDs; canonicalization and the limits of the schema subset; the projection of the configuration that a grant covers, and the final codes of the envelopes; whether and how a composition may have effects after v1; which host, second domain and controlled effect to qualify; baseline budgets and release order; whether and when to standardize a shared protocol. Resolve with the inventory rather than inventing a parallel runtime.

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
