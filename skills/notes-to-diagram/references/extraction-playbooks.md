# Extraction Playbooks

How to read rough notes into each diagram type. Jump to your type — you only need one section.

- [Class diagram](#class-diagram)
- [Sequence diagram](#sequence-diagram)
- [Flowchart](#flowchart)
- [ERD](#erd)
- [C4](#c4)
- [State diagram](#state-diagram)
- [Git graph](#git-graph)
- [Gantt](#gantt)
- [Pie / bar chart](#pie--bar-chart)

Each playbook has the same four parts: **required elements**, **signal phrases** that reveal them in messy prose, **defaults** for what notes always omit, and a **worked example** from raw bullets to finished syntax.

---

## Class diagram

### Required elements
Classes (nouns), their attributes and methods, and typed relationships between them.

### Signal phrases

| In the notes | Means |
|---|---|
| A noun that recurs and owns other things | A class |
| "has a", "contains", "consists of" | Composition `*--` or aggregation `o--` |
| "is a", "kind of", "extends", "subclass of" | Inheritance `<|--` |
| "uses", "calls", "references", "talks to" | Association `-->` |
| "each X can have many Y" | Multiplicity `"1" --> "*"` |
| A property with a type or example value | Attribute |
| A verb phrase in a bullet under a noun | Method |
| "internal", "private", "not exposed" | `-` visibility (default `+`) |

### Defaults
- Visibility defaults to `+` unless the notes say otherwise.
- Prefer composition `*--` when the child cannot exist without the parent (an `OrderLine` without an `Order` is meaningless); aggregation `o--` when it can.
- Untyped attributes: use the type the example value implies (`created 2024-01-05` → `datetime created`), and flag it as an assumption.
- If notes list behaviour without a home class, attach it to the class it acts on and flag it.

### Watch for
Notes routinely mix domain classes with infrastructure ("Redis cache", "S3 bucket"). Those are usually not domain classes — either drop them or, if the user wants architecture, say a C4 container diagram fits better.

### Worked example

Raw notes:
```
- streaming catalogue
- a title has a name, release year, can be played
- titles belong to genres, a title can be in more than one genre
- seasons only exist inside a title
- users write reviews on titles, review has rating + text
- genre page shows top titles
```

Inventory:
```
CLASSES:    Title(name, releaseYear, play()), Genre(name, getTopTitles()),
            Season, Review(rating, text), User
RELATIONS:  Title -- Genre (many-to-many, "more than one genre")
            Title *-- Season (composition, "only exist inside")
            Title *-- Review  (composition, review is about a title)
            User --> Review : creates
ASSUMED:    Review deleted with Title → composition, not stated
MISSING:    Season has no attributes in the notes
```

```mermaid
classDiagram
    Title "*" -- "*" Genre
    Title *-- Season
    Title *-- Review
    User --> Review : creates

    class Title {
        +string name
        +int releaseYear
        +play()
    }
    class Genre {
        +string name
        +getTopTitles()
    }
    class Review {
        +int rating
        +string text
    }
```

---

## Sequence diagram

### Required elements
Participants (at least two), and ordered messages between them.

### Signal phrases

| In the notes | Means |
|---|---|
| Named systems, services, actors | `participant` (people → `actor`) |
| "sends", "calls", "POSTs", "requests" | Sync message `->>` |
| "returns", "responds", "replies with" | Response `-->>` (dashed) |
| "fires", "publishes", "queues", "async" | Async `-)` |
| "if / when valid / otherwise" | `alt` / `else` block |
| "optionally", "only if" | `opt` block |
| "retry", "for each", "until" | `loop` block |
| "at the same time", "in parallel" | `par` block |
| "then", numbered steps, arrows in notes | Ordering |

### Defaults
- Order the messages as written; renumber only if the notes are explicitly out of order and say so.
- Every request should have a response, or an explicit note that it's fire-and-forget. A dangling request is usually a gap in the notes — list it.
- Use `activate`/`deactivate` (or `->>+` / `-->>-`) only when the notes discuss processing time or nesting; otherwise it's clutter.
- Error paths belong in `alt`/`else`, not as separate diagrams, unless there are more than three.

### Watch for
Notes describing *structure* ("the API layer sits above the DB") rather than an *exchange* aren't sequence material. If nothing in the notes is ordered, say so and offer a flowchart or C4 view.

### Worked example

Raw notes:
```
login flow
user submits email+pw to /login
api checks creds in db
db returns user row
if ok -> issue JWT, 200
if bad -> 401
(3 failed tries = lock account, ask security team)
```

Inventory:
```
PARTICIPANTS: User(actor), API, Database
MESSAGES:     User->API POST /login; API->DB query creds; DB-->API user row
BRANCH:       valid → 200 + JWT | invalid → 401
UNCLEAR:      account lockout — flagged "ask security team", not specified
```

```mermaid
sequenceDiagram
    actor User
    participant API
    participant Database

    User->>API: POST /login (email, password)
    API->>Database: Query credentials
    Database-->>API: Return user record
    alt Valid credentials
        API-->>User: 200 OK + JWT token
    else Invalid credentials
        API-->>User: 401 Unauthorized
    end
```
Gap to report: lockout after 3 failed attempts is marked unresolved in the notes and is not drawn.

---

## Flowchart

### Required elements
A start point, steps, at least one decision or ordering, and terminal outcomes.

### Signal phrases

| In the notes | Means | Shape |
|---|---|---|
| "user arrives", "trigger", "start" | Entry | `([Start])` stadium |
| An action or task | Process | `[Do thing]` rectangle |
| A question, "if", "check whether", "valid?" | Decision | `{Valid?}` rhombus |
| "yes / no / otherwise" under a question | Edge labels | `-->\|Yes\|` |
| "done", "reject", "error out" | Terminal | `([End])` |
| "store", "save to", "read from" | Data store | `[(Database)]` |
| Indented sub-bullets under a step | Grouping | `subgraph` |

### Defaults
- `flowchart TD` for decision-heavy processes, `LR` for pipelines and wide, shallow flows.
- Every decision needs at least two labelled outgoing edges. One unlabelled branch is the most common defect — if the notes only give the happy path, draw the other edge to an explicit end node and flag it.
- Loops ("try again", "back to step 2") route back to the earlier node; don't duplicate the node.
- IDs must be unique and reused exactly. `Login` and `login` are two different nodes.

### Watch for
Rough process notes often merge *what happens* with *who does it*. If ownership matters, use `subgraph` per actor (swimlanes) rather than dropping it.

### Worked example

Raw notes:
```
visitor hits site
if not logged in show login
enter creds -> validate
bad creds -> error msg, back to login
good -> dashboard
already logged in -> straight to dashboard
```

```mermaid
flowchart TD
    Start([User visits site]) --> Auth{Authenticated?}
    Auth -->|Yes| Dashboard[Show dashboard]
    Auth -->|No| Login[Show login page]
    Login --> Creds[Enter credentials]
    Creds --> Validate{Valid?}
    Validate -->|Yes| Dashboard
    Validate -->|No| Error[Show error]
    Error --> Login
```

---

## ERD

### Required elements
Entities (tables), attributes with types, keys, and relationships with cardinality.

### Signal phrases

| In the notes | Means |
|---|---|
| A plural noun / table name / sheet tab | Entity |
| "id", "unique", "primary key" | `PK` |
| "links to", "belongs to", "references" | `FK` + relationship |
| "each X has many Y" | `||--o{` |
| "at least one", "one or more" | `||--|{` |
| "optional", "may have", "nullable" | `o{` / `}o` on that side |
| "exactly one" | `||` |
| A spreadsheet header row | Attribute list |
| A spreadsheet column of repeated values | Likely FK to a lookup entity |

Cardinality notation, left-to-right: `|o` zero-or-one, `||` exactly-one, `}o` zero-or-many, `}|` one-or-many. Right side mirrors it (`o|`, `||`, `o{`, `|{`).

### Defaults
- Entity names in `UPPER_CASE`, attributes in `snake_case` — conventional and keeps the diagram scannable.
- A relationship label is a verb read left-to-right: `USER ||--o{ ORDER : places`.
- If cardinality isn't stated, infer from the domain, use the optional-many form `||--o{`, and flag it. Optional-many is the safest wrong guess.
- Many-to-many stated in notes should be resolved into a junction entity if the notes mention any attribute on the link (a date, a quantity, a role); otherwise draw it directly and note the option.
- Missing types: infer from example values, flag it.

### Worked example

Raw notes (a spreadsheet dump):
```
Orders tab: order_id, customer_email, total, placed_on
Customers tab: email (unique), name, signed_up
each order has 1+ line items: sku, qty, price
products: sku, title, price
```

```mermaid
erDiagram
    CUSTOMER ||--o{ ORDER : places
    ORDER ||--|{ LINE_ITEM : contains
    PRODUCT ||--o{ LINE_ITEM : appears_in

    CUSTOMER {
        string email PK
        string name
        datetime signed_up
    }
    ORDER {
        int order_id PK
        string customer_email FK
        decimal total
        datetime placed_on
    }
    LINE_ITEM {
        string sku FK
        int qty
        decimal price
    }
    PRODUCT {
        string sku PK
        string title
        decimal price
    }
```
Assumptions to report: `LINE_ITEM` has no key in the notes; `CUSTOMER.email` treated as PK because the notes mark it unique.

---

## C4

### Required elements
The level being drawn, plus the actors/systems/containers at that level and the labelled relationships between them.

Pick the level from the notes' granularity — don't mix levels in one diagram:
- **Context** (`C4Context`): people and whole systems, including third parties. No internals.
- **Container** (`C4Container`): apps, APIs, databases, queues inside one system, with tech noted.
- **Component** (`C4Component`): modules inside one container.
- **Code**: use a class diagram instead.

### Signal phrases

| In the notes | Means |
|---|---|
| A role or user type | `Person(alias, "Name", "description")` |
| The thing being built | `System(...)` — mark it as the focus |
| "Stripe", "SendGrid", "the legacy CRM" | `System_Ext(...)` |
| "React app", "Postgres", "worker" | `Container(alias, "Name", "Tech", "desc")` |
| A database or queue | `ContainerDb` / `ContainerQueue` |
| "sends", "reads from", "calls over HTTPS" | `Rel(from, to, "action", "protocol")` |
| "our stuff" vs "theirs" | `System_Boundary` / `Enterprise_Boundary` |

### Defaults
- Aliases short and code-safe; display names human.
- Always label the relationship with a verb *and*, at container level and below, the protocol/tech — an unlabelled C4 arrow carries almost no information.
- If the notes cover two levels, produce the level asked for and offer the other as a second diagram.
- Add `UpdateLayoutConfig($c4ShapeInRow="3")` when more than four elements sit in a row, or the diagram sprawls.

### Worked example

Raw notes:
```
customers use the web app
web app = next.js, talks to our api (go)
api reads/writes postgres
api calls stripe for payments
notification worker pulls from sqs, sends email via sendgrid
```

```mermaid
C4Container
    title Container view - Storefront

    Person(customer, "Customer", "Buys products")
    System_Boundary(sb, "Storefront") {
        Container(web, "Web App", "Next.js", "Storefront UI")
        Container(api, "API", "Go", "Business logic")
        ContainerDb(db, "Database", "PostgreSQL", "Orders and customers")
        ContainerQueue(queue, "Event Queue", "SQS", "Async jobs")
        Container(worker, "Notification Worker", "Go", "Sends transactional email")
    }
    System_Ext(stripe, "Stripe", "Payment processing")
    System_Ext(sendgrid, "SendGrid", "Email delivery")

    Rel(customer, web, "Browses and orders", "HTTPS")
    Rel(web, api, "Calls", "JSON/HTTPS")
    Rel(api, db, "Reads/writes", "SQL")
    Rel(api, stripe, "Charges cards", "HTTPS")
    Rel(api, queue, "Publishes events", "SQS")
    Rel(worker, queue, "Consumes events", "SQS")
    Rel(worker, sendgrid, "Sends email", "HTTPS")
```

---

## State diagram

### Required elements
One subject, its named states, the transitions between them, and the events that cause them.

### Signal phrases

| In the notes | Means |
|---|---|
| Adjectives/statuses of one thing: draft, pending, shipped | States |
| "moves to", "becomes", "then it's" | Transition `-->` |
| "when", "on", "after", "if" | Transition label (the trigger) |
| "starts as", "created as" | `[*] --> First` |
| "closed", "archived", "done" | `--> [*]` |
| "while X it can also be A or B" | Nested state or `--` concurrency |
| Statuses that only apply inside another | Composite state |

### Defaults
- `stateDiagram-v2` always.
- Label every transition with its trigger. An unlabelled transition tells the reader nothing about *why* the state changed.
- One subject per diagram. If the notes track both an order's status and a payment's status, draw two.
- Terminal states need `--> [*]` — notes usually forget to say a thing ever ends.

### Worked example

Raw notes:
```
order starts as draft
submit -> pending payment
payment ok -> paid, then we ship it
payment fails -> back to draft
can cancel any time before shipping
shipped -> delivered -> done
```

```mermaid
stateDiagram-v2
    [*] --> Draft
    Draft --> PendingPayment : submit
    PendingPayment --> Paid : payment succeeded
    PendingPayment --> Draft : payment failed
    Paid --> Shipped : dispatched
    Shipped --> Delivered : received by customer
    Delivered --> [*]

    Draft --> Cancelled : cancel
    PendingPayment --> Cancelled : cancel
    Paid --> Cancelled : cancel
    Cancelled --> [*]
```
Assumption to report: "cancel any time before shipping" expanded into three explicit transitions.

---

## Git graph

### Required elements
Branch names, the order of commits and branch points, and merge targets.

### Signal phrases

| In the notes | Means |
|---|---|
| "cut from", "branch off" | `branch name` (branches from current) |
| "commit", a ticket ID, a change description | `commit id: "..."` |
| "merged into", "PR to" | `checkout target` then `merge source` |
| "tagged", "released v1.2" | `commit tag: "v1.2"` |
| "hotfix" | Branch off `main`, merge back to `main` and `develop` |

### Defaults
- `main` is the implicit starting branch; start with at least one commit on it.
- `checkout` the target branch *before* `merge`. Merging into the wrong branch is the usual error here.
- Use `id:` labels when the notes name commits or tickets; skip them when the notes only describe branch strategy.
- Gitflow shorthand ("we use gitflow") expands to `main` + `develop` + feature/release/hotfix branches — draw it and note that you expanded a convention.

### Worked example

Raw notes:
```
gitflow-ish
develop off main
feature/checkout off develop, 2 commits, merged back
release branch cut from develop, tagged v1.0, merged to main
```

```mermaid
gitGraph
    commit id: "init"
    branch develop
    commit
    branch feature/checkout
    commit id: "cart api"
    commit id: "payment ui"
    checkout develop
    merge feature/checkout
    branch release/1.0
    commit id: "rc fixes"
    checkout main
    merge release/1.0 tag: "v1.0"
    checkout develop
    merge release/1.0
```

---

## Gantt

### Required elements
Tasks, durations or dates, and sequencing. Sections if the notes group work.

### Signal phrases

| In the notes | Means |
|---|---|
| Phase or workstream headings | `section` |
| "2 weeks", "5d", "through March" | Duration `2w` / `5d` |
| "starts after X", "once X is done" | `after taskId` |
| "starts Jan 6" | Explicit `2026-01-06` start |
| "done", "shipped" | `done` tag |
| "in progress", "underway" | `active` tag |
| "must not slip", "blocker" | `crit` tag |
| "at the same time as" | Same start date or same `after` anchor |

### Defaults
- `dateFormat YYYY-MM-DD` and an `axisFormat` suited to the span (`%b %d` for weeks, `%b %Y` for quarters).
- Give every task an id when anything depends on it — dependencies are id-based.
- Relative-only notes ("two weeks after kickoff") need one anchor date. If none exists, anchor to today, say so, and make it trivially editable (one date on the first task).
- Milestones (zero duration) use `milestone` — good for launches and gates the notes mention.

### Worked example

Raw notes:
```
kickoff jan 6, discovery 2 wks
design starts after discovery, 3 wks
build 6 wks after design, must not slip
QA 2 wks overlapping last week of build
launch milestone end of build+QA
```

```mermaid
gantt
    title Project timeline
    dateFormat YYYY-MM-DD
    axisFormat %b %d

    section Discovery
    Discovery       :disc, 2026-01-06, 2w
    section Design
    Design          :des, after disc, 3w
    section Delivery
    Build           :crit, build, after des, 6w
    QA              :qa, after des, 8w
    Launch          :milestone, after qa, 0d
```
Assumption to report: "QA overlapping last week of build" modelled as QA running alongside build; confirm the intended overlap.

---

## Pie / bar chart

### Required elements
Labelled categories and their numeric values.

### Signal phrases
- Percentages or a breakdown that sums to ~100 → `pie`.
- Independent magnitudes, counts, or a series over time → `xychart-beta` (bar or line).
- A spreadsheet with a label column and a number column → either; pick by whether the numbers are parts of a whole.

### Defaults
- Use the numbers as given; never rescale to make percentages total 100. If they total 97 or 104, chart them as-is and mention it.
- `showData` on pie charts prints the raw values alongside the labels — usually worth it.
- More than about eight slices is unreadable: chart the top categories and group the tail as "Other", saying what you grouped.
- Mermaid charts are deliberately simple. If the notes want axes with dual scales, stacking, or annotations, say so and offer a real chart instead.

### Worked example

```
traffic sources: organic 45%, paid 25, social 18, referral 12
```

```mermaid
pie showData
    title Traffic by source
    "Organic" : 45
    "Paid" : 25
    "Social" : 18
    "Referral" : 12
```

Bar form, when values aren't parts of a whole:

```mermaid
xychart-beta
    title "Signups per month"
    x-axis [Jan, Feb, Mar, Apr]
    y-axis "Signups" 0 --> 800
    bar [420, 510, 655, 730]
```
