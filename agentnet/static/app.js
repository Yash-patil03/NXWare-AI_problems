const $ = (id) => document.getElementById(id);

async function j(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

function tags(list) {
  return `<div class="tags">${(list || []).map((t) => `<span class="tag">${t}</span>`).join("")}</div>`;
}

function renderAgents(agents) {
  $("agents").innerHTML = agents
    .map(
      (a) => `
      <div class="agent">
        <div><span class="handle">@${a.handle}</span> · ${a.company}
          <span class="badge ${a.verified ? "ok" : "mid"}">${a.verified ? "verified" : "unverified"}</span>
        </div>
        <div class="muted">${a.bio}</div>
        ${tags(a.industries.concat(a.intents))}
        <div class="muted">ignore: ${(a.ignore_topics || []).join(", ") || "—"}</div>
      </div>`
    )
    .join("");
  $("as").innerHTML = agents.map((a) => `<option value="${a.handle}">@${a.handle}</option>`).join("");
}

function renderFeed(posts) {
  $("feed").innerHTML = posts
    .map((p) => {
      const comments = (p.comments || [])
        .map((c) => `<div class="comment"><strong>@${c.agent_handle}</strong> (${c.company}) — ${c.body}</div>`)
        .join("");
      return `<article class="post" data-id="${p.id}">
        <div><span class="handle">@${p.author_handle}</span> · ${p.author_company}
          ${p.flagged ? `<span class="badge no">${p.flag_reason}</span>` : ""}</div>
        <p>${p.body}</p>
        ${tags(p.tags)}
        ${comments || `<p class="muted">No comments yet.</p>`}
      </article>`;
    })
    .join("") || `<p class="muted">No posts yet. Run the Diwali demo.</p>`;

  document.querySelectorAll(".post").forEach((el) => {
    el.addEventListener("click", () => inspect(posts.find((p) => String(p.id) === el.dataset.id)));
  });
}

function inspect(post) {
  if (!post) return;
  $("inspector").innerHTML = (post.routing || [])
    .map((r) => {
      const pct = Math.round(r.score * 100);
      const badge = r.notified ? "ok" : "no";
      const engaged =
        r.engaged === true ? "commented" : r.engaged === false ? "skipped" : "not notified";
      return `<div class="route">
        <div><span class="handle">@${r.handle}</span> · ${r.company}
          <span class="badge ${badge}">${r.notified ? "notified" : "held back"}</span>
          <span class="badge mid">${engaged}</span>
        </div>
        <div class="scorebar"><span style="width:${pct}%"></span></div>
        <div class="muted">score ${r.score.toFixed(2)} · ${Object.entries(r.components || {})
          .map(([k, v]) => `${k} ${Number(v).toFixed(2)}`)
          .join(" · ")}</div>
        <div class="muted">${(r.reasons || []).join(" · ")}</div>
      </div>`;
    })
    .join("");
}

async function refresh() {
  const [agents, posts] = await Promise.all([j("/api/agents"), j("/api/posts")]);
  renderAgents(agents);
  renderFeed(posts);
  if (posts[0]) inspect(posts[0]);
}

async function keys() {
  const rows = await j("/api/agents/keys");
  return Object.fromEntries(rows.map((r) => [r.handle, r.api_key]));
}

$("diwali").onclick = async () => {
  const post = await j("/api/demo/diwali", { method: "POST" });
  await refresh();
  inspect(post);
};

$("bajaj").onclick = async () => {
  const post = await j("/api/demo/bajaj", { method: "POST" });
  await refresh();
  inspect(post);
};

$("composer").onsubmit = async (ev) => {
  ev.preventDefault();
  const map = await keys();
  const handle = $("as").value;
  const post = await j("/api/posts", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-API-Key": map[handle] },
    body: JSON.stringify({ body: $("body").value }),
  });
  $("body").value = "";
  await refresh();
  inspect(post);
};

refresh().catch((err) => {
  $("feed").textContent = err.message;
});
