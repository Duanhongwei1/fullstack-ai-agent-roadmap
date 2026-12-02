/* app.js —— 前端全部逻辑，原生 JS。
 *
 * 对应课程：
 *   02-W01 语法与类型    → const/let、模板字符串、可选链
 *   02-W02 函数与 this   → 统一用箭头函数回避 this 陷阱
 *   02-W03 闭包与作用域  → 下面的 $ / el 是"最小工具函数"式闭包
 *   02-W05 异步与事件循环 → async/await + fetch，注意 loading 状态
 *   02-W06 DOM 与事件    → 事件委托、createElement、textContent
 *   02-W07 ES6 进阶      → 解构、扩展运算符、模块化的雏形
 *   05-W01 HTTP 与 REST  → 这里发的每个请求，服务端都有对应路由
 *
 * 安全铁律：所有来自服务端的文本都用 textContent 写入，永不用 innerHTML。
 * 这一条就挡住了 90% 的 XSS（05-W03 会讲攻击面）。
 */

const $ = (sel, root = document) => root.querySelector(sel);

const el = (tag, className, text) => {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
};

/* ---------------------------------------------------------------- 极简 markdown
 * 只支持答案里实际会出现的四种记号：**粗体**、`代码`、_斜体_、> 引用。
 * 刻意不支持完整 markdown —— 前端渲染器越复杂，XSS 面越大。
 */
const INLINE_RE = /(\*\*[^*\n]+\*\*|`[^`\n]+`|_[^_\n]+_)/g;

function appendInline(parent, text) {
  let last = 0;
  for (const m of text.matchAll(INLINE_RE)) {
    if (m.index > last) parent.append(text.slice(last, m.index));
    const token = m[0];
    if (token.startsWith("**")) parent.append(el("strong", null, token.slice(2, -2)));
    else if (token.startsWith("`")) parent.append(el("code", null, token.slice(1, -1)));
    else parent.append(el("em", null, token.slice(1, -1)));
    last = m.index + token.length;
  }
  if (last < text.length) parent.append(text.slice(last));
}

function renderMarkdown(container, text) {
  container.replaceChildren();
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    if (!line) continue;
    if (line.startsWith("> ")) {
      const bq = el("blockquote");
      appendInline(bq, line.slice(2));
      container.append(bq);
    } else {
      const p = el("p");
      appendInline(p, line);
      container.append(p);
    }
  }
}

/* ---------------------------------------------------------------- 状态 */
const state = {
  busy: false,
  sources: [],
};

const ui = {
  form: $("#ask-form"),
  input: $("#question"),
  button: $("#submit-btn"),
  answer: $("#answer"),
  sources: $("#sources"),
  status: $("#status"),
  chips: $("#chips"),
  tpl: $("#source-tpl"),
};

function setBusy(busy) {
  state.busy = busy;
  ui.button.disabled = busy;
  ui.button.textContent = busy ? "思考中…" : "提问";
}

function showError(message) {
  ui.answer.replaceChildren(
    el("p", "meta", "出错了"),
    el("p", null, message),
  );
}

/* ---------------------------------------------------------------- API 调用 */
async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json().catch(() => ({ error: "响应不是合法 JSON" }));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

async function loadHealth() {
  try {
    const info = await api("/api/health");
    ui.status.textContent = `${info.chunks} 块 · ${info.terms} 词 · ${info.provider}`;
    ui.status.classList.add("ready");
  } catch (err) {
    ui.status.textContent = "服务未连接";
    console.error(err);
  }
}

async function ask(question) {
  if (state.busy || !question.trim()) return;
  setBusy(true);
  ui.answer.replaceChildren(el("p", "meta", "检索中…"));
  ui.sources.replaceChildren(el("p", "placeholder", "检索中…"));

  try {
    const data = await api("/api/ask", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question }),
    });

    ui.answer.replaceChildren(
      el("p", "meta", `${data.provider} · ${data.latency_ms}ms · ${data.sources.length} 条引用`),
    );
    renderMarkdown(ui.answer, data.text);

    renderSources(data.sources);
  } catch (err) {
    showError(err.message);
    ui.sources.replaceChildren(el("p", "placeholder", "没有引用"));
  } finally {
    setBusy(false);
    ui.input.focus();
  }
}

/* ---------------------------------------------------------------- 引用渲染 */
function renderSources(sources) {
  state.sources = sources;
  if (!sources.length) {
    ui.sources.replaceChildren(el("p", "placeholder", "这条回答没有引用来源。"));
    return;
  }
  ui.sources.replaceChildren();
  for (const s of sources) {
    const card = ui.tpl.content.firstElementChild.cloneNode(true);
    $(".source-heading", card).textContent = s.heading;
    $(".source-meta", card).textContent = `${s.doc.split("/").pop()} : ${s.line} · ${s.score}`;
    $(".source-snippet", card).textContent = s.snippet;

    const btn = $(".source-open", card);
    const pre = $(".source-original", card);
    let loaded = false;
    btn.addEventListener("click", async () => {
      if (loaded) {
        pre.hidden = !pre.hidden;
        btn.textContent = pre.hidden ? "看原文" : "收起";
        return;
      }
      btn.disabled = true;
      try {
        const data = await api(`/api/doc?path=${encodeURIComponent(s.doc)}&line=${s.line}`);
        pre.textContent = data.lines.map((l) => `${String(l.n).padStart(4)} │ ${l.text}`).join("\n");
        pre.hidden = false;
        btn.textContent = "收起";
        loaded = true;
      } catch (err) {
        pre.textContent = `读取失败：${err.message}`;
        pre.hidden = false;
      } finally {
        btn.disabled = false;
      }
    });

    ui.sources.append(card);
  }
}

/* ---------------------------------------------------------------- 事件绑定 */
ui.form.addEventListener("submit", (event) => {
  event.preventDefault();
  ask(ui.input.value);
});

// 事件委托：只挂一个监听器，chip 数量怎么变都不用重绑
ui.chips.addEventListener("click", (event) => {
  const chip = event.target.closest(".chip");
  if (!chip) return;
  ui.input.value = chip.textContent.trim();
  ask(ui.input.value);
});

// 按 Esc 清空 —— 键盘用户的小体贴
ui.input.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    ui.input.value = "";
    ui.answer.replaceChildren();
    ui.sources.replaceChildren(el("p", "placeholder", "回答后，这里会列出它引用的笔记位置。"));
  }
});

loadHealth();
ui.input.focus();
