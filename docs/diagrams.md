# System diagrams

These diagrams describe the implementation in this repository. The optional Linux lab is shown as a separate measurement path; it is not part of Windows local runs.

## 1. System architecture

~~~mermaid
flowchart LR
    students[Student clients] -->|TCP| generator[Load generator]
    generator -->|IPv4 TCP, length-prefixed JSON| ingress

    subgraph server[Exam server process]
        ingress{Concurrency model}
        ingress -->|V1| threaded[V1 thread per connection]
        ingress -->|V3| asyncio[V3 asyncio event loop]
        threaded --> framing[Frame reader and protocol]
        asyncio --> framing
        framing --> limits[Admission limits and timeouts]
        limits --> session[Session service and exam clock]
        session --> storeq[Write queue with high-water admission check]
        storeq --> writer[Single SQLite writer]
        writer -->|WAL commit before ACK| db[(Run-specific SQLite database)]
        session --> metrics[Metrics and event logging]
        writer --> metrics
    end

    runner[Experiment runner] -->|starts and stops children| server
    runner -->|starts seeded groups| generator
    runner --> verifier[Database ACK verifier]
    runner --> workload[Workload completion and timer validator]
    verifier -->|verify.json| output[(Fresh run output directory)]
    workload -->|workload.json| output
    server -->|metrics.csv, events.log, summary.json| output
    generator -->|requests, connects, timers and ACK logs| output
    db --> output

    lab[Optional Linux lab: tc, ss, nstat, packet capture] -. supervised measurement only .-> generator
    lab -. isolated paths .-> server
~~~

**Figure 1.** The runner starts one server and one or more load-generator groups in an isolated output directory. The database verifier checks acknowledged SAVE/SUBMIT operations against stored state. The workload validator separately checks completion against the configured unique student IDs.

## 2. Application protocol sequence

~~~mermaid
sequenceDiagram
    autonumber
    participant C as Student client
    participant T as TCP framing
    participant S as Exam service
    participant Q as Store queue
    participant D as SQLite WAL

    C->>T: LOGIN(student_id, password)
    T->>S: complete LOGIN frame
    S->>Q: create or resume login session
    Q->>D: commit session
    D-->>Q: commit complete
    Q-->>S: durable result
    S-->>C: ACK(token, remaining_ms)

    opt paper is enabled
        C->>T: GET_PAPER(token)
        T->>S: complete request frame
        S-->>C: PAPER
    end

    loop while exam is active
        C->>T: SAVE(token, seq, qid, answer)
        T->>S: complete SAVE frame
        S->>Q: enqueue idempotent save
        Q->>D: write and commit
        D-->>Q: commit complete
        Q-->>S: durable result
        S-->>C: ACK(seq, remaining_ms)
    end

    opt connection is lost and client reconnects
        C->>T: RESUME(token)
        T->>S: complete RESUME frame
        S-->>C: ACK(saved qid-to-seq state)
        Note over C,S: Client resends only missing work using the same sequence IDs.
    end

    C->>T: SUBMIT(token, seq)
    T->>S: complete SUBMIT frame
    S->>Q: enqueue idempotent submit
    Q->>D: write and commit
    D-->>Q: commit complete
    Q-->>S: durable result
    S-->>C: ACK(seq, remaining_ms)
~~~

**Figure 2.** The ACK follows the configured durable commit for SAVE and SUBMIT. The server may sample the countdown while constructing the reply, before the write completes. The client bounds the sample using the attempt's send and receive timestamps. A retry uses stable sequence information so repeated delivery does not create duplicate stored answers.

## 3. Session state diagram

~~~mermaid
stateDiagram-v2
    [*] --> ConnectedUnauthenticated
    ConnectedUnauthenticated --> Authenticated: LOGIN accepted / token issued
    ConnectedUnauthenticated --> Closed: timeout, invalid frame, or peer close
    Authenticated --> Active: session usable
    Active --> Disconnected: transport lost
    Disconnected --> Resuming: reconnect with token
    Resuming --> Active: RESUME accepted / stored save map returned
    Resuming --> Closed: invalid or unavailable session
    Active --> Submitted: SUBMIT committed and acknowledged
    Submitted --> Disconnected: transport lost after submit
    Disconnected --> Resuming: reconnect with token
    Resuming --> Submitted: session already submitted
    Active --> Closed: timeout, protocol error, or peer close
    Submitted --> Closed: peer close or cleanup
    Closed --> [*]
~~~

**Figure 3.** The client and server share a token-backed session. A connection may close while the durable exam state remains in the database. Successful submission is terminal for further saves.


## Final completion evidence flow

~~~mermaid
flowchart LR
    H[Archived trials and immutable original classifications] --> C[Match effective settings and distinct seeds]
    F[Fresh Windows localhost trials] --> C
    C --> S[Per-cell repetition counts and Student-t intervals]
    F --> W[Workload validation]
    F --> D[Database ACK verification]
    W --> A[Rubric audit]
    D --> A
    S --> A
    L[Instructor lab captures and supervised E7] -. pending evidence .-> A
~~~

The 2,000-client shared-source profile adjusts the LOGIN budget only. It keeps durable commit, request limits, the load-generator timer check, and the two independent PASS requirements.
