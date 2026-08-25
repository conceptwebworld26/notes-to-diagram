# Mermaid Syntax Reference

Compact per-type syntax plus the escaping rules that break diagrams silently. Read the section for the type you're writing.

- [Universal rules](#universal-rules)
- [classDiagram](#classdiagram)
- [sequenceDiagram](#sequencediagram)
- [flowchart](#flowchart)
- [erDiagram](#erdiagram)
- [C4](#c4)
- [stateDiagram-v2](#statediagram-v2)
- [gitGraph](#gitgraph)
- [gantt](#gantt)
- [pie / xychart-beta](#pie--xychart-beta)
- [Escaping and pitfalls](#escaping-and-pitfalls)
- [Theming](#theming)

---

## Universal rules

- First non-frontmatter line declares the type: `flowchart TD`, `sequenceDiagram`, `erDiagram`…
- `%%` starts a comment line. Avoid `{}` inside comments — it can break parsing.
- Indentation is cosmetic but keeps diagrams readable.
- Misspelled keywords fail loudly; misspelled *node ids* fail silently by creating a new node.
- Optional frontmatter block (title, theme, layout) goes above the type line, fenced by `---`.

---

## classDiagram

```mermaid
classDiagram
    class Order {
        +int id
        +decimal total
        -string internalRef
        +place() bool
        +cancel()
    }
    Customer "1" --> "*" Order : places
    Order *-- OrderLine
    Order o-- Coupon
    PremiumCustomer --|> Customer
    Order ..> PricingService : uses
    <<interface>> Payable
    class Order:::highlight
```

Relationships (left-to-right reading):

| Syntax | Meaning |
|---|---|
| `<|--` | Inheritance (child on left points to parent) |
| `*--` | Composition — child dies with parent |
| `o--` | Aggregation — child survives parent |
| `-->` | Association, directed |
| `--` | Association, undirected |
| `..>` | Dependency |
| `..|>` | Realization / implements |

- Visibility: `+` public, `-` private, `#` protected, `~` package.
- Multiplicity goes in quotes on each end: `Customer "1" --> "0..*" Order`.
- Return types follow the method: `+getTotal() decimal`.
- Annotations: `<<interface>>`, `<<abstract>>`, `<<enumeration>>`, `<<service>>`.
- Generics use `~`: `class Repo~Order~`.

---

## sequenceDiagram

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant API as API Gateway
    participant DB as Database

    User->>API: POST /orders
    activate API
    API->>DB: INSERT order
    DB-->>API: order id
    deactivate API
    API-)Queue: publish OrderCreated
    Note right of API: idempotency key required

    alt Payment accepted
        API-->>User: 201 Created
    else Declined
        API-->>User: 402 Payment Required
    end

    loop Every 30s until settled
        Worker->>PSP: poll status
    end
```

Arrows:

| Syntax | Meaning |
|---|---|
| `->>` | Solid line, filled head — request |
| `-->>` | Dashed line, filled head — response |
| `->` / `-->` | Solid / dashed, no arrowhead |
| `-)` | Async (open head) |
| `-x` | Message lost / error |

- Blocks: `alt`/`else`, `opt`, `loop`, `par`/`and`, `critical`/`option`, `break`, all closed with `end`.
- `activate X` / `deactivate X`, or shorthand `->>+` and `-->>-`.
- `Note left of X:` / `Note right of X:` / `Note over X,Y:`.
- `box Grey Backend … end` groups participants into a labelled band.
- `autonumber` numbers messages — helpful when notes had numbered steps.

---

## flowchart

```mermaid
flowchart TD
    Start([Start]) --> Input[/User input/]
    Input --> Check{Valid?}
    Check -->|Yes| Save[(Write to DB)]
    Check -->|No| Err[Show error]
    Err -.retry.-> Input
    Save ==> Done([Done])

    subgraph Backend
        Save
    end
```

Directions: `TD`/`TB` top-down, `BT`, `LR`, `RL`.

Node shapes:

| Syntax | Shape / use |
|---|---|
| `A[Text]` | Rectangle — process |
| `A(Text)` | Rounded |
| `A([Text])` | Stadium — start/end |
| `A[[Text]]` | Subroutine |
| `A[(Text)]` | Cylinder — datastore |
| `A((Text))` | Circle |
| `A{Text}` | Rhombus — decision |
| `A{{Text}}` | Hexagon |
| `A[/Text/]` | Parallelogram — I/O |
| `A[/Text\]` | Trapezoid |

Edges: `-->` arrow, `---` open, `-.->` dotted, `==>` thick, `-->|label|` or `-- label -->`, `~~~` invisible (layout hint). Chain with `A --> B --> C`; branch with `A --> B & C`.

- `subgraph Name … end` groups nodes; give it an id (`subgraph api[API Layer]`) to link to it.
- Styling: `style A fill:#f96,stroke:#333`, or `classDef warn fill:#fee` + `class A,B warn`, or inline `A:::warn`.
- `click A "https://…" "tooltip"` makes a node a link.

---

## erDiagram

```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--|{ LINE_ITEM : contains
    PRODUCT }o--o{ CATEGORY : "belongs to"

    CUSTOMER {
        int id PK
        string email UK "login identifier"
        string name
    }
    ORDER {
        int id PK
        int customer_id FK
        decimal total
    }
```

Cardinality — left symbol then right, `--` solid (identifying) or `..` dashed (non-identifying):

| Left | Right | Meaning |
|---|---|---|
| `|o` | `o|` | Zero or one |
| `||` | `||` | Exactly one |
| `}o` | `o{` | Zero or more |
| `}|` | `|{` | One or more |

- Attribute line: `type name KEY "comment"`. Keys: `PK`, `FK`, `UK`; combine with commas (`PK, FK`).
- The relationship label is required — use a verb reading left to right.
- Multi-word labels need quotes.

---

## C4

```mermaid
C4Context
    title System Context - Storefront

    Person(cust, "Customer", "Buys things")
    Person_Ext(admin, "Ops Admin", "Third-party support")
    System(shop, "Storefront", "Sells products online")
    System_Ext(psp, "Stripe", "Payments")

    Rel(cust, shop, "Places orders", "HTTPS")
    Rel(shop, psp, "Charges cards", "HTTPS/JSON")
    UpdateLayoutConfig($c4ShapeInRow="3", $c4BoundaryInRow="2")
```

- Types: `C4Context`, `C4Container`, `C4Component`, `C4Dynamic`, `C4Deployment`.
- Elements: `Person`, `Person_Ext`, `System`, `System_Ext`, `SystemDb`, `SystemQueue`, `Container`, `ContainerDb`, `ContainerQueue`, `Component`.
- Boundaries: `System_Boundary(alias, "label") { … }`, `Enterprise_Boundary`, `Container_Boundary`.
- Relations: `Rel`, plus directional `Rel_U`/`Rel_D`/`Rel_L`/`Rel_R` and `BiRel` for layout control.
- Signature: `Container(alias, "Label", "Technology", "Description")` — the third argument is tech, don't skip it at container level.
- C4 support is experimental; keep to these constructs and lay out with `UpdateLayoutConfig` rather than styling.

---

## stateDiagram-v2

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Running : start
    Running --> Paused : pause
    Paused --> Running : resume
    Running --> [*] : finish

    state Running {
        [*] --> Fetching
        Fetching --> Processing : data ready
    }

    state fork_state <<fork>>
    note right of Idle : waits for input
```

- `[*]` is both start and end, depending on arrow direction.
- Composite states: `state Name { … }`.
- Choice/fork/join: `state c <<choice>>`, `<<fork>>`, `<<join>>`.
- Concurrency inside a composite: separate regions with `--`.
- Alias a long label: `state "Waiting for approval" as Waiting`.
- `direction LR` changes flow direction.

---

## gitGraph

```mermaid
gitGraph
    commit id: "init"
    branch develop
    checkout develop
    commit
    branch feature/login
    commit id: "add form"
    checkout develop
    merge feature/login
    checkout main
    merge develop tag: "v1.0"
    cherry-pick id: "add form"
```

- Commands: `commit`, `branch <name>`, `checkout <name>` (or `switch`), `merge <name>`, `cherry-pick id:"…"`.
- `commit id: "x" tag: "v1" type: HIGHLIGHT` — types are `NORMAL`, `REVERSE`, `HIGHLIGHT`.
- `branch` also switches to the new branch.
- You must `checkout` the *destination* branch before `merge <source>`.
- Options block for orientation: ```gitGraph TB:``` or `LR:`.

---

## gantt

```mermaid
gantt
    title Roadmap
    dateFormat YYYY-MM-DD
    axisFormat %b %d
    excludes weekends

    section Discovery
    Research      :done, res, 2026-01-06, 10d
    Synthesis     :active, syn, after res, 5d
    section Build
    API           :crit, api, after syn, 3w
    Client        :cli, after syn, 4w
    Launch        :milestone, after cli, 0d
```

- Task line: `Label :tags, id, start, duration|end`. Tags (`done`, `active`, `crit`, `milestone`) and id are optional but id is required for `after` dependencies.
- Start can be a date or `after <id>` (multiple ids allowed: `after a b`).
- Durations: `d`, `w`, `h`, `m`.
- `excludes weekends` / `excludes 2026-01-26` skips non-working days.
- `tickInterval 1week` controls axis ticks.

---

## pie / xychart-beta

```mermaid
pie showData
    title Browser share
    "Chrome" : 62
    "Safari" : 20
    "Other" : 18
```

```mermaid
xychart-beta
    title "Monthly revenue"
    x-axis [Jan, Feb, Mar, Apr]
    y-axis "Revenue (k)" 0 --> 100
    bar [42, 55, 61, 78]
    line [40, 50, 60, 75]
```

- Pie labels must be quoted; values are numbers only (no `%` sign).
- `xychart-beta` supports `bar` and `line`, optionally both on one chart; `horizontal` after the type rotates it.
- Neither supports stacking, dual axes, or annotations — reach for a real charting tool if the notes need those.

---

## Escaping and pitfalls

- **Quotes for punctuation.** Any label with `(`, `)`, `,`, `:`, `#`, `;` should be quoted: `A["Order (paid)"]`.
- **Reserved words as node ids break flowcharts** — `end`, `graph`, `class`, `click`, `style`, `subgraph`, `default`, `call`, `o`, `x`. Capitalize or prefix them: `End1`, `nEnd`.
- **`o` or `x` immediately after an edge** turns into a circle/cross edge: `A---oB` is an edge type, not node `oB`. Add a space or capitalize.
- **HTML entities for awkward characters**: `#quot;`, `#35;`, or `<br/>` for line breaks inside labels.
- **Semicolons** end statements; a stray one mid-label truncates it.
- **Node id vs label** — `A[Login]` means id `A`, label `Login`. Reusing `A` later with different text renames the node; using a new id with the same text creates a duplicate.
- **Markdown strings**: `` A["`**bold** label`"] `` enables markdown and wrapping, useful for long labels.
- **Case matters** for ids everywhere.
- **Direction keyword** must be on the diagram's first line, not later.

## Theming

```
---
title: Order lifecycle
config:
  theme: base
  themeVariables:
    primaryColor: "#4f46e5"
  look: handDrawn
  layout: dagre
---
flowchart LR
    A --> B
```

Themes: `default`, `neutral`, `dark`, `forest`, `base` (the only one that honours `themeVariables`). `look: handDrawn` gives a sketch style; `layout: elk` handles dense graphs better where supported. Keep theming minimal unless asked — it's the first thing to break in an unfamiliar renderer.
