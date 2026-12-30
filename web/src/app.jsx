import { origin as apiOrigin } from "./client";
import React, { useState, useRef, useEffect } from "react";
import { createRoot } from "react-dom/client";
import {
  BookOpen,
  MessageSquare,
  PanelLeft,
  Moon,
  Sun,
  Plus,
  Bookmark,
  LibraryBig,
  ArrowUp,
  ArrowUpRight,
  CalendarDays,
  GraduationCap,
  Building2,
  ClipboardCheck,
  FileText,
  Search,
  X,
  ChevronDown,
  SlidersHorizontal,
  Trash2,
  Landmark,
  ExternalLink,
  ShieldCheck,
  History,
  Inbox,
  ChevronRight,
  Menu,
  AlarmClock,
  Sparkles,
} from "lucide-react";
import Campus from "./Campus";
import { tokens, collectionQuery } from "./search";
import {
  connected,
  loadCatalog,
  eligible,
  requestAnswer,
  snapshot,
} from "./client";
const groups = ["All", "Exams", "Admissions", "Campus", "Events"];
const topics = [
  [CalendarDays, "When are the revised USAR B.Tech exams?", "Exams"],
  [GraduationCap, "When is the USBAS Ph.D. interview?", "Admissions"],
  [ClipboardCheck, "Where can I check my internal marks?", "Exams"],
  [Building2, "Which holidays are listed for 2027?", "Campus"],
];
const listings = {
  "Notices & circulars": "notices.php",
  "Exam notices": "exam_notices.php",
  "Date sheets": "exam_datesheet.php",
  Admissions: "adm2026/adm2026notices.php",
};
const pages = ["Ask UniQuery-RAG", "Notice board", "Saved notices"];
const date = (s) =>
  new Date(s + "T12:00:00Z").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
function persist(key, initial) {
  const [val, set] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem("campusrag1" + key)) ?? initial;
    } catch {
      return initial;
    }
  });
  useEffect(() => {
    try {
      localStorage.setItem("campusrag1" + key, JSON.stringify(val));
    } catch {}
  }, [key, val]);
  return [val, set];
}
function Logo() {
  return (
    <span className="logo">
      <GraduationCap size={26} strokeWidth={2} />
    </span>
  );
}
function Link({ href, children }) {
  return (
    <a target="_blank" rel="noopener noreferrer" href={href}>
      {children}
      <ArrowUpRight size={15} />
    </a>
  );
}
function App() {
  const [catalog, setCatalog] = useState(connected ? [] : snapshot);
  const [failed, setFailed] = useState(false);
  const [sync, setSync] = useState(null);
  const [prefs, setPrefs] = persist("filters", {});
  const [pending, setPending] = useState([]);
  const [preview, setPreview] = useState(false);
  const controller = useRef();
  const [updated, mark] = useState(false);
  const [page, setPage] = useState(0),
    [dark, setDark] = persist("theme", false),
    [saved, setSaved] = persist("saved", []),
    [chats, setChats] = useState([]),
    [active, choose] = useState(null),
    [drawer, toggle] = useState(false),
    [modal, show] = useState(null),
    [q, write] = useState(""),
    [cat, filter] = useState("All"),
    [query, search] = useState(""),
    [busy, loading] = useState(false);
  const body = useRef(),
    input = useRef(),
    dialog = useRef();
  const chat = chats.find((c) => c.id === active);
  async function refresh() {
    try {
      const next = await loadCatalog();
      if (connected)
        fetch(apiOrigin + "/health/ready", {
          signal: AbortSignal.timeout(8000),
        })
          .then((r) => (r.ok ? r.json() : null))
          .then(setSync)
          .catch(() => setSync(null));
      setFailed(false);
      setCatalog((old) => {
        if (
          old.length &&
          next.some(
            (d) => !old.some((x) => d.id === x.id && d.sha256 === x.sha256),
          )
        )
          mark(true);
        return next;
      });
    } catch {
      setFailed(true);
      setCatalog([]);
    }
  }
  useEffect(() => {
    if (!connected) return;
    refresh();
    const timer = setInterval(refresh, 60000);
    return () => clearInterval(timer);
  }, []);
  const fields = ["department", "course", "semester", "year"];
  const selectors = (
    <div className="selectors">
      {fields.map((k) => (
        <label key={k}>
          {prefs[k]
            ? (k === "semester" ? "Sem. " : "") + prefs[k]
            : {
                department: "Department",
                course: "Course",
                semester: "Semester",
                year: "Academic year",
              }[k]}
          <ChevronDown size={13} />
          <select
            aria-label={k}
            value={prefs[k] || ""}
            onChange={(e) => setPrefs({ ...prefs, [k]: e.target.value })}
          >
            <option value="">All</option>
            {[
              ...new Set(
                catalog
                  .flatMap((d) =>
                    k === "semester" ? d.semesters || [] : [d[k]],
                  )
                  .filter(Boolean),
              ),
            ]
              .sort()
              .map((x) => (
                <option key={x}>{x}</option>
              ))}
          </select>
        </label>
      ))}
      <button className="inline" onClick={() => setPrefs({})}>
        Reset
      </button>
    </div>
  );
  const boardTerms = tokens(query);
  const all = catalog.filter(
    (d) =>
      (page !== 2 || saved.includes(d.id)) &&
      (cat === "All" || cat === d.category) &&
      eligible(d, prefs) &&
      boardTerms.every(
        (t) =>
          Object.hasOwn(INDEX[d.id] || {}, t) ||
          tokens(
            [
              d.label,
              d.keywords,
              d.original,
              ...d.passages.map((p) => p.summary),
            ].join(" "),
          ).includes(t),
      ),
  );
  useEffect(() => {
    setPreview(false);
    if (modal) dialog.current?.showModal();
  }, [modal]);
  useEffect(() => {
    body.current.scrollTop = 0;
    if (chat && page === 0)
      body.current
        .querySelector(".talks>div:last-child")
        ?.scrollIntoView({ block: "start" });
  }, [page, active, chats]);
  function nav(i, id = null) {
    controller.current?.abort();
    loading(false);
    if (i === 1) mark(false);
    setPage(i);
    choose(id);
    filter("All");
    search("");
    write("");
    toggle(false);
    if (i === 0) setTimeout(() => input.current?.focus(), 30);
  }
  function bookmark(d) {
    const has = saved.includes(d.id);
    return (
      <button
        className={"icon " + (has ? "filled" : "")}
        aria-label={has ? "Remove bookmark" : "Save notice"}
        title={has ? "Remove bookmark" : "Save notice"}
        onClick={() =>
          setSaved(has ? saved.filter((x) => x !== d.id) : [...saved, d.id])
        }
      >
        <Bookmark size={18} fill={has ? "currentColor" : "none"} />
      </button>
    );
  }
  async function ask(question, unfiltered = false) {
    const category = unfiltered ? "All" : cat;
    const selection = unfiltered ? {} : prefs;
    const text = question.trim();
    if (!text || busy) return;
    const id = active || Date.now();
    write("");
    loading(true);
    const handle = new AbortController();
    controller.current = handle;
    setPending([]);
    const timer = setTimeout(
      () => handle.abort("timeout"),
      apiOrigin ? 115000 : 45000,
    );
    let data, error;
    try {
      data = await requestAnswer(
        {
          question: text,
          category,
          history: unfiltered
            ? []
            : (chat?.turns || [])
                .slice(-6)
                .filter((t) => t.results.length === 1)
                .map((t) => t.results[0].id),
          previous_id:
            !unfiltered && chat?.turns.at(-1)?.results?.length === 1
              ? chat.turns.at(-1).results[0].id
              : undefined,
          filters: selection,
        },
        handle.signal,
        (c) => setPending((old) => [...old, c]),
      );
    } catch (e) {
      if (handle.signal.aborted && handle.signal.reason !== "timeout") return;
      error = handle.signal.aborted
        ? "The server timed out. Please retry."
        : e.message;
    } finally {
      clearTimeout(timer);
    }
    if (controller.current !== handle) return;
    if (
      connected &&
      data?.sources?.some(
        (d) => !catalog.some((x) => x.id === d.id && x.sha256 === d.sha256),
      )
    )
      await refresh();
    if (controller.current !== handle) return;
    const turn = {
      direct: ["exam rows", "paper clarification"].includes(data?.mode)
        ? data.answer
        : null,
      response: data?.response || [],
      intro: data?.mode === "context clarification" ? data.answer : data?.intro,
      generated: data?.usage?.engine === "generated" ? data.answer : null,
      fallback: data?.usage?.fallback,
      text,
      results: data?.sources || [],
      claims: data?.claims,
      mode: data?.mode,
      cat: category,
      selection,
      error,
    };
    const current = { id, turns: [...(chat?.turns || []), turn] };
    setChats((old) =>
      [current, ...old.filter((c) => c.id !== id)].slice(0, 20),
    );
    choose(id);
    loading(false);
  }
  function card(d, expanded = false, claims, sheet = false) {
    return (
      <article key={d.id}>
        <div className="row">
          <span className={"tag " + d.category}>{d.category}</span>
          <small>
            Uploaded {date(d.uploaded)}
            {d.issued && d.issued !== d.uploaded
              ? " · Issued " + date(d.issued)
              : ""}
          </small>
          {bookmark(d)}
        </div>
        <button className="title" onClick={() => show(d)}>
          {sheet ? d.original : d.label}
          <ChevronRight size={17} />
        </button>
        {d.link_only && (
          <small>Official listing · Open the PDF for full details</small>
        )}
        {d.automatic && (
          <small>
            Auto-indexed {d.ocr ? "with OCR" : "from PDF"} · {d.indexed_pages}{" "}
            of {d.page_count} pages searchable. Check the original.
          </small>
        )}
        {expanded &&
          claims
            ?.filter((c) => c.fields)
            .map((c, i) => (
              <dl key={i} className="notice-row">
                {Object.entries(c.fields).map(([name, value]) => (
                  <div key={name}>
                    <dt>{name}</dt>
                    <dd>{value}</dd>
                  </div>
                ))}
                <a
                  className="ref"
                  href={c.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  [p. {c.page}]
                </a>
              </dl>
            ))}
        {expanded && claims?.some((c) => c.exam) && (
          <>
            <div
              className="papers"
              role="region"
              aria-label="Matching papers"
              tabIndex={0}
            >
              <table>
                <caption>
                  Matching papers · Check the complete PDF for changes and other
                  papers.
                </caption>
                <thead>
                  <tr>
                    {["Date", "Time", "Paper", "Programme", "Source"].map(
                      (h) => (
                        <th scope="col" key={h}>
                          {h}
                        </th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {claims
                    .filter((c) => c.exam)
                    .map(({ exam: e, page }, i) => (
                      <tr key={i}>
                        <td>
                          {date(e.date)}
                          {e.previous_date && (
                            <small className="revision">
                              Moved from {date(e.previous_date)}
                            </small>
                          )}
                        </td>
                        <td>{e.time}</td>
                        <td>
                          <strong>{e.code}</strong>
                          <br />
                          {e.subject}
                        </td>
                        <td>
                          {e.branch} · Sem {e.semester}
                          {e.batch && (
                            <>
                              <br />
                              Batch {e.batch}
                            </>
                          )}
                        </td>
                        <td>
                          <a
                            className="ref"
                            href={d.url + "#page=" + page}
                            target="_blank"
                            rel="noreferrer"
                          >
                            p. {page}
                          </a>
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </>
        )}
        {expanded &&
          (claims?.length
            ? claims
                .filter((c) => !c.exam && !c.fields)
                .map((c) => ({ page: c.page, summary: c.text }))
            : d.passages
          ).map((p, i) => (
            <p key={i}>
              {p.summary}{" "}
              <a
                className="ref"
                href={d.url + "#page=" + p.page}
                target="_blank"
                rel="noreferrer"
              >
                [p. {p.page}]
              </a>
            </p>
          ))}
        {!!d.deadlines?.length && (
          <small>Deadline in notice · {d.deadlines.map(date).join(", ")}</small>
        )}
        <div className="links">
          <Link href={d.url}>
            <FileText size={15} />
            Official PDF
          </Link>
          <button onClick={() => show(d)}>Source details</button>
        </div>
      </article>
    );
  }
  const composer = (
    <>
      {(apiOrigin || sync?.generation_configured) && (
        <small>
          Groq may process your question and relevant notice text. Avoid
          personal details.
        </small>
      )}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(q);
        }}
      >
        <textarea
          aria-label="Question"
          placeholder="Ask about exams, admissions, holidays..."
          maxLength={500}
          ref={input}
          rows={2}
          value={q}
          onChange={(e) => write(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              ask(q);
            }
          }}
        />
        <div className="row">
          <label>
            <SlidersHorizontal size={15} />
            {cat === "All" ? "All notices" : cat}
            <ChevronDown size={15} />
            <select
              aria-label="Notice category"
              value={cat}
              onChange={(e) => filter(e.target.value)}
            >
              {groups.map((g) => (
                <option key={g} value={g}>
                  {g === "All" ? "All notices" : g}
                </option>
              ))}
            </select>
          </label>
          <button
            className="send"
            disabled={!q.trim() || busy}
            aria-label="Send question"
          >
            <ArrowUp size={22} />
          </button>
        </div>
      </form>
      <details className="scope">
        <summary>
          Study filters{Object.values(prefs).some(Boolean) ? " · Active" : ""}
        </summary>
        {selectors}
      </details>
    </>
  );
  return (
    <div className={"app " + (dark ? "dark " : "") + (drawer ? "toggle" : "")}>
      {drawer && (
        <button
          className="scrim"
          aria-label="Close menu"
          onClick={() => toggle(false)}
        />
      )}
      <aside>
        <div className="brand">
          <Logo />
          UniQuery<span>-RAG</span>
        </div>
        <button className="new" onClick={() => nav(0)}>
          <Plus size={19} />
          New chat
        </button>
        <nav>
          {[MessageSquare, LibraryBig, Bookmark].map((I, i) => (
            <button
              key={i}
              className={page === i ? "current" : ""}
              onClick={() => nav(i)}
            >
              <I size={18} />
              {pages[i]}
              {i === 1 && updated && <b>New</b>}
              {i === 2 && saved.length > 0 && <b>{saved.length}</b>}
            </button>
          ))}
        </nav>
        <div className="recent">
          <div className="row">
            Recent chats
            {chats.length > 0 && (
              <button
                className="icon"
                aria-label="Clear chats"
                onClick={() => {
                  setChats([]);
                  choose(null);
                }}
              >
                <Trash2 size={15} />
              </button>
            )}
          </div>
          {chats.length ? (
            chats.map((c) => (
              <button key={c.id} className="past" onClick={() => nav(0, c.id)}>
                <MessageSquare size={15} />
                <span>{c.turns[0].text}</span>
              </button>
            ))
          ) : (
            <p>Your chats will appear here during this session.</p>
          )}
        </div>
        <button className="uni" onClick={() => show("sources")}>
          <span className="uniicon">
            <Landmark size={21} />
          </span>
          <div>
            <strong>GGSIPU</strong>
            <small>Guru Gobind Singh Indraprastha University</small>
          </div>
        </button>
      </aside>
      <main>
        <header>
          <button
            className="icon"
            aria-label="Toggle sidebar"
            onClick={() => toggle(!drawer)}
          >
            <PanelLeft size={20} />
          </button>
          <strong>{page ? pages[page] : "Notice assistant"}</strong>
          <button className="sources" onClick={() => show("sources")}>
            <BookOpen size={17} />
            Sources
          </button>
          <button
            className="icon"
            aria-label="Change theme"
            onClick={() => setDark(!dark)}
          >
            {dark ? <Sun size={20} /> : <Moon size={19} />}
          </button>
        </header>
        {failed && (
          <div className="fail" role="alert">
            The notice board couldn’t load.{" "}
            <button className="inline" onClick={refresh}>
              Retry
            </button>
          </div>
        )}
        <section ref={body}>
          {page === 0 && !chat ? (
            <div className="home content">
              <Campus />
              <h1>
                Ask about <span>GGSIPU</span>
              </h1>
              <p className="sub">
                Search {catalog.length} university notices{" "}
                {connected ? "from the past two months" : "in this snapshot"}.
                Ask about deadlines, campus services, events or exams.
              </p>
              {composer}
              <h3>Try asking</h3>
              <div className="ideas">
                {(cat === "All"
                  ? [
                      catalog.some((d) => d.id === "usar")
                        ? topics[0]
                        : [CalendarDays, "Show exam datesheets"],
                      [GraduationCap, "When are the Ph.D. interviews?"],
                      [
                        FileText,
                        connected
                          ? "Summarize admissions updates"
                          : "Show all notices",
                      ],
                      [ClipboardCheck, "List all deadlines"],
                    ]
                  : topics
                      .filter((t) => t[2] === cat)
                      .concat(
                        cat === "Events"
                          ? [[CalendarDays, "When is the Clarivate webinar?"]]
                          : cat === "Admissions"
                            ? [
                                [
                                  GraduationCap,
                                  "When are the Ph.D. interviews?",
                                ],
                              ]
                            : [],
                      )
                ).map(([I, s], i) => (
                  <button key={s} onClick={() => ask(s)}>
                    <i className={"tone" + i}>
                      <I size={19} />
                    </i>
                    <span>{s}</span>
                    <ArrowUpRight size={16} />
                  </button>
                ))}
              </div>
            </div>
          ) : page === 0 ? (
            <div className="content talks">
              {chat.turns.map(
                (
                  {
                    text,
                    results,
                    cat,
                    claims,
                    error,
                    mode,
                    generated,
                    response,
                    intro,
                    direct,
                    selection,
                    fallback,
                  },
                  i,
                ) => (
                  <div key={i}>
                    <div className="bubble">
                      {text}
                      {cat !== "All" && <small>{cat}</small>}
                    </div>
                    <div className="answer">
                      <Logo />
                      <strong>
                        {error
                          ? "Couldn’t verify the answer"
                          : results.length
                            ? direct
                              ? mode === "paper clarification"
                                ? "Check the official notices"
                                : "Exam schedule"
                              : generated
                                ? "AI answer"
                                : "From the notices"
                            : collectionQuery(text) === "datesheets"
                              ? "No matching date sheet"
                              : "No verified match"}
                      </strong>
                    </div>
                    {collectionQuery(text) === "datesheets" &&
                      !error &&
                      !direct && (
                        <div className="sheet-help">
                          {results.length === 0 && (
                            <p>
                              No date sheet matched{" "}
                              {Object.values(selection || {})
                                .filter(Boolean)
                                .join(" · ") ||
                                (cat !== "All" ? cat : "this request")}{" "}
                              {connected
                                ? "in the past two months"
                                : "in this snapshot"}
                              .{" "}
                            </p>
                          )}
                          {results.length > 0 && !intro && (
                            <p>
                              Check your programme, semester and any later
                              revisions before using a schedule.
                            </p>
                          )}
                          {(Object.values(selection || {}).some(Boolean) ||
                            cat !== "All") && (
                            <button
                              className="inline"
                              disabled={busy}
                              onClick={() => ask(text, true)}
                            >
                              Retry without filters
                            </button>
                          )}{" "}
                          <Link href="https://www.ipu.ac.in/exam_datesheet.php">
                            GGSIPU date sheets
                          </Link>
                        </div>
                      )}
                    {results.length ? (
                      <>
                        {direct &&
                          results.every((d) =>
                            catalog.some(
                              (x) => x.id === d.id && x.sha256 === d.sha256,
                            ),
                          ) && (
                            <div className="direct-answer">
                              {claims.length > 1 && (
                                <small>
                                  {claims.length} matching entries. Check your
                                  programme and batch.
                                </small>
                              )}
                              {claims.length > 4 ? (
                                <p>
                                  See the complete list of matching dates and
                                  times below.
                                </p>
                              ) : (
                                <p className="generated">{direct}</p>
                              )}
                            </div>
                          )}
                        {(intro || response?.length > 0) &&
                          results.every((d) =>
                            catalog.some(
                              (x) => x.id === d.id && x.sha256 === d.sha256,
                            ),
                          ) && (
                            <div className="evidence-answer">
                              {intro && <p>{intro}</p>}
                              {response?.map(
                                ({ text: body, refs, label }, j) => (
                                  <p key={j}>
                                    {label && (
                                      <strong className="source-heading">
                                        {label}
                                      </strong>
                                    )}
                                    {body}{" "}
                                    {refs.map((n) => {
                                      const c = claims[n];
                                      if (!c) return null;
                                      const source = results.find(
                                        (d) => d.id === c.source_id,
                                      );
                                      if (!source) return null;
                                      return (
                                        <a
                                          key={n}
                                          className="ref"
                                          target="_blank"
                                          rel="noreferrer"
                                          title={source.original}
                                          href={source.url + "#page=" + c.page}
                                        >
                                          [
                                          {results.length > 1
                                            ? results.indexOf(source) +
                                              1 +
                                              " · "
                                            : ""}
                                          p. {c.page}]{" "}
                                        </a>
                                      );
                                    })}
                                  </p>
                                ),
                              )}
                            </div>
                          )}
                        {generated &&
                          !response?.length &&
                          results.every((d) =>
                            catalog.some(
                              (x) => x.id === d.id && x.sha256 === d.sha256,
                            ),
                          ) && <p className="generated">{generated}</p>}
                        {fallback && !response?.length && (
                          <p className="fallback">
                            {fallback === "insufficient_evidence"
                              ? "The source doesn’t confirm the requested detail."
                              : fallback === "model_unavailable"
                                ? "The AI service is unavailable."
                                : "I couldn’t verify the AI response."}{" "}
                            Showing the source text below.
                          </p>
                        )}
                        <small>
                          {results.length}{" "}
                          {results.length === 1 ? "source" : "sources"} ·{" "}
                          {direct
                            ? "Official timetable"
                            : mode || "Offline snapshot"}{" "}
                          · Check for later revisions before acting.
                        </small>
                        {results.map((d) =>
                          catalog.some(
                            (x) => x.id === d.id && x.sha256 === d.sha256,
                          ) ? (
                            card(
                              d,
                              mode !== "paper clarification" &&
                                (!response?.length ||
                                  mode === "datesheets" ||
                                  claims.some((c) => c.fields || c.exam) ||
                                  d.category === "Exams" ||
                                  (claims.length > response.length &&
                                    results.length === 1)) &&
                                (mode !== "datesheets" ||
                                  claims.some(
                                    (c) => c.exam && c.source_id === d.id,
                                  )),
                              claims?.filter((c) => c.source_id === d.id),
                              mode === "datesheets",
                            )
                          ) : (
                            <p key={d.id}>
                              This revision is no longer available in the
                              collection.
                            </p>
                          ),
                        )}
                      </>
                    ) : direct ? (
                      <p>{direct}</p>
                    ) : !error &&
                      collectionQuery(text) === "datesheets" ? null : (
                      <p>
                        {error ||
                          intro ||
                          "I couldn’t verify that from the available notices. Try a programme, event, or keyword."}{" "}
                        Check the{" "}
                        <button
                          className="inline"
                          onClick={() => show("sources")}
                        >
                          official listings
                        </button>
                        .
                      </p>
                    )}
                  </div>
                ),
              )}
            </div>
          ) : (
            <div className="content board">
              <h2>{pages[page]}</h2>
              <p>
                {page === 1
                  ? "Browse notices by upload date. Filters are saved on this device."
                  : "Bookmarks are stored in this browser."}
              </p>
              <div className="find">
                <Search size={19} />
                <input
                  placeholder="Search by keyword or paper code"
                  aria-label="Search notices"
                  value={query}
                  onChange={(e) => search(e.target.value)}
                />
                {query && (
                  <button onClick={() => search("")}>
                    <X size={18} />
                  </button>
                )}
              </div>
              <div className="tabs">
                {groups.map((g) => (
                  <button
                    key={g}
                    className={g === cat ? "current" : ""}
                    onClick={() => filter(g)}
                  >
                    {g}
                  </button>
                ))}
              </div>
              {selectors}
              {all.length ? (
                all.map((d) => card(d))
              ) : (
                <div className="empty">
                  <Inbox />
                  <p>
                    {page === 2 && !saved.length
                      ? "Save a notice using its bookmark icon."
                      : "No matching notices. Try a different filter."}
                  </p>
                  <button className="inline" onClick={() => nav(1)}>
                    See all notices
                  </button>
                </div>
              )}
            </div>
          )}
        </section>
        {busy && (
          <div className="content streaming" role="status">
            {pending.length
              ? pending.map((p, i) => (
                  <p key={i}>
                    {p.text} <Link href={p.url}>p. {p.page}</Link>
                  </p>
                ))
              : "Searching notices…"}
          </div>
        )}
        {page === 0 && chat && <div className="content bottom">{composer}</div>}
        <footer>
          <ShieldCheck size={15} />
          <button onClick={() => show("sources")}>
            {catalog.length} notices ·{" "}
            {connected
              ? sync?.collection?.at
                ? sync.collection.value?.errors
                  ? "Sync needs attention"
                  : "Checked " +
                    new Date(sync.collection.at).toLocaleString("en-IN", {
                      timeZone: "Asia/Kolkata",
                      day: "numeric",
                      month: "short",
                      hour: "2-digit",
                      minute: "2-digit",
                    }) +
                    " IST"
                : "Server collection"
              : "Offline snapshot"}
          </button>
          <span>Independent project. Verify updates with GGSIPU.</span>
        </footer>
      </main>
      {modal && (
        <dialog
          ref={dialog}
          onClose={() => show(null)}
          onClick={(e) => {
            if (e.target === dialog.current) show(null);
          }}
        >
          <div className="details">
            <div className="row">
              <h2>
                {modal === "sources" ? "Official sources" : "Source details"}
              </h2>
              <button
                className="icon"
                aria-label="Close"
                onClick={() => show(null)}
              >
                <X size={20} />
              </button>
            </div>
            {modal === "sources" ? (
              <>
                <p>
                  This independent student project searches {catalog.length}{" "}
                  notices from Guru Gobind Singh Indraprastha University.{" "}
                  {connected
                    ? "Notices expire two months after upload. Listings without verified text open the official PDF."
                    : "This standalone snapshot covers uploads from 9–25 December 2026."}
                </p>
                {connected && sync && (
                  <p>
                    {sync.link_only_count || 0} notices have links only. The
                    remaining notices include searchable excerpts.{" "}
                    {sync.collection?.at
                      ? "Last collection attempt on " +
                        new Date(sync.collection.at).toLocaleString("en-IN", {
                          timeZone: "Asia/Kolkata",
                        }) +
                        " IST."
                      : "No completed collection run recorded."}{" "}
                    {sync.collection?.value?.errors
                      ? "Some sources could not be checked."
                      : ""}
                  </p>
                )}
                <p>
                  Answers can cover only part of a notice. Confirm current
                  details against the cited page before acting.
                </p>
                {Object.entries(listings).map(([k, v]) => (
                  <Link key={v} href={"https://www.ipu.ac.in/" + v}>
                    {k}
                  </Link>
                ))}
                <Link href="https://www.ipu.ac.in/disclaimer.php">
                  University disclaimer
                </Link>
              </>
            ) : (
              <>
                <h4>{modal.original}</h4>
                <small>
                  Uploaded {date(modal.uploaded)} ·{" "}
                  {modal.issued
                    ? "Issued " + date(modal.issued)
                    : "Issue date unverified"}
                </small>
                {modal.passages.map((p, i) => (
                  <p key={i}>
                    {p.summary}{" "}
                    <Link href={modal.url + "#page=" + p.page}>
                      Page {p.page}
                    </Link>
                  </p>
                ))}
                <button className="inline" onClick={() => setPreview(!preview)}>
                  {preview ? "Hide PDF" : "Preview official PDF"}
                </button>
                {preview && (
                  <iframe
                    title="Official PDF preview"
                    referrerPolicy="no-referrer"
                    src={modal.url}
                  />
                )}
                <Link href={modal.url}>Open original PDF</Link>
                <Link href={modal.listings[0]}>University listing</Link>
              </>
            )}
          </div>
        </dialog>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")).render(<App />);
