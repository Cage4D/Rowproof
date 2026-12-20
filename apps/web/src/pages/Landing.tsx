import { useEffect, useRef, useState } from "react";
import { request, saveDraft, useTask, type Schema } from "../client";
import { Link, useNavigate } from "react-router-dom";
import { Arrow, Brand, appLinks } from "../components/Brand";
import { Icon } from "../components/Icon";
import Menu01Icon from "@hugeicons/core-free-icons/Menu01Icon";
import Cancel01Icon from "@hugeicons/core-free-icons/Cancel01Icon";
import SecurityCheckIcon from "@hugeicons/core-free-icons/SecurityCheckIcon";
import Layers01Icon from "@hugeicons/core-free-icons/Layers01Icon";
import ArrowLeftRightIcon from "@hugeicons/core-free-icons/ArrowLeftRightIcon";
import PlusSignIcon from "@hugeicons/core-free-icons/PlusSignIcon";
import { Glass, useMotion } from "../components/Glass";
import "./landing.css";
const copyrightYear = new Date().getFullYear();

const source = "https://github.com/Cage4D/Rowproof";
const chapters = [
  ["#examples", "Examples"],
  ["#how-it-works", "How it works"],
  ["#example", "Case study"],
  ["#start", "Get started"],
  ["#principles", "Method"],
  ["#questions", "Questions"],
];

function SiteLinks({ label }: { label: string }) {
  return (
    <nav className="site-links" aria-label={label}>
      <div>
        {chapters.map(([href, text]) => (
          <a key={href} href={href}>
            {text}
          </a>
        ))}
      </div>
      <div>
        {appLinks.map(([to, text]) => (
          <Link key={to} to={to}>
            {text}
          </Link>
        ))}
      </div>
    </nav>
  );
}

function Header() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);

  return (
    <header className="masthead">
      <Brand />
      <button
        className="menu-switch"
        aria-haspopup="dialog"
        aria-expanded={open}
        onClick={() => {
          dialog.current?.showModal();
          setOpen(true);
        }}
      >
        Menu <Icon icon={Menu01Icon} size={22} />
      </button>
      <dialog
        ref={dialog}
        aria-label="Navigation"
        onClose={() => setOpen(false)}
        onClick={(event) => {
          if (event.target === dialog.current || (event.target as Element).closest("a")) dialog.current?.close();
        }}
      >
        <div className="menu-panel">
          <button className="menu-switch" onClick={() => dialog.current?.close()}>
            Close <Icon icon={Cancel01Icon} size={22} />
          </button>
          <SiteLinks label="Main" />
          <a className="source" href={source} target="_blank" rel="noreferrer">
            View source on GitHub <Arrow />
          </a>
        </div>
      </dialog>
    </header>
  );
}

const examples = [
  {
    title: "Airline delays",
    image: "orbit",
    action: "Check claim",
    path: "/check?data=airlines",
    body: "America West had fewer delays per flight overall. What happens when you compare it with Alaska at each airport?",
  },
  {
    title: "Admissions",
    image: "rows",
    action: "Check claim",
    path: "/check?data=admissions",
    body: "Compare admission rates for men and women at UC Berkeley in 1973. See how the result changes across six departments.",
  },
];

const stages = [
  [
    "Start with a claim",
    "Pick a sample or paste a table. Write the comparison you want to check, including the groups, the measure and the scope.",
  ],
  [
    "Change one assumption",
    "Give both groups the same mix of rows or leave one category out. Compare each result with the original numbers.",
  ],
  [
    "Check the wording",
    "Review the suggested sentence and its source. Recheck it, copy the result and download the evidence for your editor.",
  ],
];

const questions: [string, React.ReactNode][] = [
  [
    "Can I try it without an account?",
    <>
      Yes. Choose a <Link to="/datasets">sample dataset</Link> and edit the suggested headline. No sign-in is
      required.
    </>,
  ],
  [
    "What kind of table can I use?",
    <>
      Use counts for two groups and a shared category such as airport or department.{" "}
      <Link to="/import">Paste a table</Link> or open a CSV, TSV or XLSX file.
    </>,
  ],
  [
    "Why can the ranking change?",
    <>
      The groups can have very different numbers of observations in each category. A group with more flights at
      quieter airports may have a lower overall delay rate even if it has a higher rate at every airport.
    </>,
  ],
  [
    "What does Nexus do?",
    <>
      Try the <Link to="/import?example=dispatch">synthetic dispatch log</Link>. Nexus can suggest how unfamiliar
      headings fit a comparison or interpret a follow-up. You choose when to send data.
      Rowproof checks the numbers directly from the table. <Link to="/evaluation">Inspect the comparison tests</Link>.
    </>,
  ],
  [
    "Can my editor check the result?",
    <>
      Yes. Send your editor the PDF and evidence ZIP privately. They can <Link to="/verify">verify the ZIP offline</Link> in a browser once the verifier loads.
    </>,
  ],
];

const cases = [
  [
    "Overall",
    "America West had a lower delay rate than Alaska overall.",
    "Across all five airports, 787 of 7,225 America West flights were delayed, compared with 501 of 3,775 Alaska flights.",
    "America West had the lower rate overall. Alaska had the lower rate at each of the five airports.",
  ],
  [
    "By airport",
    "Compare the airlines within each airport, one at a time.",
    "At Phoenix, America West recorded 415 delays in 5,255 flights. Alaska recorded 12 in 233 flights.",
    "Alaska had the lower rate in Phoenix. The same pattern holds in Los Angeles, San Diego, Seattle and San Francisco.",
  ],
  [
    "Equal mix",
    "Give each airport one fifth of the weight for both airlines.",
    "Each airline keeps its own delay rate at each airport. The comparison now gives Seattle the same influence as Phoenix.",
    "Alaska has the lower rate with equal weights. In fact, its rate stays lower for every shared mix of these five airports.",
  ],
];

function CaseStudy() {
  const [index, setIndex] = useState(0);
  const [, question, counts, takeaway] = cases[index];
  return (
    <section id="example">
      <div className="section-label">Case study</div>
      <div className="reveal">
        <h2>One table, two rankings.</h2>
        <p>{question}</p>
        <div className="example-amount" role="group" aria-label="Compare airline delays">
          {cases.map(([label], i) => (
            <button key={label} aria-pressed={i === index} onClick={() => setIndex(i)}>
              {label}
            </button>
          ))}
        </div>
        <small>
          <Link to="/check?data=airlines">
            Historical airline sample <Arrow />
          </Link>
        </small>
      </div>
      <div className="pair outcomes" aria-live="polite">
        <div className="reveal">
          <h3>The comparison</h3>
          <p>{counts}</p>
        </div>
        <div className="reveal">
          <h3>What holds up</h3>
          <p>{takeaway}</p>
        </div>
      </div>
    </section>
  );
}

function Principles() {
  return (
    <section id="principles">
      <div className="section-label">Method</div>
      <h2 className="reveal">
        How to check
        <br />
        the result yourself.
      </h2>
      <div className="principles">
        <div className="reveal">
          <Icon icon={SecurityCheckIcon} stroke={1.35} />
          <h3>Source rows</h3>
          <p>Select a figure to see the counts behind it and which rows contributed to the calculation.</p>
        </div>
        <div className="reveal">
          <Icon icon={Layers01Icon} stroke={1.35} />
          <h3>Exact arithmetic</h3>
          <p>
            Rowproof keeps the fractions exact until the final display. A rounding difference cannot change the
            verdict.
          </p>
        </div>
        <div className="reveal">
          <Icon icon={ArrowLeftRightIcon} stroke={1.35} />
          <h3>Offline replay</h3>
          <p>
            Download a copy of the data and a separate verifier. A colleague can rerun the checks without access to
            your session.
          </p>
        </div>
      </div>
      <Link className="line-link" to="/method">
        Explore the method <Arrow />
      </Link>
    </section>
  );
}

export function Landing() {
  const navigate = useNavigate();
  const { busy, execute, error } = useTask();
  const [stableRun, setStableRun] = useState(false);
  function investigate(stable = false) {
    setStableRun(stable);
    void execute(async (signal) => {
      const claim = stable ? "Delta had a lower late-arrival rate than Southwest overall." : cases[0][1];
      const run = await request<Schema["RunAccepted"]>("/runs", {
        dataset_id: stable ? "carriers" : "airlines",
        client_request_id: crypto.randomUUID(),
        claim,
        mode: "structured",
        interpret_with_nexus: false,
      } satisfies Schema["RunRequest"], signal);
      if (signal.aborted) return;
      saveDraft(run.run_id, claim);
      navigate("/runs/" + run.run_id);
    });
  }
  const page = useRef<HTMLDivElement>(null);
  const motion = useMotion();
  useEffect(() => {
    const observer = new IntersectionObserver((entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue;
        entry.target.classList.add("visible");
        observer.unobserve(entry.target);
      }
    });
    page.current?.querySelectorAll(".reveal").forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, []);

  return (
    <div className="landing" ref={page} id="top">
      <a className="skip" href="#examples">
        Skip to examples
      </a>
      <div className="hero">
        <Header />
        <div className="intro">
          <h1>
            <span>
              <span>A headline can be true</span>
            </span>{" "}
            <span>
              <span>and still be misleading.</span>
            </span>
          </h1>
          <p>
            America West had the lower delay rate overall. Alaska led at all five airports.
            Check the numbers and take a sourced correction to your editor.
          </p>
          <div className="intro-actions">
            <button onClick={() => investigate()} disabled={busy}>
              {busy ? "Checking flights…" : "See the airline reversal"} <Arrow />
            </button>
            <Link to="/check">Check a claim</Link>
            <Link to="/import">Upload a table</Link>
          </div>
          {error && !stableRun && <p role="alert">{error} <Link to="/dashboard">Open the dashboard</Link></p>}
        </div>
        <Glass motion={motion} />
      </div>

      <main>
        <section id="examples">
          <div className="section-label">Examples</div>
          <h2 className="reveal">
            One question.
            <br />
            Two ways to test it.
          </h2>
          <p className="reveal">
            America West had a lower delay rate overall. Alaska had the lower rate at every airport. Which would you publish?
          </p>
          <div className="pair">
            {examples.map(({ title, image, action, path, body }) => (
              <Link to={path} key={title} className="strategy reveal">
                <img src={`/art/${image}.webp`} alt="" loading="lazy" width="1536" height="1024" />
                <div className="strategy-heading">
                  <h3>{title}</h3>
                  <span>
                    {action} <Arrow />
                  </span>
                </div>
                <p>{body}</p>
              </Link>
            ))}
          </div>
          <div className="stable-example reveal">
            <div>
              <h3>What if the headline holds up?</h3>
              <p>Try a second table with eight airports. Does Delta’s lower late-arrival rate hold at all eight? Check the October 2026 data from the US Bureau of Transportation Statistics.</p>
            </div>
            <button className="line-link" disabled={busy} onClick={() => investigate(true)}>
              {busy ? "Checking flights…" : "Compare Delta and Southwest"} <Arrow />
            </button>
            {error && stableRun && <p role="alert">{error} <Link to="/check?data=carriers">Open in editor</Link></p>}
          </div>
        </section>

        <section id="how-it-works">
          <div className="section-label">How it works</div>
          <div className="pair">
            <div className="reveal">
              <h2>
                From claim
                <br />
                to evidence.
              </h2>
              <p>
                A reader choosing a flight from Phoenix could pick the wrong airline based on the totals alone.
                Check what changes when you compare flights from the same airport.
              </p>
              <Link className="line-link" to="/method">
                See the method <Arrow />
              </Link>
              <p>Same sheet, opposite ranking. Ask Nexus which parcels count toward a return rate, then inspect the numbers.</p>
              <div className="sheet-examples">
                <Link className="line-link" to="/import?example=returns">
                  Try two return rates <Arrow />
                </Link>
                <Link className="line-link" to="/import?example=dispatch">
                  Try the dispatch log <Arrow />
                </Link>
              </div>
            </div>
            <div className="stages reveal">
              {stages.map(([step, body], index) => (
                <details name="stages" key={step} open={index === 0}>
                  <summary>
                    <span>0{index + 1}</span>
                    {step}
                    <Icon icon={PlusSignIcon} size={22} />
                  </summary>
                  <p>{body}</p>
                </details>
              ))}
            </div>
          </div>
        </section>
        <div className="story">
          <Glass spiral motion={motion} />
          <CaseStudy />
          <section id="start">
            <div className="section-label">Get started</div>
            <div className="reveal">
              <h2>
                Does the headline
                <br />
                hold up?
              </h2>
              <p>Bring a comparison you want to publish. Try the airline example or check your own counts.</p>
              <div className="test-actions">
                <Link className="line-link" to="/dashboard">
                  Launch dashboard
                </Link>
                <Link className="line-link" to="/import">
                  Paste a table <Arrow />
                </Link>
              </div>
            </div>
          </section>
          <Principles />
          <section id="questions">
            <div className="section-label">Questions</div>
            <div className="pair">
              <h2 className="reveal">Before you start.</h2>
              <div className="stages reveal">
                {questions.map(([question, answer]) => (
                  <details name="questions" key={question}>
                    <summary>
                      {question}
                      <Icon icon={PlusSignIcon} size={22} />
                    </summary>
                    <p>{answer}</p>
                  </details>
                ))}
              </div>
            </div>
          </section>
        </div>
      </main>
      <footer>
        <SiteLinks label="Footer" />
        <div className="footer-row">
          <span>© {copyrightYear} Rowproof</span>
          <Link to="/study">Join the editorial study <Arrow /></Link>
          <span>Use non-sensitive data. Check the source before publishing.</span>
          <button onClick={motion.toggle}>{motion.paused ? "Play animation" : "Pause animation"}</button>
          <a href={source} target="_blank" rel="noreferrer">
            GitHub <Arrow />
          </a>
        </div>
        <a href="#top" className="signature" aria-label="Rowproof Studio — Back to top">
          Rowproof <img src="/rowproof.svg" alt="" width="64" height="54" /> Studio
        </a>
      </footer>
    </div>
  );
}
