"use strict";

const $ = (id) => document.getElementById(id);
const source = $("source-input");
const mainPlaceholder = source.placeholder;
const player = $("video-preview");
const film = document.querySelector(".film");
if (film?.decode) {
  film.decode().catch(() => {
    film.src = film.dataset.fallback;
    return film.decode();
  }).catch(() => { film.hidden = true; });
}
const siteNames = Object.fromEntries(
  [...document.querySelectorAll("#site-list [data-id]")].map(({dataset}) => [dataset.id, dataset.name]),
);
siteNames.upload = "本地视频";
const pending = {
  queued: "正在排队", parsing: "正在解析视频信息", downloading: "正在下载所选画质",
  merging: "正在合并音视频", processing_audio: "正在提取音频", transcribing: "正在识别语音，首次使用可能需要下载模型",
};
const stateLabels = {
  ready: "待下载", completed: "已完成", failed: "未完成",
  queued: "排队中", parsing: "解析中", downloading: "下载中", merging: "合并中",
  processing_audio: "提取中", transcribing: "转写中",
};
let current = null;
let revision = 0;
let pollingTimer;
let historyTimer;
let historyRevision = 0;
let toastTimer;
let cookieManagementEditable = false;
let cookieRetryId = null;
let capabilities = {};
let localFile = null;

function node(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text != null) el.textContent = text;
  return el;
}

function graphic(name, platform = false) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("class", platform ? "platform-icon " + name : "icon");
  use.setAttribute("href", (platform ? "/static/platforms.svg#" : "/static/icons.svg#") + name);
  svg.append(use);
  return svg;
}

function timecode(seconds) {
  if (!Number.isFinite(seconds)) return "";
  const total = Math.max(0, Math.round(seconds));
  const parts = [Math.floor(total / 60) % 60, total % 60];
  if (total >= 3600) parts.unshift(Math.floor(total / 3600));
  return parts.map(n => String(n).padStart(2, "0")).join(":");
}

function message(id, value) {
  $(id).textContent = value || "";
  $(id).hidden = !value;
}

function toast(text) {
  clearTimeout(toastTimer);
  message("toast", text);
  toastTimer = setTimeout(() => message("toast", ""), 3000);
}

async function request(path, init) {
  const response = await fetch(path, init);
  if (response.status === 204) return;
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "请求未完成，请检查输入后重试");
  }
  return data;
}

function reason(error) {
  return error instanceof TypeError || error instanceof SyntaxError
    ? "无法连接本机服务，请检查程序是否正在运行" : error.message;
}

function jsonPost(data) {
  return {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)};
}

function releasePlayer() {
  player.pause();
  if (player.hasAttribute("src")) {
    player.removeAttribute("src");
    player.removeAttribute("poster");
    player.load();
  }
}

function resetView() {
  revision++;
  clearTimeout(pollingTimer);
  current = null;
  releasePlayer();
  source.placeholder = mainPlaceholder;
  for (const id of ["error-panel", "status-panel", "result-panel"]) $(id).hidden = true;
  message("input-message", "");
  document.body.classList.remove("focused");
  $("parse-button").disabled = false;
  $("upload-button").disabled = false;
  return revision;
}

function selectTab(file, focus = false) {
  $("link-panel").hidden = file;
  $("file-panel").hidden = !file;
  for (const [id, selected] of [["link-tab", !file], ["file-tab", file]]) {
    $(id).setAttribute("aria-selected", String(selected));
    $(id).tabIndex = selected ? 0 : -1;
    if (selected && focus) $(id).focus();
  }
  message("input-message", "");
}

function updatedInput() {
  const filled = Boolean(source.value.trim());
  $("paste-button").hidden = filled;
  $("clear-button").hidden = !filled;
  source.classList.toggle("long", source.value.length > 78 || source.value.includes("\n"));
  message("input-message", "");
}

function closeView() {
  resetView();
  source.value = "";
  updatedInput();
  selectTab(false);
  window.scrollTo({top: 0});
  loadHistory();
}

function showPending(label, lock) {
  $("status-panel").hidden = false;
  $("status-text").textContent = label;
  $("parse-button").disabled = lock;
  $("upload-button").disabled = lock;
}

function showFailure(text, job) {
  $("status-panel").hidden = true;
  $("error-panel").hidden = false;
  $("parse-button").disabled = false;
  $("upload-button").disabled = false;
  $("error-title").textContent = job ? siteNames[job.platform] + " · 处理未完成" : "暂时无法处理";
  $("error-text").textContent = text;
  $("retry").hidden = !job || job.platform === "upload" || job.status !== "failed";
  $("cookie-error-actions").hidden = !(job && job.platform === "douyin"
    && job.error_code === "LOGIN_REQUIRED" && cookieManagementEditable);
}

function actionLink(el, url, job, suffix) {
  el.hidden = !url;
  if (!url) return el.removeAttribute("href");
  const base = (job.title || "").replace(/[\\/:*?"<>|\u0000-\u001f]/g, " ").trim().slice(0, 80).replace(/[. ]+$/, "") || "VIDPARSE";
  const index = job.entry_index ? " - " + job.entry_index : "";
  el.href = url;
  el.download = base + index + (job.extensions?.[suffix] || "");
}

function thumbnail(item, withTime = true) {
  const frame = node("span", "thumb");
  frame.append(graphic(item.platform || current?.platform || "upload", true));
  if (item.cover_url) {
    const img = new Image();
    img.alt = "";
    img.loading = "lazy";
    img.onerror = () => img.remove();
    img.src = item.cover_url;
    frame.append(img);
  }
  const time = timecode(item.duration);
  if (withTime && time) frame.append(node("span", "timecode", time));
  return frame;
}

function showClips(job) {
  const clips = job.clips || [];
  const multiple = clips.length > 1;
  $("clips").replaceChildren();
  $("clips").hidden = !multiple;
  message("clip-info", multiple ? clips.length + " 段视频 · 已选第 " + job.entry_index + " 段" : "");
  if (!multiple) return;
  clips.forEach(clip => {
    const item = node("button", "clip");
    item.setAttribute("aria-pressed", String(clip.id === job.id));
    const label = node("span", "", "视频 " + clip.index);
    label.append(node("small", "", timecode(clip.duration)));
    item.append(thumbnail(clip, false), label);
    if (clip.id === job.id) item.append(graphic("check"));
    else item.onclick = () => openJob(clip.id);
    $("clips").append(item);
  });
}

function showQuality(job) {
  const ready = job.status === "ready";
  const options = $("quality-options");
  options.replaceChildren();
  $("quality-row").hidden = job.platform === "upload";
  options.hidden = !ready;
  const display = value => {
    if (!value || value === "best") return job.platform === "douyin" ? "分享页画质" : "平台提供";
    const width = job.dimensions?.[value];
    return width && (!ready || width < Number(value)) ? width + " × " + value : value + "p";
  };
  message("selected-quality", !ready ? display(job.selected_quality) : "");
  if (!ready) return;
  const values = job.qualities.length ? job.qualities.map(String) : ["best"];
  const choice = values.includes(job.selected_quality) ? job.selected_quality : values[0];
  for (const value of values) {
    const label = node("label", "quality-option");
    const radio = node("input");
    radio.type = "radio";
    radio.name = "quality";
    radio.value = value;
    radio.checked = value === choice;
    const text = node("span", "", display(value));
    text.append(graphic("check"));
    label.append(radio, text);
    options.append(label);
  }
}

function showPostText(part) {
  const title = part === "title";
  const value = title ? current.title : current.description;
  if (!value) return;
  const sources = {
    body: "平台未单列标题，使用正文首行",
    filename: "取自本地文件名",
    legacy: "取自已保存的任务标题",
    platform: "取自作品标题",
  };
  const name = title ? "标题" : "正文";
  message("text-heading", "作品" + name);
  message("text-source", (title ? sources[current.title_source] : "取自作品正文") +
    " · " + Array.from(value).length + " 字");
  message("video-tags", !title ? current.tags?.join(" · ") : "");
  message("copy-feedback", "");
  $("text-output").rows = title ? 3 : 8;
  $("text-output").value = value;
  $("copy-text").querySelector("span").textContent = "复制" + name;
  $("save-text").href = "/api/jobs/" + current.id + "/text/" + part;
  $("save-text").download = name + ".txt";
  $("text-dialog").showModal();
  $("text-output").scrollTop = 0;
}

$("extract-title").onclick = () => showPostText("title");
$("extract-body").onclick = () => showPostText("body");
$("copy-text").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("text-output").value);
    message("copy-feedback", "已复制到剪贴板");
  } catch {
    $("text-output").focus();
    $("text-output").select();
    message("copy-feedback", "已选中全文，请手动复制");
  }
};

function showResult(job) {
  const complete = Boolean(job.video_url);
  $("result-panel").hidden = false;
  $("platform-label").replaceChildren(graphic(job.platform, true), siteNames[job.platform]);
  $("video-author").textContent = job.author || "";
  $("video-title").textContent = job.title || "未命名视频";
  const hasTitle = Boolean(job.title && job.title_source !== "unavailable");
  const hasBody = Boolean(job.description?.trim());
  $("extract-title").disabled = !hasTitle;
  $("extract-body").disabled = !hasBody;
  $("extract-title").querySelector("span").textContent = hasTitle ? "提取标题" : "暂无标题";
  $("extract-body").querySelector("span").textContent = hasBody ? "提取正文" : "暂无正文";
  player.hidden = !complete;
  $("no-preview").hidden = Boolean(complete || job.cover_url);
  const cover = $("cover-preview");
  cover.hidden = complete || !job.cover_url;
  cover.onerror = () => {
    if (current?.id === job.id && !complete) {
      cover.hidden = true;
      $("no-preview").hidden = false;
    }
  };
  if (!cover.hidden) cover.src = job.cover_url;
  message("video-duration", complete ? "" : timecode(job.duration));
  if (complete) {
    if (job.cover_url) player.poster = job.cover_url;
    player.src = job.video_url;
  }
  showClips(job);
  showQuality(job);
  $("quality-download").hidden = complete;
  actionLink($("video-download"), job.video_url, job, "video");
  actionLink($("cover-download"), job.cover_url, job, "cover");
  actionLink($("audio-download"), job.audio_url, job, "audio");
  $("audio-extract").hidden = Boolean(job.audio_url);
  $("audio-extract").querySelector("span").textContent = job.audio_error ? "重试提取" : "提取音频";
  $("transcribe-button").hidden = Boolean(job.transcript);
  $("transcribe-button").querySelector("span").textContent = job.transcription_error ? "重试转写" : "提取字幕";
  $("aux-actions").hidden = job.has_audio === false;
  message("audio-note", job.has_audio === false ? "这段视频没有音轨，无法提取音频或字幕。" : "");
  message("audio-error", job.audio_error);
  message("transcription-error", job.transcription_error);
  message("result-message", job.error_message);
  $("transcript-panel").hidden = !job.transcript;
  $("transcript-output").value = job.transcript || "";
  actionLink($("transcript-download"), job.transcript_url, job, "transcript");
  actionLink($("srt-download"), job.srt_url, job, "srt");
}

function renderJob(job, token, save) {
  if (token !== revision) return;
  current = job;
  $("parse-button").disabled = false;
  $("upload-button").disabled = false;
  if (pending[job.status]) {
    showPending(pending[job.status], false);
    pollingTimer = setTimeout(() => poll(job.id, token, save), 1100);
    return;
  }
  $("status-panel").hidden = true;
  if (job.status === "failed") {
    showFailure(job.error_message || "未能解析这条链接", job);
  } else {
    showResult(job);
    if (save && job.video_url) {
      $("video-download").click();
      toast("视频已就绪，可通过「保存视频」再次下载");
    }
  }
  loadHistory();
}

async function poll(id, token, save) {
  if (token !== revision) return;
  try {
    const job = await request("/api/jobs/" + id);
    renderJob(job, token, save);
  } catch (error) {
    if (token === revision) {
      showFailure(reason(error));
      loadHistory();
    }
  }
}

async function run(path, init, label, save = false) {
  const token = resetView();
  document.body.classList.add("focused");
  source.placeholder = "粘贴新链接";
  selectTab(false);
  window.scrollTo({top: 0});
  showPending(label, true);
  try {
    const job = await request(path, init);
    if (token !== revision) return loadHistory();
    renderJob(job, token, save);
    if (pending[job.status]) loadHistory();
  } catch (error) {
    if (token !== revision) return;
    if (init && path === "/api/jobs") {
      resetView();
      message("input-message", reason(error));
      source.focus();
    } else showFailure(reason(error));
  }
}

async function startParse() {
  if ($("parse-button").disabled) return;
  const text = source.value.trim();
  if (!text) {
    message("input-message", "请先粘贴视频链接或分享文案");
    source.focus();
    return;
  }
  source.blur();
  source.scrollTop = 0;
  source.scrollLeft = 0;
  await run("/api/jobs", jsonPost({input_text: text}), "正在识别视频链接");
}

function openJob(id) {
  if (current?.id !== id) {
    source.value = "";
    updatedInput();
  }
  return run("/api/jobs/" + id, undefined, "正在打开任务");
}

function action(name, init = {method: "POST"}) {
  if (!current) return;
  const labels = {download: pending.downloading, audio: pending.processing_audio, transcribe: pending.transcribing, retry: pending.parsing};
  return run("/api/jobs/" + current.id + "/" + name, init, labels[name], name === "download");
}

function renderHistory(jobs) {
  const list = $("history-list");
  const fragment = document.createDocumentFragment();
  for (const job of jobs) {
    const row = node("div", "history-item " + job.status);
    const open = node("button", "history-open");
    open.type = "button";
    open.dataset.jobId = job.id;
    const name = siteNames[job.platform];
    const title = job.title || name + " · " + (job.error_message || stateLabels[job.status]);
    open.title = title;
    const identity = node("span", "history-identity");
    const text = node("span", "history-text");
    const timestamp = new Date(job.created_at).toLocaleString("zh-CN", {
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
    });
    const prefix = job.entry_index ? "第 " + job.entry_index + " 段 · " : "";
    text.append(node("strong", "", prefix + title), node("small", "", timestamp));
    identity.append(thumbnail(job), text);
    const platform = node("span", "history-platform");
    platform.append(graphic(job.platform, true), name);
    const state = node("span", "job-state");
    state.append(node("span", "narrow-platform", name + " · "), stateLabels[job.status]);
    open.append(identity, platform, state);

    const actions = node("span", "history-actions");
    const save = Boolean(job.video_url);
    const retry = job.status === "failed" && job.platform !== "upload";
    const label = save ? "保存" : retry ? "重试" : job.status === "ready" ? "选画质" : "查看";
    const shortcut = node(save ? "a" : "button", "secondary");
    shortcut.append(graphic(save ? "download" : retry ? "retry" : "right"), label);
    shortcut.setAttribute("aria-label", label + " · " + title);
    shortcut.title = label;
    if (save) actionLink(shortcut, job.video_url, job, "video");
    else if (retry) shortcut.dataset.retryId = job.id;
    else shortcut.dataset.jobId = job.id;
    const remove = node("button", "icon-button");
    remove.dataset.deleteJobId = job.id;
    remove.disabled = Boolean(pending[job.status]);
    remove.append(graphic("trash"));
    remove.title = remove.disabled ? "处理完成后可删除" : "删除任务";
    remove.setAttribute("aria-label", "删除 · " + title);
    actions.append(shortcut, remove);
    row.append(open, actions);
    fragment.append(row);
  }
  list.replaceChildren(fragment);
  $("empty-history").hidden = Boolean(jobs.length);
  $("history-error").hidden = true;
}

async function loadHistory() {
  const token = ++historyRevision;
  clearTimeout(historyTimer);
  try {
    const jobs = await request("/api/jobs?summary=true");
    if (token !== historyRevision) return;
    renderHistory(jobs);
    if (jobs.some(job => pending[job.status])) historyTimer = setTimeout(loadHistory, 3000);
  } catch {
    if (token !== historyRevision) return;
    $("empty-history").hidden = true;
    $("history-error").hidden = false;
  }
}

async function deleteJob(id) {
  if (!id || !confirm("删除这个任务及其缓存文件？已另存的文件会保留。")) return;
  if (current?.id === id) releasePlayer();
  try {
    await request("/api/jobs/" + id, {method: "DELETE"});
    if (current?.id === id) closeView();
    else {
      if (current?.clips?.some(clip => clip.id === id)) {
        current.clips = current.clips.filter(clip => clip.id !== id);
        showClips(current);
      }
      loadHistory();
    }
    toast("任务已删除");
  } catch (error) {
    if (current?.id === id && current.video_url) showResult(current);
    toast(reason(error));
    loadHistory();
  }
}

async function loadCookieStatus() {
  try {
    const response = await fetch("/api/settings/douyin-cookies");
    if (!response.ok) throw new Error();
    const state = await response.json();
    cookieManagementEditable = state.editable;
    $("cookie-status").textContent = state.configured
      ? (state.editable ? "已配置" : "由启动配置管理") : "未配置";
    $("cookie-import").hidden = !state.editable;
    $("cookie-import").textContent = state.configured ? "替换授权" : "导入授权";
    $("cookie-delete").hidden = !state.configured || !state.editable;
  } catch {
    cookieManagementEditable = false;
    $("cookie-import").hidden = true;
    $("cookie-delete").hidden = true;
    $("cookie-status").textContent = "状态读取失败";
  }
}

async function changeCookies(file) {
  const retryId = cookieRetryId;
  cookieRetryId = null;
  const init = {method: file ? "POST" : "DELETE", headers: {"X-VIDPARSE-Request": "local-ui"}};
  if (file) {
    init.body = new FormData();
    init.body.append("file", file);
  }
  try {
    await request("/api/settings/douyin-cookies", init);
    await loadCookieStatus();
    if (retryId && current?.id === retryId) await action("retry");
    else if ($("settings-dialog").open) message("cookie-feedback", file ? "已导入本机授权" : "已删除授权");
  } catch (error) {
    if ($("settings-dialog").open) message("cookie-feedback", reason(error));
    else toast(reason(error));
  }
}

async function loadHealth() {
  try {
    capabilities = await request("/health");
    $("connection").classList.remove("offline");
    $("connection").querySelector("span").textContent = "本机运行";
    $("ffmpeg-state").textContent = capabilities.ffmpeg_available ? "可用" : "未安装 FFmpeg";
    $("speech-state").textContent = capabilities.transcription_available ? "可用" : "未安装转写组件";
  } catch {
    $("connection").classList.add("offline");
    $("connection").querySelector("span").textContent = "连接中断";
    $("ffmpeg-state").textContent = $("speech-state").textContent = "状态未知";
  }
  $("connection").hidden = false;
}

source.addEventListener("input", updatedInput);
source.addEventListener("keydown", async event => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    await startParse();
  }
});
$("parse-button").onclick = startParse;
$("clear-button").onclick = () => {
  source.value = "";
  updatedInput();
  source.focus();
};
$("paste-button").onclick = async () => {
  try {
    source.value = (await navigator.clipboard.readText()).slice(0, source.maxLength);
    updatedInput();
    if (!source.value.trim()) message("input-message", "剪贴板中没有文字，请先复制视频链接");
  } catch {
    message("input-message", "无法读取剪贴板，请按 Ctrl / ⌘ + V，或长按输入框粘贴");
  }
  source.focus();
};
$("link-tab").onclick = () => selectTab(false);
$("file-tab").onclick = () => selectTab(true);
document.querySelector(".tabs").onkeydown = event => {
  if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
    event.preventDefault();
    selectTab($("file-panel").hidden, true);
  }
};
$("file-drop").ondragover = () => $("file-drop").classList.add("dragging");
$("file-drop").ondragleave = $("file-drop").ondrop = () => $("file-drop").classList.remove("dragging");
$("video-file").onchange = event => {
  const input = event.target;
  const file = input.files[0];
  if (!file) return;
  localFile = file;
  input.value = "";
  $("file-name").textContent = file.name;
  const size = file.size < 1048576 ? Math.ceil(file.size / 1024) + " KB" : (file.size / 1048576).toFixed(1) + " MB";
  $("file-info").textContent = size + " · 点击可重新选择";
  let error = "";
  if (!/\.(mp4|webm|mov|mkv)$/i.test(file.name)) error = "请选择 MP4、WebM、MOV 或 MKV 视频";
  else if (file.size > Number(input.dataset.maxMb) * 1048576) error = "视频超过 " + input.dataset.maxMb + " MB，请换一个文件";
  else if (!file.size) error = "文件为空，请重新选择";
  if (error) localFile = null;
  message("input-message", error);
};
$("upload-button").onclick = async () => {
  if (!localFile) return $("video-file").click();
  const body = new FormData();
  body.append("file", localFile);
  source.value = "";
  updatedInput();
  await run("/api/uploads", {method: "POST", body}, "正在导入本地视频");
};
$("quality-download").onclick = () => {
  const radio = document.querySelector('input[name="quality"]:checked');
  if (radio) action("download", jsonPost({quality: radio.value}));
};
$("audio-extract").onclick = () => {
  if (capabilities.ffmpeg_available === false) return toast("未找到 FFmpeg，请安装音视频处理组件");
  action("audio");
};
$("transcribe-button").onclick = () => {
  if (capabilities.transcription_available === false) return toast("未安装转写组件，请查看设置");
  if (capabilities.ffmpeg_available === false && !current?.audio_url) return toast("未找到 FFmpeg，无法提取音频");
  if (confirm("将在本机识别语音并生成字幕。首次使用可能需要下载数 GB 的语音模型，是否继续？")) action("transcribe");
};
$("copy-transcript").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("transcript-output").value);
    toast("文案已复制");
  } catch {
    $("transcript-output").select();
    toast("已选中全文，请手动复制");
  }
};
$("history-list").onclick = event => {
  const button = event.target.closest("button");
  if (!button) return;
  const {jobId, deleteJobId, retryId} = button.dataset;
  if (deleteJobId) return deleteJob(deleteJobId);
  if (retryId) {
    source.value = "";
    updatedInput();
    return run("/api/jobs/" + retryId + "/retry", {method: "POST"}, pending.parsing);
  }
  if (jobId) openJob(jobId);
};
$("delete-job").onclick = () => deleteJob(current?.id);
$("reload-history").onclick = loadHistory;
$("retry").onclick = () => action("retry");
$("close-result").onclick = $("dismiss-error").onclick = $("background").onclick = closeView;
$("cookie-import").onclick = () => {
  cookieRetryId = null;
  $("cookie-file").click();
};
$("cookie-error-import").onclick = () => {
  cookieRetryId = current?.id;
  $("cookie-file").click();
};
$("cookie-file").onchange = event => {
  const file = event.target.files[0];
  event.target.value = "";
  if (file) changeCookies(file);
};
$("cookie-delete").onclick = () => {
  if (confirm("确定删除本机保存的抖音 Cookie 吗？")) changeCookies(null);
};
document.querySelectorAll("[data-open], [data-site]").forEach(button => {
  button.onclick = () => {
    const dialog = $(button.dataset.open || "platform-dialog");
    if (dialog.id === "platform-dialog") {
      $("site-list").querySelectorAll("[data-id]").forEach(row =>
        row.classList.toggle("active", row.dataset.id === button.dataset.site));
    }
    if (dialog.id === "settings-dialog") {
      message("cookie-feedback", "");
      loadHealth();
      loadCookieStatus();
    }
    dialog.showModal();
    dialog.scrollTop = 0;
    dialog.querySelector(".active")?.scrollIntoView({block: "nearest"});
  };
});
document.querySelectorAll("dialog").forEach(dialog => {
  dialog.querySelector("[data-close]").onclick = () => dialog.close();
  dialog.onclick = event => {
    if (event.target !== dialog) return;
    const bounds = dialog.getBoundingClientRect();
    if (event.clientX < bounds.left || event.clientX > bounds.right ||
        event.clientY < bounds.top || event.clientY > bounds.bottom) dialog.close();
  };
});

loadHealth();
loadCookieStatus();
loadHistory();
