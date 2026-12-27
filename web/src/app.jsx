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
import { docs, localResults, tokens } from "./search";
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
const pages = ["Ask CampusRAG", "Notice board", "Saved notices"];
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
  const all = docs.filter(
    (d) =>
      (page !== 2 || saved.includes(d.id)) &&
      (cat === "All" || cat === d.category) &&
      tokens(query).every((t) => Object.hasOwn(INDEX[d.id], t)),
  );
  useEffect(() => {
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
  async function ask(question) {
    const text = question.trim();
    if (!text || busy) return;
    const id = active || Date.now();
    write("");
    loading(true);
    let results;
    if (!["http:", "https:"].includes(location.protocol))
      results = localResults(text, cat, INDEX);
    else {
      try {
        const r = await fetch("/v1/ask", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ question: text, category: cat }),
          signal: AbortSignal.timeout(4000),
        });
        if (!r.ok) throw Error();
        results = (await r.json()).sources
          .map((x) => docs.find((d) => d.id === x.id && d.sha256 === x.sha256))
          .filter(Boolean);
      } catch {
        results = localResults(text, cat, INDEX);
      }
    }
    const turn = { text, results, cat };
    const current = { id, turns: [...(chat?.turns || []), turn] };
    setChats((old) =>
      [current, ...old.filter((c) => c.id !== id)].slice(0, 20),
    );
    choose(id);
    loading(false);
  }
  function card(d, expanded = false) {
    return (
      <article key={d.id}>
        <div className="row">
          <span className={"tag " + d.category}>{d.category}</span>
          <small>Uploaded {date(d.uploaded)}</small>
          {bookmark(d)}
        </div>
        <button className="title" onClick={() => show(d)}>
          {d.label}
          <ChevronRight size={17} />
        </button>
        {expanded &&
          d.passages.map((p, i) => (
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
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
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
          Campus<span>RAG</span>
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
        <section ref={body}>
          {page === 0 && !chat ? (
            <div className="home content">
              <Campus />
              <h1>
                Ask about <span>GGSIPU</span>
              </h1>
              <p className="sub">
                Find answers from university notices, with links to the original
                PDFs.
              </p>
              {composer}
              <h3>Try asking</h3>
              <div className="ideas">
                {topics
                  .filter((t) => cat === "All" || t[2] === cat)
                  .concat(
                    cat === "Events"
                      ? [
                          [
                            CalendarDays,
                            "When is the Clarivate webinar?",
                            "Events",
                          ],
                        ]
                      : [],
                  )
                  .map(([I, s], i) => (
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
              {chat.turns.map(({ text, results, cat }, i) => (
                <div key={i}>
                  <div className="bubble">
                    {text}
                    {cat !== "All" && <small>{cat}</small>}
                  </div>
                  <div className="answer">
                    <Logo />
                    <strong>
                      {results.length
                        ? "Related notice summaries"
                        : "No verified match"}
                    </strong>
                  </div>
                  {results.length ? (
                    <>
                      <small>
                        From the December 2026 snapshot. Check the scope and any
                        later revisions before acting.
                      </small>
                      {results.map((d) => card(d, true))}
                    </>
                  ) : (
                    <p>
                      I couldn’t verify this in the December 2026 snapshot. Live
                      updates are unavailable. Try a programme or paper code,
                      change the category, or check the{" "}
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
              ))}
            </div>
          ) : (
            <div className="content board">
              <h2>{pages[page]}</h2>
              <p>
                {page === 1
                  ? "Browse the December 2026 collection by upload date."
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
        {page === 0 && chat && <div className="content bottom">{composer}</div>}
        <footer>
          <ShieldCheck size={15} />
          <button onClick={() => show("sources")}>
            {docs.length} notices · Dec 2026 snapshot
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
                  This independent student project searches {docs.length}{" "}
                  selected PDFs from Guru Gobind Singh Indraprastha University.
                  The collection covers uploads from 9–24 December 2026. It does
                  not update automatically.
                </p>
                <p>
                  Each question is searched separately. Results are reviewed
                  summaries, and may cover only part of a notice. Confirm
                  current details with the university.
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
