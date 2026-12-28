"use strict";

const repo = document.body.dataset.repo;
const today = new Date().toISOString().slice(0, 10);
const filters = document.getElementById("filters");

const remembered = {
  get country() {
    try { return localStorage.getItem("country") || ""; } catch { return ""; }
  },
  set country(code) {
    try { localStorage.setItem("country", code); } catch { /* private mode: nothing to keep */ }
  },
};

if (filters) startList();
startReports();


function startList() {
  const PAGE = 50;
  const staleDays = Number(document.body.dataset.staleDays);
  const views = document.getElementById("views");
  const tbody = document.querySelector("#offers tbody");
  const countryHead = document.getElementById("country-head");
  const empty = document.getElementById("empty");
  const more = document.getElementById("more");
  let view = "open";
  let limit = PAGE;
  let sortedFor = "";

  const offers = [...tbody.rows].map((row, order) => {
    const d = row.dataset;
    // The page may have been built before an offer's last day.
    if (d.state === "open" && d.ends && d.ends < today) {
      d.state = "closed";
      row.querySelector(".name").insertAdjacentHTML("afterend", ' <span class="tag tag-closed">Closed</span>');
      row.querySelector(".ends")?.remove();
      row.querySelectorAll("[data-report]").forEach((button) => button.remove());
    }
    const age = (Date.parse(today) - Date.parse(d.checked)) / 86400000;
    const cell = row.querySelector(".country");
    return {
      row,
      order,
      cell,
      scope: cell.textContent,
      gone: d.state !== "open",
      stale: d.state === "open" && age > staleDays,
      tally: JSON.parse(d.tally),
      only: d.only.split(" ").filter(Boolean),
      not: d.not.split(" ").filter(Boolean),
      who: d.who.split(" "),
      text: `${row.cells[0].textContent} ${d.search}`.toLowerCase(),
      rank: 0,
    };
  });

  const inView = (offer, name) =>
    name === "gone" ? offer.gone : name === "stale" ? offer.stale : !offer.gone;

  function countryStatus(offer, code) {
    if (!code) return [offer.scope, "", 0];
    const [yes, no] = offer.tally[code] || [0, 0];
    if (yes + no) {
      const tone = yes > no ? "good" : no > yes ? "bad" : "";
      return [`${yes} yes, ${no} no`, tone, { good: -2, bad: 1 }[tone] ?? 0];
    }
    if (offer.not.includes(code)) return ["Not offered", "bad", 1];
    if (offer.only[0] === "*" || offer.only.includes(code)) return ["Officially yes", "good", -1];
    if (offer.only.length) return ["Not offered", "bad", 1];
    // The company names the countries it leaves out, and this is not one of them.
    if (offer.not.length) return ["No ban listed", "", -0.5];
    return ["Not confirmed", "", 0];
  }

  function sortFor(code) {
    if (code === sortedFor) return;
    sortedFor = code;
    const label = code ? `In ${filters.country.selectedOptions[0].text}` : "Where";
    countryHead.textContent = label;
    for (const offer of offers) {
      const [text, tone, rank] = countryStatus(offer, code);
      offer.cell.textContent = text;
      offer.cell.dataset.tone = tone;
      offer.cell.dataset.label = label;
      offer.rank = rank;
    }
    // Reported first, then official, then not banned, then unconfirmed; not offered goes last.
    offers.sort((a, b) => a.rank - b.rank || a.order - b.order);
    tbody.append(...offers.map((offer) => offer.row));
  }

  function update() {
    const code = filters.country.value;
    sortFor(code);
    const words = filters.q.value.toLowerCase().split(/\s+/).filter(Boolean);
    const matching = offers.filter(({ row: { dataset: d }, who, text }) =>
      words.every((word) => text.includes(word)) &&
      (!filters.type.value || d.category === filters.type.value) &&
      (!filters.kind.value || d.kind === filters.kind.value) &&
      (!filters.who.value || who.includes(filters.who.value)) &&
      (!filters.nocard.checked || d.card === "no"));

    const found = matching.filter((offer) => inView(offer, view));
    const shown = new Set(found.slice(0, limit));
    for (const offer of offers) offer.row.hidden = !shown.has(offer);

    for (const button of views.children) {
      button.querySelector(".n").textContent =
        matching.filter((offer) => inView(offer, button.dataset.view)).length;
      button.setAttribute("aria-pressed", String(button.dataset.view === view));
    }

    const left = found.length - shown.size;
    more.hidden = left <= 0;
    more.textContent = `Show ${Math.min(PAGE, left)} more of ${left}`;

    const noneStale = view === "stale" && !offers.some((offer) => offer.stale);
    document.getElementById("count").textContent = `${found.length} offer${found.length === 1 ? "" : "s"} found`;
    document.getElementById("offers").hidden = !found.length;
    empty.hidden = found.length > 0;
    document.getElementById("clear").hidden = noneStale;
    document.getElementById("empty-text").textContent = noneStale
      ? `Every open offer was checked in the last ${staleDays} days.`
      : "No offer matches these filters.";

    const params = new URLSearchParams([...new FormData(filters)].filter(([, value]) => value));
    if (view !== "open") params.set("view", view);
    const query = params.toString();
    history.replaceState(null, "", (query ? `?${query}` : location.pathname) + location.hash);
  }

  const restart = () => { limit = PAGE; update(); };

  filters.addEventListener("input", (event) => {
    if (event.target === filters.country) remembered.country = filters.country.value;
    restart();
  });
  filters.addEventListener("submit", (event) => event.preventDefault());
  views.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    view = button.dataset.view;
    restart();
  });
  more.addEventListener("click", () => {
    const first = offers.map((offer) => offer.row).filter((row) => !row.hidden).length;
    limit += PAGE;
    update();
    offers.map((offer) => offer.row).filter((row) => !row.hidden)[first]?.querySelector("a").focus();
  });
  document.getElementById("clear").addEventListener("click", () => {
    const code = filters.country.value;
    filters.reset();
    filters.country.value = code;
    restart();
    filters.q.focus();
  });

  const params = new URLSearchParams(location.search);
  for (const name of ["country", "q", "type", "kind", "who"]) {
    filters[name].value = params.get(name) || (name === "country" ? remembered.country : "");
    if (filters[name].selectedIndex === -1) filters[name].value = "";
  }
  filters.nocard.checked = params.has("nocard");
  if (["gone", "stale"].includes(params.get("view"))) view = params.get("view");
  update();
}

/* New files open in GitHub's editor, which makes the fork and the pull request. */

function startReports() {
  const newFile = (filename, value) => `${repo}/new/main?${new URLSearchParams({ filename, value })}`;

  document.getElementById("add-offer").href = newFile("offers/name-of-the-offer.yml", `name:
provider:
category: ai              # see the list of types in CONTRIBUTING.md
kind: free-plan           # free-plan, credit, trial, program
status: open              # open, closed, not-real
what:
duration:
who: [everyone]           # everyone, students, teachers, researchers, maintainers, startups, nonprofits
conditions:
card: unknown             # yes, no, unknown
official_countries: unknown   # all, unknown, a list such as [NP, IN], or a name from country-lists/
source: https://
last_checked: ${today}
`);

  const dialog = document.getElementById("report");
  const form = dialog.querySelector("form");
  const problem = document.getElementById("problem");
  let current = null;

  document.addEventListener("click", (event) => {
    const button = event.target.closest("[data-report]");
    if (!button) return;
    const holder = button.closest("tr, article");
    current = { slug: holder.dataset.slug || holder.id, works: button.dataset.report };
    const name = holder.querySelector(".name").textContent;
    document.getElementById("report-title").textContent =
      current.works === "yes" ? `${name} works for me` : `${name} didn’t work for me`;
    form.country.value = filters?.country.value || remembered.country;
    form.note.value = "";
    problem.textContent = "";
    dialog.showModal();
  });

  document.getElementById("cancel").addEventListener("click", () => dialog.close());

  form.addEventListener("submit", (event) => {
    const user = form.user.value.trim().replace(/^@/, "");
    const note = form.note.value.trim().replace(/\s+/g, " ");
    const [field, message] =
      !form.country.value ? [form.country, "Choose the country you signed up from."] :
      !/^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$/.test(user) ? [form.user, "Enter your GitHub username."] :
      note.length < 20 ? [form.note, "Write at least 20 characters about what happened."] : [];
    if (field) {
      event.preventDefault();
      problem.textContent = message;
      field.focus();
      return;
    }
    // JSON strings are valid YAML, so any character in the note is safe.
    const file = `works: ${current.works}\ndate: ${today}\nnote: ${JSON.stringify(note)}\n`;
    window.open(newFile(`reports/${current.slug}/${form.country.value}-${user}.yml`, file), "_blank", "noopener");
  });
}
